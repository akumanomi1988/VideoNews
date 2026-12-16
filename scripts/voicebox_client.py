"""Discover and use the Voicebox desktop REST API on loopback or a private LAN."""

import concurrent.futures
import http.client
import ipaddress
import json
import logging
import os
import socket
import subprocess
from urllib.parse import urlsplit


PORT = 17493
PRIVATE_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in (
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",
))
MALE_SPANISH_PRESETS = {"em_alex", "em_santa"}
MALE_GENDERS = {"male", "masculino", "m"}
METADATA_LIMIT = 4 * 1024 * 1024
AUDIO_LIMIT = 16 * 1024 * 1024
log = logging.getLogger(__name__)


class VoiceboxError(RuntimeError):
    pass


def _private(address):
    return any(address in network for network in PRIVATE_NETWORKS)


def _endpoint(url, *, local):
    candidate = urlsplit(url.strip())
    port = candidate.port or PORT
    if (candidate.scheme != "http" or candidate.username is not None
            or candidate.password is not None or candidate.path not in ("", "/")
            or candidate.query or candidate.fragment):
        raise ValueError("Use a Voicebox HTTP origin without a path or credentials")
    host = candidate.hostname
    address = ipaddress.ip_address("127.0.0.1" if host == "localhost" else host)
    if not (address.is_loopback if local else _private(address)):
        raise ValueError("Voicebox requires loopback or a private IPv4 LAN address")
    authority = f"[{address}]" if address.version == 6 else str(address)
    return f"http://{authority}:{port}"


def _request(endpoint, path, *, timeout, limit=METADATA_LIMIT, payload=None):
    # Direct connection: no system proxy or HTTP redirects for narration text.
    origin = urlsplit(endpoint)
    connection = http.client.HTTPConnection(origin.hostname, origin.port, timeout=timeout)
    try:
        if payload is None:
            connection.request("GET", path)
        else:
            connection.request("POST", path, json.dumps(payload).encode("utf-8"),
                               {"Content-Type": "application/json", "Accept": "audio/wav"})
        with connection.getresponse() as response:
            if response.status != 200:
                raise VoiceboxError(f"Voicebox {path} returned HTTP {response.status}")
            data = response.read(limit + 1)
        if len(data) > limit:
            raise VoiceboxError(f"Voicebox {path} returned an oversized response")
        return data
    except (OSError, http.client.HTTPException) as exc:
        raise VoiceboxError(f"Voicebox {path} connection failed: {type(exc).__name__}") from exc
    finally:
        connection.close()


def _json(endpoint, path, timeout):
    try:
        return json.loads(_request(endpoint, path, timeout=timeout))
    except (ValueError, UnicodeError) as exc:
        raise VoiceboxError(f"Voicebox {path} returned invalid JSON") from exc


def _windows_lan_hosts():
    """Probe the nearby IPv4 network of Windows interfaces with a default gateway."""
    if os.name != "nt":
        return []
    command = (
        "Get-NetIPConfiguration | Where-Object IPv4DefaultGateway | "
        "ForEach-Object { $_.IPv4Address | ForEach-Object "
        '{ "$($_.IPAddress)/$($_.PrefixLength)" } }'
    )
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=8, check=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    interfaces = []
    for line in result.stdout.splitlines():
        try:
            interface = ipaddress.IPv4Interface(line.strip())
        except ValueError:
            continue
        if _private(interface.ip):
            interfaces.append(interface)
    local_addresses = {value.ip for value in interfaces}
    hosts = {}
    for interface in interfaces[:2]:
        network = ipaddress.IPv4Network(f"{interface.ip}/{max(24, interface.network.prefixlen)}",
                                        strict=False)
        for host in network.hosts():
            if host not in local_addresses:
                hosts[f"http://{host}:{PORT}"] = None
    return list(hosts)


def _advertises_voicebox(endpoint):
    try:
        spec = _json(endpoint, "/openapi.json", 3)
        title = spec.get("info", {}).get("title", "")
        paths = spec.get("paths", {})
        return ("voicebox" in title.casefold() and "post" in paths.get("/generate/stream", {})
                and "get" in paths.get("/profiles", {}))
    except (VoiceboxError, AttributeError, TypeError):
        return False


def _listening(endpoint):
    origin = urlsplit(endpoint)
    try:
        with socket.create_connection((origin.hostname, origin.port), timeout=.35):
            return True
    except OSError:
        return False


def _select_profile(endpoint, preferred, *, explicit, excluded=()):
    profiles = _json(endpoint, "/profiles", 3)
    if not isinstance(profiles, list):
        raise VoiceboxError("Voicebox /profiles returned an unexpected response")
    spanish = [p for p in profiles if isinstance(p, dict)
               and isinstance(p.get("id"), str) and p["id"].strip()
               and isinstance(p.get("name"), str) and p["name"].strip()
               and str(p.get("language", "")).lower().split("-")[0] == "es"
               and p.get("voice_type") != "import"]
    preferred = preferred.casefold()
    excluded_values = excluded.split(",") if isinstance(excluded, str) else excluded
    excluded = {str(value).strip().casefold() for value in excluded_values if str(value).strip()}
    preferred_matches = [profile for profile in spanish
                         if preferred in (profile["id"].casefold(), profile["name"].casefold())]
    if preferred_matches and (explicit or not any(
            value in excluded for value in (preferred_matches[0]["id"].casefold(),
                                            preferred_matches[0]["name"].casefold()))):
        return preferred_matches[0]
    if explicit:
        return None
    spanish = [profile for profile in spanish
               if profile["id"].casefold() not in excluded
               and profile["name"].casefold() not in excluded]

    for profile in spanish:
        if (str(profile.get("gender", "")).casefold() in MALE_GENDERS
                or profile.get("preset_voice_id") in MALE_SPANISH_PRESETS):
            return profile
    # Voicebox publishes gender in its preset catalogue, not on saved profiles.
    for engine in ("kokoro", "qwen_custom_voice"):
        matching = [p for p in spanish if p.get("preset_engine") == engine]
        if not matching:
            continue
        try:
            catalog = _json(endpoint, f"/profiles/presets/{engine}", 3)
            male_ids = {v["voice_id"] for v in catalog["voices"]
                        if v.get("gender") in MALE_GENDERS}
        except (VoiceboxError, KeyError, TypeError, AttributeError):
            continue
        for profile in matching:
            if profile.get("preset_voice_id") in male_ids:
                return profile
    return None


def candidates(settings, preferred, *, explicit=False):
    """Yield usable Voicebox targets in local, configured LAN, discovered LAN order."""
    origins = [("local", settings["local_url"])]
    origins.extend(("lan", url) for url in settings["lan_urls"].split(",") if url.strip())
    seen = set()

    def select(location, endpoint):
        try:
            profile = _select_profile(endpoint, preferred, explicit=explicit,
                                      excluded=settings.get("excluded_profiles", ()))
        except VoiceboxError:
            return None
        if profile:
            return {"url": endpoint, "location": location, "profile_id": profile["id"],
                    "profile_name": profile["name"], "profile_revision": profile.get("updated_at"),
                    "timeout": settings["timeout"]}
        return None

    for location, raw in origins:
        try:
            endpoint = _endpoint(raw, local=location == "local")
        except ValueError:
            log.warning("Skipping invalid Voicebox %s address", location)
            continue
        if endpoint in seen:
            continue
        seen.add(endpoint)
        if _advertises_voicebox(endpoint):
            target = select(location, endpoint)
            if target:
                yield target

    if settings["discover_lan"]:
        hosts = [endpoint for endpoint in _windows_lan_hosts() if endpoint not in seen]
        with concurrent.futures.ThreadPoolExecutor(max_workers=32) as pool:
            found = list(pool.map(_listening, hosts))
        for endpoint, available in zip(hosts, found):
            if available and _advertises_voicebox(endpoint):
                target = select("lan", endpoint)
                if target:
                    yield target


def synthesize_chunk(target, text):
    endpoint = _endpoint(target["url"], local=target["location"] == "local")
    audio = _request(endpoint, "/generate/stream", timeout=target["timeout"], limit=AUDIO_LIMIT,
                     payload={"profile_id": target["profile_id"], "text": text,
                              "language": "es", "personality": False, "effects_chain": []})
    if len(audio) <= 44 or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise VoiceboxError("Voicebox did not return a WAV")
    return audio
