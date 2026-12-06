import copy
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest

from scripts import tts_service, voicebox_client
from scripts.kokoro_worker import chunks
from scripts.runtime_config import DEFAULTS


API = {"info": {"title": "voicebox API"}, "paths": {
    "/generate/stream": {"post": {}}, "/profiles": {"get": {}},
}}
DANI = {"id": "dani-es", "name": "Dani", "language": "es"}


@pytest.fixture
def voicebox_http():
    payloads = []
    audio_by_text = {}

    class Handler(BaseHTTPRequestHandler):
        def send_data(self, data, mime):
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            data = {"/openapi.json": API, "/profiles": [DANI]}
            if self.path not in data:
                self.send_error(404)
                return
            self.send_data(json.dumps(data[self.path]).encode(), "application/json")

        def do_POST(self):
            if self.path != "/generate/stream":
                self.send_error(404)
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            payloads.append(body)
            self.send_data(audio_by_text[body["text"]], "audio/wav")

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield (f"http://127.0.0.1:{server.server_port}", payloads, audio_by_text)
        finally:
            server.shutdown()
            thread.join()


def test_discovers_local_voicebox_before_lan_and_uses_its_wav_api(voicebox_http, monkeypatch):
    endpoint, payloads, audio = voicebox_http
    audio["Hola"] = b"RIFF" + bytes(4) + b"WAVE" + bytes(40)
    settings = {**DEFAULTS["tts_voicebox"], "local_url": endpoint, "excluded_profiles": []}
    monkeypatch.setattr(voicebox_client, "_windows_lan_hosts",
                        lambda: pytest.fail("LAN discovery ran despite a local match"))
    selected = next(voicebox_client.candidates(settings, "DANI"))
    assert selected["location"] == "local"
    assert selected["profile_name"] == "Dani"
    assert voicebox_client.synthesize_chunk(selected, "Hola") == audio["Hola"]
    assert payloads == [{"profile_id": DANI["id"], "text": "Hola", "language": "es",
                         "personality": False, "effects_chain": []}]


def test_default_voice_prefers_nuno_and_excludes_guille_and_dani(monkeypatch):
    profiles = [
        {"id": "guillermo", "name": "Guillermo", "language": "es", "gender": "male"},
        {"id": "dani-es", "name": "Dani", "language": "es", "gender": "male"},
        {"id": "nuno-es", "name": "Nuno", "language": "es", "gender": "male"},
        {"id": "mateo-es", "name": "Mateo", "language": "es", "gender": "male"},
    ]
    monkeypatch.setattr(voicebox_client, "_json", lambda _endpoint, path, _timeout:
                        {"/profiles": profiles}[path])
    settings = DEFAULTS["tts_voicebox"]
    selected = voicebox_client._select_profile(
        "http://192.168.1.48:17493", settings["profile"], explicit=False,
        excluded=settings["excluded_profiles"],
    )
    assert selected["name"] == "Nuno"

    fallback_profiles = [profiles[0], profiles[1], profiles[3]]
    monkeypatch.setattr(voicebox_client, "_json", lambda _endpoint, path, _timeout:
                        {"/profiles": fallback_profiles}[path])
    fallback = voicebox_client._select_profile(
        "http://192.168.1.48:17493", "Nuno", explicit=False,
        excluded=["Guille", "Guillermo", "Dani"],
    )
    assert fallback["name"] == "Mateo"


def test_discovers_lan_and_uses_spanish_male_preset(monkeypatch):
    endpoint = "http://192.168.1.21:17493"
    monkeypatch.setattr(voicebox_client, "_windows_lan_hosts", lambda: [endpoint])
    monkeypatch.setattr(voicebox_client, "_listening", lambda url: url == endpoint)
    def get_json(url, path, timeout):
        if url != endpoint:
            raise voicebox_client.VoiceboxError("unavailable")
        return {
            "/openapi.json": API,
            "/profiles": [{"id": "dora", "name": "Dora", "language": "es", "preset_voice_id": "ef_dora"},
                          {"id": "alex", "name": "Alex", "language": "es", "preset_voice_id": "em_alex"}],
        }[path]
    monkeypatch.setattr(voicebox_client, "_json", get_json)
    [selected] = list(voicebox_client.candidates(DEFAULTS["tts_voicebox"], "Dani"))
    assert selected["profile_id"] == "alex"
    assert selected["location"] == "lan"


def test_auto_falls_through_without_mixing_providers(tmp_path, monkeypatch):
    config = copy.deepcopy(DEFAULTS)
    config["tts_kokoro"].update(python=__file__, voice="ef_dora")
    monkeypatch.setattr(tts_service, "kokoro_status",
                        lambda _: {"alignment_model_present": True, "ready_for_live_test": True})
    targets = [{"location": location, "profile_name": "Dani"} for location in ("local", "lan")]
    monkeypatch.setattr(voicebox_client, "candidates", lambda *a, **kw: iter(targets))
    called = []

    def worker(text, folder, settings, voice, speed, target=None):
        called.append((text, voice, target and target["location"]))
        if target:
            raise RuntimeError("Voicebox failed")
        return {"provider": "kokoro", "voice": voice}

    monkeypatch.setattr(tts_service, "_run_worker", worker)
    report = tts_service.synthesize("Texto completo", tmp_path, config)
    assert called == [("Texto completo", "Dani", "local"), ("Texto completo", "Dani", "lan"),
                      ("Texto completo", "em_alex", None)]
    assert report["routing"][-1] == {"location": "kokoro_local", "status": "selected"}
    assert json.loads((tmp_path / "voice_report.json").read_text(encoding="utf8")) == report


@pytest.mark.parametrize("url", ["http://8.8.8.8", "http://user:pass@192.168.1.1", "http://192.168.1.1/path"])
def test_restricts_voicebox_to_local_http_origins(url):
    with pytest.raises(ValueError):
        voicebox_client._endpoint(url, local=False)


@pytest.mark.skipif(os.getenv("VIDEONEWS_LIVE_KOKORO") != "1", reason="requires installed local alignment")
def test_voicebox_wav_is_acoustically_aligned_locally(tmp_path, voicebox_http):
    endpoint, payloads, audio = voicebox_http
    config = copy.deepcopy(DEFAULTS)
    config["tts_voicebox"].update(local_url=endpoint, discover_lan=False,
                                   profile="Dani", excluded_profiles=[])
    text = "Un informe preliminar aporta pistas, pero todavía deja cuestiones abiertas."
    fixture = tmp_path / "source"
    fixture.mkdir()
    tts_service.synthesize(text, fixture, config, provider="kokoro")
    [chunk] = chunks(text)
    settings = config["tts_kokoro"]
    model_path = (tts_service.ROOT / settings["model_dir"]).resolve() / "kokoro-v1.0.onnx"
    key = hashlib.sha256(json.dumps([chunk, settings["voice"], 1.0,
                                    str(model_path), settings["alignment_model"]]).encode()).hexdigest()
    audio[chunk] = (fixture / "voice_chunks" / f"{key}.wav").read_bytes()
    report = tts_service.synthesize(text, tmp_path, config)
    assert report["provider"] == "voicebox"
    assert report["voice"] == "Dani" and report["location"] == "local"
    assert report["alignment_verified"]
    assert " ".join(w["word"] for w in report["words"]) == text
    assert payloads[0]["text"] == text
    assert (tmp_path / "narration.wav").is_file()
    assert (tmp_path / "word_boundaries.srt").is_file()
