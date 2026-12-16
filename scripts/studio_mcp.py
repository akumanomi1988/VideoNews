"""VideoNews AI Studio: local-first, review-gated orchestration of the existing engine.

No third-party API calls occur at import time. Never run this server on an
unauthenticated public network endpoint: it has filesystem and publishing powers.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import uuid
import copy
import sys
import traceback
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from scripts.atomic_storage import write_json, process_alive

_LOCK = threading.RLock()
_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="videonews-studio")
_ACTIVE_JOB_IDS: set[str] = set()
_ACTIVE_JOB_LOCK = threading.RLock()
_JOB_STDOUT_CONTEXT = threading.local()
_ID = re.compile(r"^[0-9a-f]{32}$")
_SUPPORTED = {"short": "9:16", "long": "16:9"}
_BRIEF_FIELDS = {
    "selection_mode", "selected_story", "alternatives", "verified_sources",
    "format", "aspect_ratio", "target_duration_seconds", "editorial_angle",
    "tone", "target_audience", "language", "narrative_concept", "opening_hook",
    "visual_strategy", "image_sources", "destination", "privacy_status",
    "approval_status", "duration_tolerance_seconds",
}
# working_title: the YouTube title the opening narration reads as its headline.
# editorial_stance: NewSphere's declared opinion on the story, kept apart from facts.
_BRIEF_OPTIONAL_FIELDS = {"editorial_format", "working_title", "editorial_stance"}


class StudioError(RuntimeError):
    pass


class _ThreadRoutedStdout:
    """Route noisy provider prints per worker thread without swapping process stdout."""
    def __init__(self, stream, worker_stream):
        self._stream = stream
        self._worker_stream = worker_stream

    def write(self, value):
        stream = self._worker_stream if getattr(_JOB_STDOUT_CONTEXT, "capture", False) else self._stream
        return stream.write(value)

    def flush(self):
        stream = self._worker_stream if getattr(_JOB_STDOUT_CONTEXT, "capture", False) else self._stream
        return stream.flush()

    def __getattr__(self, name):
        return getattr(self._stream, name)


def install_job_stdout_router() -> None:
    """Install only in the MCP host; background provider output must not hijack JSON-RPC stdout."""
    if not isinstance(sys.stdout, _ThreadRoutedStdout):
        sys.stdout = _ThreadRoutedStdout(sys.stdout, sys.stderr)


class VideoNewsStudio:
    def __init__(self, workspace: str | Path | None = None):
        self.workspace = Path(workspace or os.getenv("VIDEO_STUDIO_DIR", "output/studio")).resolve()
        self.workspace.mkdir(parents=True, exist_ok=True)
        (self.workspace / "_imports").mkdir(parents=True, exist_ok=True)
        jobs_dir = self.workspace / "jobs"
        if jobs_dir.is_dir():
            for path in jobs_dir.glob("[0-9a-f]" * 32 + ".json"):
                try:
                    record = json.loads(path.read_text(encoding="utf-8"))
                    if record.get("status") in ("queued", "running"):
                        if process_alive(record.get('worker_pid')):
                            continue
                        record["status"] = "interrupted"
                        record["error"] = "Studio process exited before the job completed; review artifacts before retrying."
                        write_json(path,record)
                except (OSError, json.JSONDecodeError):
                    continue

    def _dir(self, job_id: str) -> Path:
        if not _ID.fullmatch(job_id):
            raise ValueError("Invalid job identifier")
        return self.workspace / job_id

    def _read(self, job_id: str) -> dict[str, Any]:
        path = self._dir(job_id) / "project.json"
        if not path.is_file():
            raise StudioError("Project not found")
        return json.loads(path.read_text(encoding="utf-8"))

    def _save(self, project: dict[str, Any]) -> None:
        folder = self._dir(project["id"])
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / 'project.json', project)

    def _jobs_dir(self) -> Path:
        folder = self.workspace / "jobs"
        folder.mkdir(exist_ok=True)
        return folder

    def start_job(self, action: str, project_id: str, arguments: dict[str, Any] | None = None,
                  idempotency_key: str = "") -> dict:
        actions = {"generate_graphic", "generate_images", "generate_stock_images", "create_thumbnail", "generate_voice",
                   "generate_subtitles", "render_preview", "render_video"}
        if action not in actions:
            raise ValueError("Unsupported asynchronous studio action")
        if idempotency_key and not re.fullmatch(r"[A-Za-z0-9_-]{8,100}", idempotency_key):
            raise ValueError("idempotency_key must contain 8-100 safe characters")
        self._read(project_id)
        folder = self._jobs_dir()
        if idempotency_key:
            idem = folder / (hashlib.sha256(idempotency_key.encode()).hexdigest() + ".json")
            with _LOCK:
                if idem.is_file():
                    existing_id = json.loads(idem.read_text(encoding="utf-8"))["job_id"]
                    existing = self.get_job(existing_id)
                    if existing.get("action") != action or existing.get("project_id") != project_id:
                        raise StudioError("Idempotency key was already used for a different job")
                    return existing
        job_id = uuid.uuid4().hex
        record = {"job_id": job_id, "project_id": project_id, "action": action,
                  "status": "queued", "created_at": datetime.now(timezone.utc).isoformat(), "worker_pid": os.getpid(),
                  "worker_thread": "", "heartbeat_at": datetime.now(timezone.utc).isoformat(),
                  "result": None, "error": None, "error_trace": []}
        path = folder / (job_id + ".json")
        with _LOCK:
            write_json(path,record)
            if idempotency_key:
                write_json(idem,{"job_id":job_id})
        _JOB_EXECUTOR.submit(self._run_job, path, record, dict(arguments or {}))
        return {"job_id": job_id, "project_id": project_id, "status": "queued"}

    def _run_job(self, path: Path, record: dict[str, Any], arguments: dict[str, Any]) -> None:
        stop_heartbeat = threading.Event()
        with _ACTIVE_JOB_LOCK:
            _ACTIVE_JOB_IDS.add(record["job_id"])
        record["status"] = "running"
        record["worker_pid"] = os.getpid()
        record["worker_thread"] = threading.current_thread().name
        record["started_at"] = record["heartbeat_at"] = datetime.now(timezone.utc).isoformat()
        write_json(path, record)

        def heartbeat():
            while not stop_heartbeat.wait(10):
                record["heartbeat_at"] = datetime.now(timezone.utc).isoformat()
                write_json(path, record)

        heartbeat_thread = threading.Thread(target=heartbeat, name="videonews-job-heartbeat", daemon=True)
        heartbeat_thread.start()
        try:
            # redirect_stdout is process-global and can steal concurrent JSON-RPC replies.
            _JOB_STDOUT_CONTEXT.capture = True
            result = getattr(self, record["action"])(record["project_id"], **arguments)
            record["status"] = "succeeded"
            record["result"] = result
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = f"{type(exc).__name__}: {exc}"[:1000]
            record["error_trace"] = [
                {"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
                for frame in traceback.extract_tb(exc.__traceback__)[-12:]
            ]
        finally:
            _JOB_STDOUT_CONTEXT.capture = False
            stop_heartbeat.set()
            heartbeat_thread.join(timeout=2)
            record["finished_at"] = record["heartbeat_at"] = datetime.now(timezone.utc).isoformat()
            write_json(path, record)
            with _ACTIVE_JOB_LOCK:
                _ACTIVE_JOB_IDS.discard(record["job_id"])

    def get_job(self, job_id: str) -> dict:
        if not _ID.fullmatch(job_id):
            raise ValueError("Invalid job identifier")
        path = self._jobs_dir() / (job_id + ".json")
        if not path.is_file():
            raise StudioError("Job not found")
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("status") in ("queued", "running"):
            pid = record.get("worker_pid")
            same_process = pid == os.getpid()
            with _ACTIVE_JOB_LOCK:
                active_here = job_id in _ACTIVE_JOB_IDS
            try:
                heartbeat_at = datetime.fromisoformat(record.get("heartbeat_at", record.get("created_at", "")))
                if heartbeat_at.tzinfo is None:
                    heartbeat_at = heartbeat_at.replace(tzinfo=timezone.utc)
                stale_seconds = (datetime.now(timezone.utc) - heartbeat_at).total_seconds()
            except (TypeError, ValueError):
                stale_seconds = 10**9
            status = record.get("status")
            orphaned = not process_alive(pid)
            orphaned |= same_process and status == "running" and not active_here
            # A queued job may wait behind other work and has no worker heartbeat
            # yet. Only running jobs can be declared stale from a heartbeat.
            orphaned |= status == "running" and stale_seconds > 90
            if orphaned:
                record["status"] = "interrupted"
                record["error"] = "Studio worker is no longer active; inspect persisted artifacts before resuming."
                record["finished_at"] = datetime.now(timezone.utc).isoformat()
                write_json(path, record)
        return record

    @staticmethod
    def _config() -> dict[str, Any]:
        from scripts.runtime_config import load_runtime_config
        return load_runtime_config()

    @staticmethod
    def _chatbot(config: dict[str, Any]):
        from scripts.AI.natural_language_generation import Chatbot
        return Chatbot(
            language=config["article_settings"]["language"],
            model=config["article_settings"]["model"],
            providers=config["llm"]["providers"],
        )

    @staticmethod
    def _hash(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def _invalidate_review(self, project: dict[str, Any]) -> None:
        project.pop("approval_digest", None)
        project.pop("review_fingerprint", None)
        project.pop("owner_authorization", None)
        if not project.get('video'):
            project.pop('visual_timeline', None)
        project["status"] = "draft"

    @staticmethod
    def _revision(project: dict[str, Any], section: str, value: Any) -> None:
        """Keep an auditable, bounded history of ChatGPT-authored changes."""
        versions = project.setdefault("versions", [])
        versions.append({
            "version": len(versions) + 1,
            "section": section,
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "value": copy.deepcopy(value),
        })
        del versions[:-50]
        project["schema_version"] = 2

    def create_project(self, title: str, video_format: str = "long") -> dict:
        title = title.strip() if isinstance(title, str) else ""
        if not 5 <= len(title) <= 240:
            raise ValueError("title must contain 5-240 characters")
        if video_format not in _SUPPORTED:
            raise ValueError("video_format must be short or long")
        project = {
            "schema_version": 2, "id": uuid.uuid4().hex, "title": title,
            "visual_profile": "NewSphere Cinematic", "audio_settings": {},
            "music_selection": {"track": None, "reason": "No authorized music selected"},
            "production_preferences": {"target_duration_seconds": 240 if video_format == "long" else 60,
                                       "minimum_duration_seconds": 180 if video_format == "long" else 10,
                                       "duration_range_seconds": [180, 300] if video_format == "long" else [45, 75]},
            "format": video_format, "aspect_ratio": _SUPPORTED[video_format],
            "sources": [], "editorial_brief": {}, "script": "", "narration": [],
            "storyboard": [], "youtube_metadata": {}, "asset_records": [],
            "source_text": "", "source_url": "", "summary": "", "images": [],
            "voice": "", "word_boundaries": "", "subtitles": "", "video": "", "status": "draft",
            "video_id": "", "privacy": "private", "versions": [],
        }
        with _LOCK:
            self._revision(project, "project", {"title": title, "format": video_format})
            self._save(project)
        return self._public(project)

    def save_sources(self, job_id: str, sources: list[dict[str, Any]]) -> dict:
        if not isinstance(sources, list) or not 1 <= len(sources) <= 30:
            raise ValueError("sources must contain 1-30 source records")
        from scripts.url_safety import validate_public_url
        clean = []
        for source in sources:
            if not isinstance(source, dict):
                raise ValueError("each source must be an object")
            url = str(source.get("url", "")).strip()
            validate_public_url(url)
            clean.append({
                "title": str(source.get("title", ""))[:500], "url": url,
                "publisher": str(source.get("publisher", source.get("source", "")))[:200],
                "published_at": str(source.get("published_at", source.get("publishedAt", "")))[:100],
                "summary": str(source.get("summary", source.get("description", "")))[:5000],
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
            })
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            project["sources"] = clean
            project["source_url"] = clean[0]["url"]
            project["source_text"] = clean[0]["summary"]
            self._revision(project, "sources", clean)
            self._invalidate_review(project)
            self._save(project)
            return self._public(project)

    def save_editorial_brief(self, job_id: str, brief: dict[str, Any]) -> dict:
        brief = self._validate_editorial_brief(brief)
        from scripts.editorial_quality import format_range
        bounds = format_range(brief.get("editorial_format"))
        if bounds and not bounds[0] <= brief["target_duration_seconds"] <= bounds[1]:
            # Caught here, before paid images and voice, not after the render.
            raise ValueError(
                f"{brief['editorial_format']} targets {bounds[0]}-{bounds[1]} s, not "
                f"{brief['target_duration_seconds']} s; adjust the target or omit editorial_format "
                "for a classic single-story episode")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            previous = project.get("editorial_brief", {})
            if previous and previous != brief:
                content_keys = set(brief) - {"approval_status"}
                if any(previous.get(key) != brief.get(key) for key in content_keys):
                    brief["approval_status"] = "proposed"
                self._invalidate_brief_dependencies(project, previous, brief)
            project["format"] = brief["format"]
            project["aspect_ratio"] = brief["aspect_ratio"]
            project["editorial_brief"] = copy.deepcopy(brief)
            project["sources"] = [{"title": source["title"], "url": source["url"],
                                   "publisher": source["publisher"],
                                   "published_at": source["published_at"],
                                   "summary": source["supports"],
                                   "retrieved_at": datetime.now(timezone.utc).isoformat()}
                                  for source in brief["verified_sources"]]
            project["source_url"] = brief["selected_story"]["primary_url"]
            project["source_text"] = brief["selected_story"]["summary"]
            self._revision(project, "editorial_brief", brief)
            self._invalidate_review(project)
            self._save(project)
            return self._public(project)

    def rank_editorial_candidates(self, candidates: list[dict]) -> dict:
        """Read-only editorial ranking based on explicitly reviewed criteria."""
        from scripts.editorial_quality import rank_candidates
        if not 1 <= len(candidates) <= 20:
            raise ValueError("Supply 1–20 editorial assessments")
        published_urls = set()
        with _LOCK:
            for entry in self.list_projects(limit=100):
                if entry["status"] == "published":
                    published_urls.update(s["url"] for s in self._read(entry["id"]).get("sources", []))
        return rank_candidates(candidates, published_urls)

    def find_related_videos(self, job_id: str, terms: list[str], limit: int = 5) -> dict:
        from scripts.editorial_overlays import words

        if not 1 <= limit <= 20 or not 1 <= len(terms) <= 12:
            raise ValueError('Supply up to twelve search terms and a limit of 1–20')
        queries = [' '.join(words(term)) for term in terms]
        if any(not query for query in queries):
            raise ValueError('Related search terms must contain words')
        with _LOCK:
            self._read(job_id)
            candidates = []
            for entry in self.list_projects(limit=100):
                if entry['id'] == job_id or entry['status'] != 'published':
                    continue
                candidate = self._read(entry['id'])
                video_id = candidate.get('video_id', '')
                if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
                    continue
                title = ' '.join(words(candidate['title']))
                tags = ' '.join(words(' '.join(candidate.get('youtube_metadata', {}).get('tags', []))))
                matches = [query for query in queries if f' {query} ' in f' {title} {tags} ']
                if matches:
                    candidates.append({'project_id': candidate['id'], 'title': candidate['title'],
                                       'video_id': video_id, 'matched_terms': matches})
        candidates.sort(key=lambda candidate: len(candidate['matched_terms']), reverse=True)
        return {'candidates': candidates[:limit], 'editorial_review_required': True}

    def plan_end_screen(self, job_id: str, related_project_id: str,
                        relationship: str, playlist_id: str | None = None) -> dict:
        """Record a manual YouTube Studio handoff for a local master."""
        if not relationship.strip() or len(relationship) > 500:
            raise ValueError("State the editorial relationship in 1–500 characters")
        if playlist_id is not None and not re.fullmatch(r"[A-Za-z0-9_-]{10,100}", playlist_id):
            raise ValueError("Invalid playlist ID")
        with _LOCK:
            project = self._read(job_id)
            related = self._read(related_project_id)
            if (job_id == related_project_id or related["status"] != "published"
                    or not re.fullmatch(r"[A-Za-z0-9_-]{11}", related.get("video_id") or "")):
                raise ValueError("Choose a different published Studio project")
            if project["aspect_ratio"] != "16:9" or not project.get("video"):
                raise ValueError("A rendered landscape master is required")
            file = Path(project["video"])
            duration = self._probe_duration(file)
            if duration < 25:
                raise ValueError("YouTube end screens require at least 25 seconds")
            plan = {
                "project_id": job_id, "file_sha256": self._hash(file),
                "start_seconds": round(duration - 18, 3), "end_seconds": round(duration, 3),
                "related_video_id": related["video_id"], "related_title": related["title"],
                "relationship": relationship.strip(), "playlist_id": playlist_id,
                "placement": "Fit above subtitles in reviewed empty image space",
                "suggested_normalized_bounds": {"x": 0.55, "y": 0.24, "w": 0.38, "h": 0.36},
                "studio_steps": [
                    "Open the published video in YouTube Studio and choose End screen.",
                    "Add the related video or the selected playlist and review the placement on mobile.",
                    "Verify the saved element in the editor and use the End screens analytics report after release.",
                ],
                "state": "manual_youtube_studio_pending",
            }
            target = self._dir(job_id) / "end_screen_plan.json"
            target.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
            return {**plan, "path": str(target)}

    @staticmethod
    def _validate_editorial_brief(brief: dict[str, Any]) -> dict[str, Any]:
        """Validate the stable conversational brief contract without editorial inference."""
        if not isinstance(brief, dict) or len(json.dumps(brief, ensure_ascii=False)) > 20000:
            raise ValueError("brief must be an object no larger than 20000 characters")
        unknown = set(brief) - _BRIEF_FIELDS - _BRIEF_OPTIONAL_FIELDS
        missing = _BRIEF_FIELDS - set(brief)
        if unknown or missing:
            raise ValueError(f"brief schema mismatch; missing={sorted(missing)}, unknown={sorted(unknown)}")
        if brief["selection_mode"] not in ("manual", "delegated"):
            raise ValueError("selection_mode must be manual or delegated")
        if brief["format"] not in _SUPPORTED or brief["aspect_ratio"] != _SUPPORTED[brief["format"]]:
            raise ValueError("format and aspect_ratio must be short/9:16 or long/16:9")
        if "editorial_format" in brief and (
                brief["format"] != "long"
                or brief["editorial_format"] not in ("DAILY_BRIEF", "DEEP_DIVE", "BREAKING_EXPLAINER")):
            raise ValueError("Unsupported editorial format for this production")
        for key, limit in (("working_title", 100), ("editorial_stance", 1000)):
            if key in brief and (not isinstance(brief[key], str) or not brief[key].strip()
                                 or len(brief[key]) > limit):
                raise ValueError(f"{key} must be a non-empty string up to {limit} characters")
        duration = brief["target_duration_seconds"]
        if isinstance(duration, bool) or not isinstance(duration, int) or not 10 <= duration <= 3600:
            raise ValueError("target_duration_seconds must be an integer from 10 to 3600")
        tolerance = brief["duration_tolerance_seconds"]
        if isinstance(tolerance, bool) or not isinstance(tolerance, int) or not 3 <= tolerance <= 300:
            raise ValueError("duration_tolerance_seconds must be an integer from 3 to 300")
        if brief["privacy_status"] not in ("public", "private", "unlisted"):
            raise ValueError("privacy_status must be public, private, or unlisted")
        if brief["approval_status"] not in ("proposed", "approved"):
            raise ValueError("approval_status must be proposed or approved")
        text_fields = ("editorial_angle", "tone", "target_audience", "language",
                       "narrative_concept", "opening_hook", "visual_strategy", "destination")
        for key in text_fields:
            value = brief[key]
            if not isinstance(value, str) or not value.strip() or len(value) > 2000:
                raise ValueError(f"{key} must be a non-empty string up to 2000 characters")
        if brief["destination"].casefold() != "newsphere":
            raise ValueError("destination must be NewSphere")
        story = brief["selected_story"]
        story_fields = {"title", "summary", "primary_url", "why_selected"}
        if not isinstance(story, dict) or set(story) != story_fields:
            raise ValueError("selected_story must contain title, summary, primary_url, and why_selected")
        for key, maximum in (("title", 500), ("summary", 3000), ("why_selected", 2000)):
            if not isinstance(story[key], str) or not story[key].strip() or len(story[key]) > maximum:
                raise ValueError(f"selected_story.{key} is empty or too long")
        from scripts.url_safety import validate_public_url
        validate_public_url(story["primary_url"])
        if not isinstance(brief["verified_sources"], list) or not 1 <= len(brief["verified_sources"]) <= 30:
            raise ValueError("verified_sources must contain 1-30 references")
        for source in brief["verified_sources"]:
            if not isinstance(source, dict) or set(source) != {"title", "url", "publisher", "published_at", "supports"}:
                raise ValueError("verified sources require title, url, publisher, published_at, and supports")
            if any(not isinstance(source[k], str) or not source[k].strip()
                   for k in ("title", "url", "publisher", "supports")):
                raise ValueError("verified source title, url, publisher, and supports are required")
            validate_public_url(source["url"])
            if not isinstance(source["published_at"], str):
                raise ValueError("verified source published_at must be a string")
        if story["primary_url"] not in {source["url"] for source in brief["verified_sources"]}:
            raise ValueError("selected_story.primary_url must be one of the verified_sources")
        if not isinstance(brief["alternatives"], list) or len(brief["alternatives"]) > 20:
            raise ValueError("alternatives must be a list of up to 20 candidates")
        for candidate in brief["alternatives"]:
            if not isinstance(candidate, dict) or set(candidate) != {"title", "primary_url", "reason"}:
                raise ValueError("each alternative requires title, primary_url, and reason")
            if any(not isinstance(candidate[k], str) or not candidate[k].strip()
                   for k in ("title", "primary_url", "reason")):
                raise ValueError("alternative title, primary_url, and reason are required")
            validate_public_url(candidate["primary_url"])
        if not isinstance(brief["image_sources"], list) or not 1 <= len(brief["image_sources"]) <= 20:
            raise ValueError("image_sources must be a list of 1-20 approved source strategies")
        if any(not isinstance(item, str) or not item.strip() or len(item) > 300
               for item in brief["image_sources"]):
            raise ValueError("image_sources entries must be non-empty strings up to 300 characters")
        return copy.deepcopy(brief)

    @staticmethod
    def _invalidate_brief_dependencies(project: dict, old: dict, new: dict) -> None:
        """Clear only artifacts downstream of changed editorial decisions."""
        changed = {key for key in _BRIEF_FIELDS | {"editorial_format"} if old.get(key) != new.get(key)}
        old_story = old.get("selected_story", {})
        new_story = new.get("selected_story", {})
        story_changed = old_story.get("primary_url") != new_story.get("primary_url")
        narrative_changed = (story_changed or old.get("verified_sources") != new.get("verified_sources")
                             or bool(changed & {"editorial_angle", "tone", "target_audience", "language",
                                               "narrative_concept", "opening_hook", "editorial_format"}))
        if narrative_changed:
            project["script"] = ""
            project["narration"] = []
            project["summary"] = ""
            for scene in project.get("storyboard", []):
                scene["narration"] = ""
            project["voice"] = project["word_boundaries"] = ""
            project["subtitles"] = project["video"] = ""
            project["preview"] = ""
        if story_changed:
            project["storyboard"] = []
            project["images"] = []
            project["asset_records"] = []
        if new_story.get("primary_url"):
            project["source_url"] = new_story["primary_url"]
        if "target_duration_seconds" in changed and not narrative_changed:
            project["script"] = ""
            project["narration"] = []
            for scene in project.get("storyboard", []):
                scene["narration"] = ""
            project["voice"] = project["word_boundaries"] = ""
            project["subtitles"] = project["video"] = ""
        if changed & {"visual_strategy", "image_sources", "format", "aspect_ratio"}:
            project["images"] = []
            project["asset_records"] = []
            for scene in project.get("storyboard", []):
                scene["asset_ids"] = []
            project["video"] = ""
        if changed & {"format", "aspect_ratio", "visual_strategy", "target_duration_seconds"}:
            project["video"] = ""
            project["preview"] = ""
            metadata = project.get("youtube_metadata", {})
            metadata["thumbnail_path"] = ""
        if "privacy_status" in changed or "destination" in changed:
            project["youtube_metadata"] = project.get("youtube_metadata", {})

    def save_script(self, job_id: str, narration: str | list[dict[str, Any]]) -> dict:
        if isinstance(narration, str):
            text = narration.strip()
            segments = [{"text": text, "scene_id": "scene-1"}] if text else []
        elif isinstance(narration, list):
            if not 1 <= len(narration) <= 200:
                raise ValueError("narration must contain 1-200 segments")
            segments = []
            for index, segment in enumerate(narration, 1):
                if not isinstance(segment, dict) or not isinstance(segment.get("text"), str):
                    raise ValueError("each narration segment must include text")
                text_part = segment["text"].strip()
                if not text_part or len(text_part) > 4000:
                    raise ValueError("narration segment text must contain 1-4000 characters")
                segments.append({"text": text_part, "scene_id": str(segment.get("scene_id", f"scene-{index}"))[:100]})
            text = " ".join(item["text"] for item in segments)
        else:
            raise ValueError("narration must be text or a list of segments")
        if not 30 <= len(text) <= 20000:
            raise ValueError("script must contain 30-20000 characters")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            changed = project.get("script") != text
            project["script"] = text
            project["narration"] = segments
            project["summary"] = ""
            self._revision(project, "script", {"narration": segments})
            if changed:
                scene_ids = [segment["scene_id"] for segment in segments]
                storyboard = project.get("storyboard", [])
                if storyboard and scene_ids == [scene.get("id") for scene in storyboard]:
                    narration_by_scene = {segment["scene_id"]: segment["text"] for segment in segments}
                    for scene in storyboard:
                        scene["narration"] = narration_by_scene[scene["id"]]
                else:
                    project["storyboard"] = []
                    project["images"] = []
                    project["asset_records"] = []
                project["voice"] = project["word_boundaries"] = ""
                project["subtitles"] = project["video"] = ""
                project["preview"] = ""
            self._invalidate_review(project)
            self._save(project)
            from scripts.editorial_quality import script_diagnostics
            # Report opening, CTA and length problems before voice and images
            # are paid for; the same checks run again on the rendered video.
            return dict(self._public(project), script_diagnostics=script_diagnostics(project))

    def save_editorial_review(self, job_id: str, review: dict[str, Any]) -> dict:
        from scripts.editorial_review import validate_review

        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            evidence = validate_review(project, review)
            project['editorial_review'] = evidence
            self._revision(project, 'editorial_review', evidence)
            self._save(project)
            return evidence

    def save_storyboard(self, job_id: str, scenes: list[dict[str, Any]]) -> dict:
        if not isinstance(scenes, list) or not 1 <= len(scenes) <= 60:
            raise ValueError("storyboard must contain 1-60 scenes")
        normalized = []
        scene_ids = set()
        allowed_fields = {"id", "narration", "visual_prompt", "visual_concept", "style",
                          "composition", "camera_movement", "transition", "documented_facts",
                          "semantic_review_required", "on_screen_text", "visual_type",
                          "duration_seconds", "asset_ids", "callouts"}
        for index, scene in enumerate(scenes, 1):
            if not isinstance(scene, dict):
                raise ValueError("each scene must be an object")
            unknown = set(scene) - allowed_fields
            if unknown:
                raise ValueError("unknown storyboard scene fields: " + ", ".join(sorted(unknown)))
            scene_id = str(scene.get("id", f"scene-{index}"))[:100]
            if not scene_id or scene_id in scene_ids:
                raise ValueError("scene IDs must be non-empty and unique")
            scene_ids.add(scene_id)
            visual_prompt = scene.get("visual_prompt", "")
            narration = scene.get("narration", "")
            facts = scene.get("documented_facts", [])
            asset_ids = scene.get("asset_ids", [])
            movement = scene.get("camera_movement", "slow_push_in")
            transition = scene.get("transition", "crossfade")
            visual_type = scene.get("visual_type", "illustration")
            if not isinstance(narration, str) or not narration.strip() or len(narration) > 4000:
                raise ValueError(f"scene {scene_id} needs a narration fragment of 1-4000 characters")
            if not isinstance(visual_prompt, str) or not 5 <= len(visual_prompt.strip()) <= 1500:
                raise ValueError(f"scene {scene_id} visual_prompt must contain 5-1500 characters")
            if not isinstance(facts, list) or len(facts) > 20 or any(not isinstance(item, str) or len(item) > 500 for item in facts):
                raise ValueError(f"scene {scene_id} documented_facts must be a list of up to 20 short strings")
            if not isinstance(asset_ids, list) or len(asset_ids) > 20 or any(not isinstance(item, str) for item in asset_ids):
                raise ValueError(f"scene {scene_id} asset_ids must be a list of asset identifiers")
            if movement not in {"slow_push_in", "slow_pull_out", "subtle_pan_left", "subtle_pan_right", "static"}:
                raise ValueError(f"scene {scene_id} has an unsupported camera_movement")
            if transition not in {"crossfade", "dissolve", "fade"}:
                raise ValueError(f"scene {scene_id} has an unsupported transition")
            if visual_type not in {"illustration", "graphic", "diagram", "map", "data_visualization", "documentary_source", "stock_photo"}:
                raise ValueError(f"scene {scene_id} has an unsupported visual_type")
            semantic_review_required = scene.get("semantic_review_required", True)
            if type(semantic_review_required) is not bool:
                raise ValueError(f"scene {scene_id} semantic_review_required must be boolean")
            normalized.append({
                "id": scene_id,
                "narration": narration.strip(),
                "visual_prompt": visual_prompt,
                "visual_concept": str(scene.get("visual_concept", visual_prompt))[:1000],
                "style": str(scene.get("style", "NewSphere Cinematic"))[:100],
                "composition": str(scene.get("composition", "Centered focal point with platform-safe margins"))[:500],
                "camera_movement": movement,
                "transition": transition,
                "documented_facts": [value[:500] for value in facts],
                "semantic_review_required": semantic_review_required,
                "on_screen_text": str(scene.get("on_screen_text", ""))[:500],
                "visual_type": visual_type,
                "duration_seconds": scene.get("duration_seconds"),
                "asset_ids": list(scene.get("asset_ids", []))[:20],
                "callouts": copy.deepcopy(scene.get("callouts", [])),
            })
            duration = normalized[-1]["duration_seconds"]
            if duration is not None and (not isinstance(duration, (int, float)) or not 0.2 <= duration <= 120):
                raise ValueError("scene duration must be between 0.2 and 120 seconds")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            from scripts.editorial_overlays import validate_callouts
            source_urls = {source.get("url") for source in project.get("sources", [])}
            for scene in normalized:
                validate_callouts(scene["callouts"], source_urls)
                if scene["callouts"] and project["aspect_ratio"] != "16:9":
                    raise ValueError("editorial callouts currently require landscape layout")
            previous = {scene["id"]: scene for scene in project.get("storyboard", [])}
            unchanged_scene_ids = {
                scene["id"] for scene in normalized
                if scene["id"] in previous
                and scene["visual_prompt"] == previous[scene["id"]].get("visual_prompt", "")
                and scene["visual_type"] == previous[scene["id"]].get("visual_type", "illustration")
                and scene["narration"] == previous[scene["id"]].get("narration", "")
                and scene["visual_concept"] == previous[scene["id"]].get("visual_concept", "")
                and scene["composition"] == previous[scene["id"]].get("composition", "")
                and scene["style"] == previous[scene["id"]].get("style", "NewSphere Cinematic")
                and scene["documented_facts"] == previous[scene["id"]].get("documented_facts", [])
            }
            retained_assets = [
                asset for asset in project.get("asset_records", [])
                if asset.get("scene_id") in unchanged_scene_ids
            ]
            scene_order = {scene["id"]: index for index, scene in enumerate(normalized)}
            retained_assets.sort(key=lambda asset: scene_order[asset["scene_id"]])
            retained_by_scene: dict[str, list[str]] = {}
            for asset in retained_assets:
                retained_by_scene.setdefault(asset["scene_id"], []).append(asset["id"])
            for scene in normalized:
                scene["asset_ids"] = retained_by_scene.get(scene["id"], [])
            project["storyboard"] = normalized
            project["asset_records"] = retained_assets
            project["images"] = [asset["path"] for asset in retained_assets]
            project["video"] = ""
            self._revision(project, "storyboard", normalized)
            self._invalidate_review(project)
            self._save(project)
            return self._public(project)

    def save_youtube_metadata(self, job_id: str, metadata: dict[str, Any]) -> dict:
        if not isinstance(metadata, dict):
            raise ValueError("metadata must be an object")
        title = str(metadata.get("title", "")).strip()
        description = str(metadata.get("description", "")).strip()
        tags = metadata.get("tags", [])
        if not 5 <= len(title) <= 100 or len(description) > 5000 or not isinstance(tags, list):
            raise ValueError("invalid YouTube title, description or tags")
        candidates = metadata.get("title_candidates", [])
        concepts = metadata.get("thumbnail_concepts", [])
        for key, values, count, limit in (("title_candidates", candidates, 3, 100),
                                          ("thumbnail_concepts", concepts, 2, 1000)):
            if not isinstance(values, list) or (values and len(values) != count):
                raise ValueError(f"{key} must contain exactly {count} options when supplied")
            if any(not isinstance(value, str) or not value.strip() or len(value) > limit for value in values):
                raise ValueError(f"{key} contains an invalid option")
        if not isinstance(metadata.get("contains_synthetic_media", False), bool):
            raise ValueError("contains_synthetic_media must be a boolean")
        hashtags = metadata.get("hashtags", [])
        if not isinstance(hashtags, list) or any(not isinstance(tag, str) for tag in hashtags):
            raise ValueError("hashtags must be a list of strings")
        from scripts.packaging_quality import normalize_hashtag, packaging_diagnostics
        if metadata.get("thumbnail_layout", "overlay") not in ("overlay", "framed", "rubber_hose"):
            raise ValueError("thumbnail_layout must be overlay, framed or rubber_hose")
        clean = {"title": title, "description": description,
                 "tags": [str(tag)[:60] for tag in tags[:30]],
                 "hashtags": list(dict.fromkeys(
                     tag for tag in (normalize_hashtag(value) for value in hashtags[:15]) if tag)),
                 "thumbnail_concept": str(metadata.get("thumbnail_concept", ""))[:1000],
                 "thumbnail_text": str(metadata.get("thumbnail_text", title))[:100],
                 "thumbnail_scene_id": str(metadata.get("thumbnail_scene_id", ""))[:100],
                 "thumbnail_layout": str(metadata.get("thumbnail_layout", "overlay")),
                 "thumbnail_path": "",
                 "language": str(metadata.get("language", "es"))[:10],
                 "category_id": str(metadata.get("category_id", "25"))[:4],
                 # This is the YouTube declaration, separate from asset provenance.
                 "contains_synthetic_media": metadata.get("contains_synthetic_media", False),
                 "title_candidates": candidates, "thumbnail_concepts": concepts}
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            credit=(project.get('music_selection',{}).get('track') or {}).get('attribution','')
            from scripts.music_credit import apply_credit
            clean['description']=apply_credit(clean['description'],credit)
            project["youtube_metadata"] = clean
            project["title"] = title
            project["summary"] = description
            self._revision(project, "youtube_metadata", clean)
            self._invalidate_review(project)
            self._save(project)
            # Report a silent opening, a label-list thumbnail or broken hashtags
            # while they are still cheap to fix.
            return dict(self._public(project), packaging_diagnostics=packaging_diagnostics(project))

    def research_news(self, query: str, language: str = "es", limit: int = 10,
                      country: str = "es", category: str = "") -> dict:
        """Read-only search. Results are source leads, not verified claims."""
        if not query.strip() or len(query) > 200:
            raise ValueError("query must contain 1-200 characters")
        if not 1 <= limit <= 20:
            raise ValueError("limit must be 1-20")
        config = self._config()
        api_key = config["serpapi"]["api_key"]
        if not api_key:
            raise StudioError("SERPAPI_API_KEY is required for news research")
        from scripts.url_safety import validate_public_url
        from scripts.DataFetcher.serpapi_client import SerpAPIProvider
        provider = SerpAPIProvider(api_key=api_key, use_cache=config["serpapi"]["use_cache"],
                                   cache_ttl_hours=config["serpapi"]["cache_ttl_hours"])
        if not re.fullmatch(r"[a-zA-Z]{2}", country):
            raise ValueError("country must be a two-letter country code")
        if category and category not in ("business", "entertainment", "general", "health", "science", "sports", "technology"):
            raise ValueError("Unsupported news category")
        from difflib import SequenceMatcher
        from scripts.dbControllers.processed_news_controller import is_url_processed
        processed_projects = []
        recent_published_projects = []
        for path in sorted(self.workspace.glob("[0-9a-f]" * 32 + "/project.json"),
                           key=lambda item: item.stat().st_mtime, reverse=True)[:200]:
            try:
                saved = json.loads(path.read_text(encoding="utf-8"))
                saved_title = str(saved.get("editorial_brief", {}).get("selected_story", {}).get("title")
                                  or saved.get("title", ""))
                processed_projects.append((saved.get("id", path.parent.name), saved_title))
                published_at = saved.get("published_at")
                if saved.get("status") == "published" and published_at:
                    from dateutil import parser as dateparser
                    parsed_published = dateparser.parse(str(published_at))
                    if parsed_published.tzinfo is None:
                        parsed_published = parsed_published.replace(tzinfo=timezone.utc)
                    if (datetime.now(timezone.utc) - parsed_published.astimezone(timezone.utc)).days <= 30:
                        recent_published_projects.append((saved.get("id", path.parent.name), saved_title,
                                                          published_at))
            except (OSError, json.JSONDecodeError, ValueError, TypeError, OverflowError):
                continue
        raw = provider.search_news(query, language=language, country=country,
                                   category=category or None, limit=limit)
        articles = []
        for item in raw:
            title = str(item.get("title", ""))
            duplicate_of = next((entry["url"] for entry in articles
                                 if SequenceMatcher(None, title.lower(), entry["title"].lower()).ratio() >= 0.82), None)
            url = str(item.get("url", ""))
            try:
                validate_public_url(url)
                url_validated = True
            except ValueError:
                url_validated = False
            source = item.get("source", "")
            source_name = (source.get("name", source.get("title", ""))
                           if isinstance(source, dict) else str(source))
            published_at = item.get("publishedAt")
            published_at_iso = None
            age_hours = None
            publication_date_in_future = False
            if published_at:
                try:
                    from dateutil import parser as dateparser
                    parsed_date = dateparser.parse(str(published_at).replace(" UTC", ""))
                    if parsed_date.tzinfo is None:
                        parsed_date = parsed_date.replace(tzinfo=timezone.utc)
                    published_at_iso = parsed_date.isoformat()
                    age_delta_hours = (datetime.now(timezone.utc) - parsed_date.astimezone(timezone.utc)).total_seconds() / 3600
                    publication_date_in_future = age_delta_hours < -12
                    if not publication_date_in_future:
                        age_hours = max(0.0, age_delta_hours)
                except (ValueError, TypeError, OverflowError):
                    pass
            try:
                already_processed = bool(url and is_url_processed(url))
            except Exception:
                already_processed = False
            prior_match = next(({"project_id": project_id, "title": prior_title}
                                for project_id, prior_title in processed_projects
                                if prior_title and SequenceMatcher(None, title.casefold(),
                                                                  prior_title.casefold()).ratio() >= 0.78), None)
            recent_match = next(({"project_id": project_id, "title": prior_title,
                                  "published_at": date, "match_type": "title_similarity_heuristic"}
                                 for project_id, prior_title, date in recent_published_projects
                                 if prior_title and SequenceMatcher(None, title.casefold(),
                                                                   prior_title.casefold()).ratio() >= 0.78), None)
            freshness = ("unknown" if age_hours is None or publication_date_in_future else "last_24_hours" if age_hours <= 24
                         else "last_7_days" if age_hours <= 168 else "older_than_7_days")
            duplicate_group = (duplicate_of or url) if url else None
            articles.append({
                "title": title, "url": url, "url_validated": url_validated,
                "description": item.get("description", ""), "source": source_name,
                "publishedAt": published_at, "published_at_iso": published_at_iso,
                "age_hours": round(age_hours, 1) if age_hours is not None else None,
                "freshness_heuristic": freshness,
                "already_processed": already_processed, "duplicate_of": duplicate_of,
                "duplicate_group": duplicate_group,
                "similar_processed_project": prior_match,
                "similar_recently_published_newssphere_project": recent_match,
                "publication_date_in_future": publication_date_in_future,
                "evidence_status": "unverified_search_lead",
            })
        return {"query": query, "country": country.lower(), "language": language,
                "count": len(articles), "articles": articles,
                "evaluation_rubric": {"freshness": "derived from published date when present; not a popularity metric",
                                      "duplicates": "title similarity is a heuristic; corroborate event identity",
                                      "topic_history": "URL and title similarity against local projects only",
                                      "viewer_interest": "editorial judgment only; no audience analytics supplied"},
                "editorial_note": "These are unverified leads. Retrieve original material and corroborate claims before selection or production."}

    def retrieve_article(self, url: str) -> dict:
        from scripts.DataFetcher.news_extractor import NewsExtractor
        from scripts.url_safety import validate_public_url
        validate_public_url(url)
        article = NewsExtractor().extract_article(url)
        if not article or not article.text:
            raise StudioError("Could not extract article text from the supplied source")
        return {"title": article.title[:500], "url": url,
                "authors": article.authors[:20], "published_at": str(article.publish_date or ""),
                "text": article.text[:12000], "truncated": len(article.text) > 12000}

    def create_script(self, title: str, source_text: str, source_url: str = "",
                      video_format: str = "short") -> dict:
        """Compatibility helper that persists caller-authored text without invoking an LLM."""
        if video_format not in _SUPPORTED:
            raise ValueError("video_format must be short or long")
        title = title.strip()
        source_text = source_text.strip()
        if not 5 <= len(title) <= 240 or not 30 <= len(source_text) <= 12000:
            raise ValueError("title (5-240) and source_text (30-12000) required")
        project = self.create_project(title, video_format)
        if source_url:
            self.save_sources(project["id"], [{"url": source_url, "title": title, "summary": source_text}])
        return self.save_script(project["id"], source_text)

    @staticmethod
    def _public(project: dict) -> dict:
        return {key: value for key, value in project.items()
                if key not in ("approval_digest", "review_fingerprint")}

    def get_project(self, job_id: str) -> dict:
        with _LOCK:
            return self._public(self._read(job_id))

    def list_assets(self, job_id: str) -> list[dict[str, Any]]:
        with _LOCK:
            return copy.deepcopy(self._read(job_id).get("asset_records", []))

    def revise_script(self, job_id: str, script: str) -> dict:
        if len(script.strip()) < 30 or len(script) > 20000:
            raise ValueError("script must be 30-20000 characters")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            project["script"] = script.strip()
            for key, value in (("voice", ""), ("word_boundaries", ""),
                               ("subtitles", ""), ("video", ""), ("preview", "")):
                project[key] = value
            storyboard = project.get("storyboard", [])
            if len(storyboard) == 1 and storyboard[0].get("id") == "scene-1":
                storyboard[0]["narration"] = script.strip()
                project["narration"] = [{"scene_id": "scene-1", "text": script.strip()}]
            else:
                project["narration"] = []
                project["storyboard"] = []
                project["images"] = []
                project["asset_records"] = []
            self._invalidate_review(project)
            self._save(project)
            return self._public(project)

    @staticmethod
    def _require_editable(project: dict) -> None:
        if project["status"] in ("uploading", "upload_unknown", "published"):
            raise StudioError("Publication underway or completed; create a new project")

    @classmethod
    def _require_approved_brief(cls, project: dict) -> dict:
        brief = cls._validate_editorial_brief(project.get("editorial_brief", {}))
        if brief["approval_status"] != "approved":
            raise StudioError("The active editorial brief is only a proposal; approve it before production")
        from scripts.editorial_quality import minimum_duration_seconds
        minimum = minimum_duration_seconds(project)
        if brief["format"] == "long" and brief["target_duration_seconds"] < minimum:
            raise StudioError(f"The long-form workflow requires at least {minimum} seconds")
        if project.get("format") != brief["format"] or project.get("aspect_ratio") != brief["aspect_ratio"]:
            raise StudioError("Project format conflicts with the approved editorial brief")
        source_urls = {item.get("url") for item in project.get("sources", [])}
        if not source_urls or brief["selected_story"]["primary_url"] not in source_urls:
            raise StudioError("Save the approved story's verified source references before production")
        return brief

    def generate_images(self, job_id: str, prompts: list[str] | None = None,
                        count: int | None = None, style: str = "RUBBER_HOSE") -> dict:
        """Generate exactly one original AI visual for each missing storyboard scene.

        Completed scene assets are hash-verified and retained across retries. There is
        deliberately no stock or placeholder fallback in this production path.
        """
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            self._require_approved_brief(project)
            # Load the repository .env before checking process-level switches.
            # studio_status() previously happened to import runtime_config first,
            # which masked this ordering bug during interactive runs; background
            # jobs must work when generate_images is the first MCP call.
            config = self._config()
            scenes = project.get("storyboard", [])
            if not scenes:
                raise StudioError("Save a scene-by-scene storyboard before generating images")
            if os.getenv("VIDEO_ENABLE_PAID_IMAGE_GENERATION", "false").lower() not in ("1", "true", "yes"):
                raise StudioError("Paid image generation is disabled; explicitly import reviewed assets instead")
            max_scenes = int(os.getenv("VIDEO_IMAGE_MAX_SCENES_PER_JOB", "12"))
            if not 1 <= max_scenes <= 60:
                raise StudioError(f"Storyboard exceeds VIDEO_IMAGE_MAX_SCENES_PER_JOB ({max_scenes})")
            if count is not None and count != len(scenes):
                raise ValueError("count must equal the storyboard scene count; scene mapping is exact")
            if prompts is not None and (not isinstance(prompts, list) or len(prompts) != len(scenes)):
                raise ValueError("prompts must contain exactly one prompt per storyboard scene")
            prompt_by_scene = {scene["id"]: (prompts[index] if prompts is not None else scene.get("visual_prompt", ""))
                               for index, scene in enumerate(scenes)}
            if any(not isinstance(prompt, str) or not 5 <= len(prompt.strip()) <= 1500
                   for prompt in prompt_by_scene.values()):
                raise StudioError("Every storyboard scene needs a specific 5-1500 character visual_prompt")
            for scene in scenes:
                conflicting_ratio = "16:9" if project["aspect_ratio"] == "9:16" else "9:16"
                if conflicting_ratio in prompt_by_scene[scene["id"]]:
                    raise StudioError(f"Scene {scene['id']} visual prompt conflicts with the approved aspect ratio")
                details = [scene.get("visual_concept", ""), scene.get("composition", "")]
                if scene.get("documented_facts"):
                    details.append("Source-supported context: " + "; ".join(scene["documented_facts"]))
                details.append("AI-generated illustrative representation, not documentary evidence; no fake logos, captions, or invented data")
                base_prompt = prompt_by_scene[scene["id"]].strip()
                unique_details = [str(item).strip() for item in details if str(item).strip()
                                  and str(item).strip().casefold() not in base_prompt.casefold()]
                prompt_by_scene[scene["id"]] = base_prompt + ". " + ". ".join(unique_details)
            if any(not isinstance(prompt, str) or len(prompt.strip()) > 2000
                   for prompt in prompt_by_scene.values()):
                raise StudioError("Enriched scene prompts must be at most 2000 characters")
            from scripts.AI.text_to_image import FluxImageGenerator, StylePreset, AspectRatio
            if style not in StylePreset.__members__:
                raise ValueError("Invalid image style: " + style)
            records = project.setdefault("asset_records", [])
            scene_order = {scene["id"]: index for index, scene in enumerate(scenes)}
            records.sort(key=lambda record: scene_order.get(record.get("scene_id"), len(scene_order)))
            missing = []
            for scene in scenes:
                valid = [record for record in records if record.get("scene_id") == scene["id"]
                         and Path(record.get("path", "")).is_file()
                         and record.get("sha256") == self._hash(Path(record["path"]))]
                if valid:
                    scene["asset_ids"] = [record["id"] for record in valid]
                else:
                    missing.append(scene)
            if len(missing) > max_scenes:
                raise StudioError(f"Missing storyboard images exceed VIDEO_IMAGE_MAX_SCENES_PER_JOB ({max_scenes})")
            if not missing:
                project["images"] = [record["path"] for scene in scenes for record in records
                                      if record.get("scene_id") == scene["id"]]
                self._save(project)
                return {"job_id": job_id, "images": project["images"], "generated": 0,
                        "resumed": True, "assets": records}
            folder = self._dir(job_id)
            image_dir = folder / "images"
            image_dir.mkdir(exist_ok=True)
            azure = config["azure_images"]
            generator = FluxImageGenerator(
                output_dir=str(image_dir), azure_endpoint=azure.get("endpoint"),
                azure_api_key=azure.get("api_key"), azure_model=azure.get("model", "MAI-Image-2e"))
            generator.preflight()
            ratio = AspectRatio.SHORTS if project["format"] == "short" else AspectRatio.LANDSCAPE
            generated_count = 0
            for scene in missing:
                scene_id = scene["id"]
                prompt = prompt_by_scene[scene_id]
                generated = Path(generator.generate_image(prompt, StylePreset[style], ratio)).resolve()
                if not generated.is_file() or not generated.stat().st_size:
                    raise StudioError(f"Image generation returned no valid file for scene {scene_id}")
                from PIL import Image
                try:
                    with Image.open(generated) as check:
                        width, height = check.size
                        check.verify()
                except Exception as exc:
                    raise StudioError(f"Generated visual for scene {scene_id} is corrupt") from exc
                digest = self._hash(generated)
                expected_ratio = 9 / 16 if project["aspect_ratio"] == "9:16" else 16 / 9
                if abs((width / height) / expected_ratio - 1) > 0.03:
                    raise StudioError(f"Generated visual for scene {scene_id} does not match the approved aspect ratio")
                if any(record.get("sha256") == digest for record in records):
                    raise StudioError(f"Provider returned a duplicate image for scene {scene_id}")
                target = image_dir / (scene_id.replace("/", "_") + "_" + uuid.uuid4().hex[:10] + generated.suffix.lower())
                if generated != target:
                    shutil.copy2(generated, target)
                record = {
                    "id": target.stem, "scene_id": scene_id, "path": str(target),
                    "sha256": self._hash(target), "provenance": {
                        "provider": "Azure MAI", "model": azure.get("model", "MAI-Image-2e"),
                        "prompt": prompt, "visual_profile": project.get("visual_profile", "NewSphere Cinematic")},
                    "synthetic_media": True, "width": width, "height": height,
                    "usage": generator.last_generation_info.get("usage"),
                    "cost_usd": generator.last_generation_info.get("cost_usd"),
                    "imported_at": datetime.now(timezone.utc).isoformat(),
                }
                records.append(record)
                scene["asset_ids"] = [record["id"]]
                project["images"] = [item["path"] for scene_item in scenes for item in records
                                      if item.get("scene_id") == scene_item["id"]]
                project["video"] = ""
                self._invalidate_review(project)
                self._save(project)
                generated_count += 1
            return {"job_id": job_id, "images": project["images"], "generated": generated_count,
                    "resumed": bool(generated_count < len(scenes)), "assets": records}

    def generate_stock_images(self, job_id: str) -> dict:
        """Retrieve one licensed, scene-matched Pexels image per missing scene."""
        from io import BytesIO
        from urllib.parse import urlsplit
        import requests
        from PIL import Image

        config = self._config()
        api_key = config.get("pexels", {}).get("api_key", "")
        if not api_key:
            raise StudioError("PEXELS_API_KEY is required for automatic licensed visuals")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            brief = self._require_approved_brief(project)
            if not any("pexels" in item.casefold() or "stock" in item.casefold()
                       for item in brief.get("image_sources", [])):
                raise StudioError("Pexels is secondary; select licensed stock explicitly in the approved brief first")
            scenes = project.get("storyboard", [])
            if not scenes:
                raise StudioError("Save a scene-by-scene storyboard before requesting stock images")
            existing = {record.get("scene_id") for record in project.get("asset_records", [])}
            folder = self._dir(job_id) / "images"
            folder.mkdir(exist_ok=True)
            records = project.setdefault("asset_records", [])
            for scene in scenes:
                scene_id = scene.get("id")
                prompt = str(scene.get("visual_prompt", "")).strip()
                if scene_id in existing:
                    continue
                if not prompt:
                    raise StudioError(f"Scene {scene_id} has no visual_prompt")
                search = requests.get(
                    "https://api.pexels.com/v1/search",
                    params={"query": prompt[:500], "per_page": 1,
                            "orientation": "portrait" if project["format"] == "short" else "landscape"},
                    headers={"Authorization": api_key}, timeout=(10, 30),
                )
                search.raise_for_status()
                photos = search.json().get("photos", [])
                if not photos:
                    raise StudioError(f"Pexels returned no licensed image for scene {scene_id}")
                photo = photos[0]
                image_url = str(photo.get("src", {}).get("large2x") or photo.get("src", {}).get("large", ""))
                parsed = urlsplit(image_url)
                if parsed.scheme != "https" or parsed.hostname != "images.pexels.com":
                    raise StudioError("Pexels returned an untrusted image host")
                from scripts.url_safety import validate_public_url
                validate_public_url(image_url)
                response = requests.get(image_url, stream=True, allow_redirects=False,
                                        timeout=(10, 45))
                response.raise_for_status()
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0]
                if content_type not in ("image/jpeg", "image/png", "image/webp"):
                    raise StudioError("Pexels returned an unsupported image type")
                content = bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content) > 20 * 1024 * 1024:
                        raise StudioError("Pexels image exceeds the 20MB import limit")
                if not content:
                    raise StudioError("Pexels returned an empty image")
                try:
                    with Image.open(BytesIO(content)) as image:
                        image.verify()
                        image_format = image.format
                except Exception as exc:
                    raise StudioError("Pexels response was not a valid image") from exc
                extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}.get(image_format)
                if not extension:
                    raise StudioError("Pexels image format is not supported")
                target = folder / (uuid.uuid4().hex + extension)
                target.write_bytes(content)
                credit = {"provider": "Pexels", "license": "Pexels License",
                          "source_url": str(photo.get("url", "")),
                          "photographer": str(photo.get("photographer", "")),
                          "photographer_url": str(photo.get("photographer_url", "")),
                          "visual_prompt": prompt}
                records.append({"id": target.stem, "scene_id": scene_id, "path": str(target),
                                "sha256": self._hash(target), "mime_type": content_type,
                                "synthetic_media": False, "provenance": credit,
                                "imported_at": datetime.now(timezone.utc).isoformat()})
                existing.add(scene_id)
                scene.setdefault("asset_ids", []).append(target.stem)
                project["images"] = [item["path"] for scene_item in scenes
                                      for item in records if item.get("scene_id") == scene_item.get("id")]
                project["video"] = ""
                self._invalidate_review(project)
                self._save(project)
            return {"job_id": job_id, "assets": [r for r in records if r.get("scene_id") in existing],
                    "provider": "Pexels", "license": "Pexels License"}

    def create_thumbnail(self, job_id: str) -> dict:
        """Compose a readable 16:9 thumbnail from a project asset and ChatGPT text."""
        from PIL import Image, ImageDraw, ImageFont, ImageOps
        import textwrap

        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            self._require_approved_brief(project)
            images = project.get("images", [])
            if not images or not Path(images[0]).is_file():
                raise StudioError("Create or import at least one scene visual before the thumbnail")
            metadata = project.get("youtube_metadata", {})
            scene_id = metadata.get("thumbnail_scene_id")
            if scene_id:
                match = next((a for a in project.get("asset_records", []) if a.get("scene_id") == scene_id), None)
                if not match:
                    raise StudioError("Thumbnail scene must reference an existing project asset")
                source_path = Path(match["path"])
                if self._hash(source_path) != match.get("sha256"):
                    raise StudioError("Thumbnail source failed checksum validation")
            else:
                source_path = images[0]
            title = str(metadata.get("thumbnail_text") or metadata.get("title", project["title"]))
            text_lines = textwrap.wrap(title[:80], width=22, break_long_words=True)[:3]
            source = Image.open(source_path).convert("RGB")
            # Portrait scene art usually places people and key objects above
            # center. Favor that region when converting a Short asset to a 16:9
            # thumbnail, so the crop does not cut through faces.
            focal_point = (0.5, 0.22) if source.height > source.width else (0.5, 0.5)
            canvas = ImageOps.fit(source, (1280, 720), method=Image.Resampling.LANCZOS,
                                  centering=focal_point).convert("RGBA")
            layout = metadata.get("thumbnail_layout")
            if layout == "framed":
                # Keep the complete informative subject above the text card.
                canvas = Image.new("RGBA", (1280, 720), (5, 20, 34, 255))
                subject = ImageOps.contain(source, (1240, 480), method=Image.Resampling.LANCZOS)
                canvas.paste(subject, ((1280 - subject.width) // 2, (492 - subject.height) // 2))
            font_path = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts" / "arialbd.ttf"
            brand_font = ImageFont.truetype(str(font_path), 25) if font_path.is_file() else ImageFont.load_default()
            if layout == "rubber_hose":
                # 1930s cartoon card: cream paper, thick ink outline and a warm drop shadow.
                card = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
                card_draw = ImageDraw.Draw(card)
                text_lines = textwrap.wrap(title[:80], width=18, break_long_words=True)[:3]
                font_size = 104
                while font_size > 44:
                    font = ImageFont.truetype(str(font_path), font_size) if font_path.is_file() else ImageFont.load_default()
                    boxes = [card_draw.textbbox((0, 0), line, font=font) for line in text_lines]
                    total_height = sum(box[3] - box[1] for box in boxes) + 4 * (len(boxes) - 1)
                    if all(box[2] <= 1040 for box in boxes) and total_height <= 132:
                        break
                    font_size -= 4
                card_draw.rounded_rectangle((60, 468, 1220, 700), radius=26,
                                            fill=(246, 231, 190, 250),
                                            outline=(28, 22, 18, 255), width=10)
                card_draw.rounded_rectangle((72, 480, 1208, 688), radius=18,
                                            outline=(214, 92, 44, 255), width=3)
                brand = ImageFont.truetype(str(font_path), 30) if font_path.is_file() else ImageFont.load_default()
                card_draw.text((96, 486), "NEWSPHERE", font=brand, fill=(176, 58, 30, 255))
                text_y = 528
                for line in text_lines:
                    box = card_draw.textbbox((0, 0), line, font=font)
                    card_draw.text((100, text_y + 7), line, font=font, fill=(214, 92, 44, 255))
                    card_draw.text((96, text_y), line, font=font, fill=(26, 22, 20, 255),
                                   stroke_width=3, stroke_fill=(250, 240, 208, 255))
                    text_y += box[3] - box[1] + 4
                card = card.rotate(-2, resample=Image.Resampling.BICUBIC, center=(640, 584))
                canvas = Image.alpha_composite(canvas, card)
            else:
                overlay = Image.new("RGBA", canvas.size, (5, 20, 34, 95))
                canvas = Image.alpha_composite(canvas, overlay)
                draw = ImageDraw.Draw(canvas)
                draw.rectangle((0, 0, 18, 720), fill=(0, 190, 210, 255))
                draw.rectangle((56, 492, 1215, 704), fill=(4, 18, 31, 208))
                font_size = 72
                while font_size > 34:
                    font = ImageFont.truetype(str(font_path), font_size) if font_path.is_file() else ImageFont.load_default()
                    boxes = [draw.textbbox((0, 0), line, font=font) for line in text_lines]
                    total_height = sum(box[3] - box[1] for box in boxes) + 3 * (len(boxes) - 1)
                    if all(box[2] <= 1110 for box in boxes) and total_height <= 130:
                        break
                    font_size -= 4
                draw.text((82, 505), "NEWSPHERE", font=brand_font, fill=(0, 215, 225, 255))
                text_y = 545
                for index, line in enumerate(text_lines):
                    box = draw.textbbox((0, 0), line, font=font)
                    draw.text((82, text_y), line, font=font,
                              fill=(255, 255, 255, 255), stroke_width=1, stroke_fill=(0, 0, 0, 255))
                    text_y += box[3] - box[1] + 3
            output = self._dir(job_id) / "thumbnail.jpg"
            canvas.convert("RGB").save(output, format="JPEG", quality=90, optimize=True)
            metadata["thumbnail_path"] = str(output)
            project["youtube_metadata"] = metadata
            self._save(project)
            with Image.open(output) as check:
                if check.size != (1280, 720) or check.format != "JPEG":
                    raise StudioError("Generated thumbnail failed format validation")
            return {"job_id": job_id, "thumbnail": str(output), "width": 1280,
                    "height": 720, "bytes": output.stat().st_size, "text": title}

    def import_asset(self, job_id: str, staged_filename: str, scene_id: str,
                     provenance: dict[str, Any]) -> dict:
        """Import an image only from the explicitly staged, workspace-scoped inbox."""
        if not isinstance(staged_filename, str) or Path(staged_filename).name != staged_filename:
            raise ValueError("staged_filename must be a plain filename in the studio import inbox")
        if (not isinstance(provenance, dict) or not str(provenance.get("source", "")).strip()
                or not isinstance(provenance.get("synthetic_media"), bool)):
            raise ValueError("provenance.source and boolean provenance.synthetic_media are required")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            inbox = (self.workspace / "_imports").resolve()
            source = (inbox / staged_filename).resolve()
            if source.parent != inbox or not source.is_file() or source.stat().st_size > 40 * 1024 * 1024:
                raise StudioError("Asset must be a file <=40MB in the configured studio import inbox")
            from PIL import Image
            try:
                with Image.open(source) as image:
                    image.verify()
                    image_format = image.format
                    mime = Image.MIME.get(image_format)
                    extension = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}.get(image_format, "")
            except Exception as exc:
                raise StudioError("Imported asset is not a valid supported image") from exc
            if mime not in ("image/jpeg", "image/png", "image/webp") or not extension:
                raise StudioError("Only JPEG, PNG, and WebP assets are supported")
            target_dir = self._dir(job_id) / "images"
            target_dir.mkdir(exist_ok=True)
            target = target_dir / (uuid.uuid4().hex + extension)
            shutil.copy2(source, target)
            record = {
                "id": target.stem, "scene_id": str(scene_id)[:100], "path": str(target),
                "sha256": self._hash(target), "mime_type": mime,
                "synthetic_media": provenance["synthetic_media"],
                "provenance": {key: str(value)[:1000] for key, value in provenance.items()},
                "imported_at": datetime.now(timezone.utc).isoformat(),
            }
            scene_ids = {scene.get("id") for scene in project.get("storyboard", [])}
            if scene_ids and record["scene_id"] not in scene_ids:
                target.unlink(missing_ok=True)
                raise ValueError("scene_id must reference a scene in the saved storyboard")
            project.setdefault("asset_records", []).append(record)
            scene_order = {scene["id"]: index
                           for index, scene in enumerate(project.get("storyboard", []))}
            project["asset_records"].sort(key=lambda asset: (
                scene_order.get(asset.get("scene_id", ""), len(scene_order)),
                asset.get("imported_at", ""),
            ))
            for scene in project.get("storyboard", []):
                if scene.get("id") == record["scene_id"]:
                    scene.setdefault("asset_ids", []).append(record["id"])
            project["images"] = [item["path"] for item in project["asset_records"]]
            project["video"] = ""
            self._revision(project, "asset_import", record)
            self._invalidate_review(project)
            self._save(project)
            return {"job_id": job_id, "asset": record}

    def generate_voice(self, job_id: str, voice: str | None = None,
                       provider: str | None = None, speed: float | None = None) -> dict:
        """Synthesize narration with automatic routing or an explicit provider."""
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            brief = self._require_approved_brief(project)
            from scripts.tts_service import synthesize
            folder = self._dir(job_id)
            audio = folder / "narration.mp3"
            boundaries = folder / "word_boundaries.srt"
            report = synthesize(project["script"], folder, self._config(), provider, voice, speed)
            if report.get("provider") in ("kokoro", "voicebox"):
                audio = folder / "narration.wav"
            # Synthesis runs for minutes in an isolated process. Preserve unrelated
            # assets persisted by other worker processes while it was running.
            current = self._read(job_id)
            self._require_editable(current)
            if current.get("script") != project.get("script"):
                raise StudioError("Script changed during synthesis; rerun voice for the active revision")
            project = current
            brief = self._require_approved_brief(project)
            if (not audio.is_file() or audio.stat().st_size == 0
                    or not boundaries.is_file() or not boundaries.stat().st_size):
                raise StudioError("TTS did not produce audio with word-boundary subtitles")
            actual_duration = self._probe_duration(audio)
            tolerance = max(brief["duration_tolerance_seconds"],
                            round(brief["target_duration_seconds"] * 0.10))
            if abs(actual_duration - brief["target_duration_seconds"]) > tolerance:
                raise StudioError(
                    f"Narration duration {actual_duration:.1f}s is outside the approved "
                    f"target {brief['target_duration_seconds']}s ± {tolerance}s; revise the script"
                )
            project["voice"] = str(audio)
            project["voice_metadata"] = report
            project["actual_narration_duration_seconds"] = actual_duration
            project["word_boundaries"] = str(boundaries)
            project["subtitles"] = ""
            project["video"] = ""
            self._invalidate_review(project)
            self._save(project)
            return {"job_id": job_id, "voice": str(audio), "word_boundaries": str(boundaries),
                    "provider": report.get("provider"), "voice_name": report.get("voice"),
                    "voice_location": report.get("location")}

    def generate_subtitles(self, job_id: str, max_words: int = 5) -> dict:
        if not 1 <= max_words <= 12:
            raise ValueError("max_words must be 1-12")
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            self._require_approved_brief(project)
            boundary_path = Path(project["word_boundaries"]) if project.get("word_boundaries") else None
            if (not boundary_path or not boundary_path.is_file()
                    or not boundary_path.read_text(encoding="utf-8").strip()):
                raise StudioError("Generate narration with verified word boundaries first")
            from scripts.MediaManagers.SRT_Processor import SRTProcessor
            path = self._dir(job_id) / "subtitles.srt"
            shutil.copy2(boundary_path, path)
            processor = SRTProcessor(str(path), max_words=max_words,
                                     max_duration=2.0 if project["format"] == "short" else 4.0)
            processor.process()
            if not path.stat().st_size:
                raise StudioError("Subtitle processing produced an empty SRT")
            project["subtitles"] = str(path)
            project["video"] = ""
            self._invalidate_review(project)
            self._save(project)
            return {"job_id": job_id, "subtitles": str(path), "bytes": path.stat().st_size}

    @staticmethod
    def _probe_duration(path: Path) -> float:
        result = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
                                capture_output=True, text=True, timeout=20)
        if result.returncode != 0:
            raise StudioError("ffprobe could not read the narration duration")
        try:
            duration = float(result.stdout.strip())
        except ValueError as exc:
            raise StudioError("ffprobe returned an invalid narration duration") from exc
        if duration <= 0:
            raise StudioError("Narration duration must be positive")
        return duration

    @staticmethod
    def _probe_media(path: Path) -> dict[str, Any]:
        result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                 "-of", "json", str(path)], capture_output=True, text=True,
                                timeout=30)
        if result.returncode != 0:
            raise StudioError("ffprobe could not inspect the rendered video")
        try:
            data = json.loads(result.stdout)
            streams = data.get("streams", [])
            video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
            audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
            duration = float(data.get("format", {}).get("duration", 0))
            if not video or not audio or duration <= 0:
                raise ValueError("required streams missing")
            return {"duration_seconds": duration, "width": int(video.get("width", 0)),
                    "height": int(video.get("height", 0)), "video_codec": video.get("codec_name", ""),
                    "audio_codec": audio.get("codec_name", ""), "has_video": True,
                    "has_audio": True}
        except (ValueError, TypeError, StopIteration, json.JSONDecodeError) as exc:
            raise StudioError("ffprobe returned incomplete or invalid media metadata") from exc

    @staticmethod
    def _scene_image_durations(project: dict, audio_duration: float) -> list[float] | None:
        """Match storyboard narration segments to actual TTS word boundaries."""
        scenes = project.get("storyboard", [])
        records = project.get("asset_records", [])
        raw_path = Path(project.get("word_boundaries", "")) if project.get("word_boundaries") else None
        if not scenes or not records or not raw_path or not raw_path.is_file():
            return None
        segment_text = {item.get("scene_id"): item.get("text", "")
                        for item in project.get("narration", [])}
        scene_texts = [scene.get("narration") or segment_text.get(scene.get("id"), "")
                       for scene in scenes]
        if not any(scene_texts):
            return None

        from scripts.MediaManagers.SRT_Processor import SRTProcessor
        entries = SRTProcessor(str(raw_path)).parse_srt()
        token_events = [(word, entry["start"])
                        for entry in entries
                        for word in re.findall(r"[^\W_]+", entry["text"].casefold(), flags=re.UNICODE)]
        tokens = [word for word, _start in token_events]
        starts = []
        cursor = 0
        for scene_text in scene_texts:
            expected = re.findall(r"[^\W_]+", scene_text.casefold(), flags=re.UNICODE)
            if not expected:
                raise StudioError("Every storyboard scene needs narration matching the saved script")
            found = next((index for index in range(cursor, len(tokens) - len(expected) + 1)
                          if tokens[index:index + len(expected)] == expected), None)
            if found is None:
                raise StudioError("Storyboard narration does not match TTS word boundaries; align it to the saved script")
            starts.append(token_events[found][1])
            cursor = found + len(expected)

        boundaries = []
        for index, start in enumerate(starts):
            next_start = starts[index + 1] if index + 1 < len(starts) else audio_duration
            boundaries.append(max(0.05, next_start - (0.0 if index == 0 else start)))

        records_by_scene: dict[str, list[dict]] = {}
        for record in records:
            records_by_scene.setdefault(record.get("scene_id", ""), []).append(record)
        duration_by_path = {}
        for scene, duration in zip(scenes, boundaries):
            scene_records = records_by_scene.get(scene.get("id"), [])
            if not scene_records:
                raise StudioError(f"Storyboard scene {scene.get('id')} has no imported image asset")
            for record in scene_records:
                duration_by_path[record["path"]] = duration / len(scene_records)
        image_paths = project.get("images", [])
        if (len(duration_by_path) != len(image_paths)
                or any(path not in duration_by_path for path in image_paths)):
            raise StudioError("Scene assets and project image order do not match")
        return [duration_by_path[path] for path in image_paths]

    @staticmethod
    def _ordered_scene_assets(project: dict) -> list[Path]:
        """Return one integrity-checked visual per storyboard scene in stable order."""
        scenes = project.get("storyboard", [])
        records = project.get("asset_records", [])
        if not scenes:
            raise StudioError("Generate images only after saving the required scene storyboard")
        ordered = []
        seen_hashes = set()
        for scene in scenes:
            scene_id = scene.get("id")
            matches = [record for record in records if record.get("scene_id") == scene_id]
            if len(matches) != 1:
                raise StudioError(f"Scene {scene_id} must have exactly one associated visual asset")
            record = matches[0]
            path = Path(record.get("path", ""))
            if not path.is_file() or not path.stat().st_size:
                raise StudioError(f"Visual asset for scene {scene_id} is missing")
            digest = VideoNewsStudio._hash(path)
            # Entrance motion is untimed by narration, so only voice-bound animations need it.
            if (record.get('animation') and record.get('animation_kind') != 'entrance'
                    and record.get('animation_timing_sha256') != VideoNewsStudio._hash(Path(project['word_boundaries']))):
                raise StudioError('Animation narration timing changed; regenerate only the affected graphic')
            if record.get('animation') and (not Path(record['animation']).is_file() or VideoNewsStudio._hash(Path(record['animation'])) != record.get('animation_sha256')):
                raise StudioError('Animated scene failed checksum validation')
            if digest != record.get("sha256") or digest in seen_hashes:
                raise StudioError(f"Visual asset for scene {scene_id} failed checksum or duplicate validation")
            seen_hashes.add(digest)
            try:
                from PIL import Image
                with Image.open(path) as image:
                    image.verify()
                with Image.open(path) as image:
                    portrait = image.height > image.width
                    if portrait != (project.get("aspect_ratio") == "9:16"):
                        raise StudioError(
                            f"Scene {scene_id} visual orientation conflicts with the approved video format; "
                            "supply a matching visual before rendering")
            except StudioError:
                raise
            except Exception as exc:
                raise StudioError(f"Visual asset for scene {scene_id} is corrupt") from exc
            ordered.append(path)
        if [str(path) for path in ordered] != project.get("images", []):
            raise StudioError("Project image order does not match storyboard scene order")
        return ordered

    @staticmethod
    def _ordered_asset_records(project: dict) -> list[dict]:
        """Keep per-scene renderer metadata aligned with storyboard image order."""
        records_by_scene = {record.get("scene_id"): record
                            for record in project.get("asset_records", [])}
        ordered = []
        for scene in project.get("storyboard", []):
            record = records_by_scene.get(scene.get("id"))
            if record is None:
                raise StudioError(f"Scene {scene.get('id')} has no asset record")
            ordered.append(record)
        if len(ordered) != len(project.get("asset_records", [])):
            raise StudioError("Asset records do not map one-to-one to storyboard scenes")
        return ordered

    def render_video(self, job_id: str) -> dict:
        """Call existing FFmpeg VideoAssembler; no publishing side effects."""
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            brief = self._require_approved_brief(project)
            images = self._ordered_scene_assets(project)
            ordered_records = self._ordered_asset_records(project)
            if not images or not all(p.is_file() and p.stat().st_size for p in images):
                raise StudioError("Generate images first")
            audio, music, mastered, bitrate = self._production_audio(project) if project.get("voice") else (None,None,False,None)
            srt = Path(project["subtitles"]) if project["subtitles"] else None
            if not audio or not audio.is_file() or not srt or not srt.is_file() or not srt.stat().st_size:
                raise StudioError("Generate narration and subtitles first")
            from scripts.video_assembler import VideoAssembler
            from scripts.helpers.media_helper import Position
            output = self._dir(job_id) / "video.mp4"
            duration = self._probe_duration(audio)
            image_durations = self._scene_image_durations(project, duration)
            from scripts.editorial_overlays import resolve_callouts, opening_headline
            callouts = resolve_callouts(project, duration)
            # The title is read aloud and shown as the opening headline (titular).
            headline = opening_headline(project, duration, callouts)
            assembler = VideoAssembler(subtitle_file=str(srt), voiceover_file=str(audio),
                                       output_file=str(output), media_images=[str(p) for p in images],
                                       aspect_ratio=_SUPPORTED[project["format"]],
                                       image_durations=image_durations,
                                       scene_motions=[scene["camera_movement"] for scene in project["storyboard"]],
                                       scene_transitions=[scene["transition"] for scene in project["storyboard"]],
                                       scene_video_files=[a.get("animation", "") for a in ordered_records],
                                       background_music=music, audio_mastered=mastered, audio_bitrate=bitrate,
                                       editorial_callouts=([headline] if headline else []) + callouts)
            assembler.assemble_video(position=Position.BOTTOM_CENTER)
            if not output.is_file() or not output.stat().st_size:
                raise StudioError("FFmpeg returned no playable video")
            media = self._probe_media(output)
            tolerance = max(brief["duration_tolerance_seconds"],
                            round(brief["target_duration_seconds"] * 0.10))
            if abs(media["duration_seconds"] - brief["target_duration_seconds"]) > tolerance:
                raise StudioError(
                    f"Rendered duration {media['duration_seconds']:.1f}s is outside the approved "
                    f"target {brief['target_duration_seconds']}s ± {tolerance}s"
                )
            expected = (1080, 1920) if brief["aspect_ratio"] == "9:16" else (1920, 1080)
            if (media["width"], media["height"]) != expected:
                raise StudioError(f"Rendered resolution {media['width']}x{media['height']} does not "
                                  f"match approved {expected[0]}x{expected[1]} format")
            project["video"] = str(output)
            project["actual_video_qa"] = media
            project["rendered_callouts"] = callouts
            project["rendered_headline"] = (headline["text"] if headline else
                                            "" if project.get("aspect_ratio") == "16:9" else None)
            from scripts.visual_timeline import visual_timeline
            project["visual_timeline"] = visual_timeline(
                project, image_durations, ordered_records, callouts, duration)
            self._invalidate_review(project)
            self._save(project)
            return {"job_id": job_id, "video": str(output), "bytes": output.stat().st_size}

    def rebuild_visual_timeline(self, job_id: str) -> list:
        """Recover the visual manifest of an existing local draft render."""
        from scripts.visual_timeline import visual_timeline

        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            video = Path(project.get('video', ''))
            if not video.is_file():
                raise StudioError('Render the current draft before rebuilding its visual manifest')
            duration = self._probe_duration(Path(project['voice']))
            timeline = visual_timeline(
                project, self._scene_image_durations(project, duration),
                self._ordered_asset_records(project), project.get('rendered_callouts', []), duration)
            project['visual_timeline'] = timeline
            self._save(project)
            return timeline

    def render_preview(self, job_id: str) -> dict:
        """Produce a low-resolution review render without approving publication."""
        with _LOCK:
            old_resolution = os.getenv("VIDEO_RENDER_RESOLUTION")
            os.environ["VIDEO_RENDER_RESOLUTION"] = "360p"
            try:
                project = self._read(job_id)
                self._require_editable(project)
                self._require_approved_brief(project)
                images = self._ordered_scene_assets(project)
                ordered_records = self._ordered_asset_records(project)
                audio, music, mastered, bitrate = self._production_audio(project) if project.get("voice") else (None,None,False,None)
                srt = Path(project["subtitles"]) if project["subtitles"] else None
                if not images or not all(p.is_file() and p.stat().st_size for p in images):
                    raise StudioError("Import reviewed images first")
                if not audio or not audio.is_file() or not srt or not srt.is_file() or not srt.stat().st_size:
                    raise StudioError("Generate narration and subtitles first")
                from scripts.video_assembler import VideoAssembler
                from scripts.helpers.media_helper import Position
                output = self._dir(job_id) / "preview.mp4"
                duration = self._probe_duration(audio)
                image_durations = self._scene_image_durations(project, duration)
                from scripts.editorial_overlays import resolve_callouts, opening_headline
                callouts = resolve_callouts(project, duration)
                headline = opening_headline(project, duration, callouts)
                VideoAssembler(subtitle_file=str(srt), voiceover_file=str(audio),
                               output_file=str(output), media_images=[str(p) for p in images],
                               aspect_ratio=_SUPPORTED[project["format"]],
                               image_durations=image_durations,
                               scene_motions=[scene["camera_movement"] for scene in project["storyboard"]],
                               scene_transitions=[scene["transition"] for scene in project["storyboard"]],
                               scene_video_files=[a.get("animation", "") for a in ordered_records],
                               background_music=music, audio_mastered=mastered, audio_bitrate=bitrate,
                               editorial_callouts=([headline] if headline else []) + callouts).assemble_video(
                                   position=Position.BOTTOM_CENTER)
                if not output.is_file() or not output.stat().st_size:
                    raise StudioError("Preview render produced no playable video")
                project["preview"] = str(output)
                self._save(project)
                return {"job_id": job_id, "preview": str(output), "bytes": output.stat().st_size}
            finally:
                if old_resolution is None:
                    os.environ.pop("VIDEO_RENDER_RESOLUTION", None)
                else:
                    os.environ["VIDEO_RENDER_RESOLUTION"] = old_resolution

    def review_video(self, job_id: str) -> dict:
        """Read-only quality inspection. Owner approval is issued by the local console."""
        with _LOCK:
            project = self._read(job_id)
            problems = []
            if any(a.get('animation') for a in project.get('asset_records',[])):
                try:
                    self._ordered_scene_assets(project)
                except (StudioError,OSError,KeyError) as exc:
                    problems.append(f'Animated scene integrity: {exc}')
            if project.get('music_selection',{}).get('track'):
                from scripts.music_library import MusicLibrary
                try:
                    MusicLibrary(os.getenv('VIDEO_MUSIC_LIBRARY','assets/music')).verify_selection(project['music_selection'])
                    credit=project['music_selection']['track'].get('attribution','')
                    if credit and credit not in project.get('youtube_metadata',{}).get('description',''):
                        problems.append('Required music attribution is missing from the description')
                except (ValueError,OSError,KeyError) as exc:
                    problems.append(f'Music authorization: {exc}')
            full_stream_quality = None
            brief = None
            try:
                brief = self._require_approved_brief(project)
            except (StudioError, ValueError) as exc:
                problems.append(str(exc))
            video = Path(project["video"]) if project["video"] else None
            if not video or not video.is_file() or not video.stat().st_size:
                problems.append("Missing rendered video")
            if not project["source_url"]:
                problems.append("No source URL: verify traceable primary sources")
            if not project["script"].strip():
                problems.append("Missing narration script")
            if not project["images"]:
                problems.append("Missing illustrations")
            if not project.get("storyboard"):
                problems.append("Missing scene storyboard")
            if not project["subtitles"] or not Path(project["subtitles"]).is_file():
                problems.append("Missing subtitles")
            if not project.get("youtube_metadata", {}).get("title"):
                problems.append("Missing complete YouTube metadata")
            if brief and project.get("sources"):
                source_urls = {source.get("url") for source in project["sources"]}
                if brief["selected_story"]["primary_url"] not in source_urls:
                    problems.append("Approved story does not match saved source references")
                description = str(project.get("youtube_metadata", {}).get("description", "")).casefold()
                missing_credits = [source.get("publisher", "") for source in project["sources"]
                                   if source.get("publisher") and source["publisher"].casefold() not in description]
                if missing_credits:
                    problems.append("YouTube description must credit source publishers: " +
                                    ", ".join(dict.fromkeys(missing_credits)))
            metadata_text = json.dumps(project.get("youtube_metadata", {}), ensure_ascii=False)
            if project.get("format") == "long" and project.get("production_preferences", {}).get("minimum_duration_seconds", 0) >= 180:
                metadata = project.get("youtube_metadata", {})
                if len(metadata.get("title_candidates", [])) != 3 or len(metadata.get("thumbnail_concepts", [])) != 2:
                    problems.append("Long-form packaging requires three title candidates and two thumbnail concepts")
                from scripts.packaging_quality import blocking_packaging_problems
                problems.extend(blocking_packaging_problems(project))
            elif project.get("format") == "short":
                from scripts.packaging_quality import blocking_short_problems
                problems.extend(blocking_short_problems(project))
            if "\ufffd" in metadata_text or any(ord(character) < 32 and character not in "\n\r\t"
                                                    for character in metadata_text):
                problems.append("YouTube metadata contains invalid Unicode or control characters")
            duration = None
            if video and video.is_file() and video.stat().st_size and project.get("storyboard"):
                probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                                        "format=duration", "-of", "default=noprint_wrappers=1:nokey=1",
                                        str(video)], capture_output=True, text=True, timeout=20)
                try:
                    duration = float(probe.stdout.strip()) if probe.returncode == 0 else 0
                except ValueError:
                    duration = 0
                if duration <= 0:
                    problems.append("Invalid video duration")
                else:
                    from scripts.editorial_quality import minimum_duration_seconds
                    minimum = minimum_duration_seconds(project)
                    if project.get("format") == "long" and duration < minimum:
                        problems.append(f"Long-form video is below the required minimum of {minimum} seconds")
                    try:
                        media = self._probe_media(video)
                        expected = (1080, 1920) if project.get("aspect_ratio") == "9:16" else (1920, 1080)
                        if (media["width"], media["height"]) != expected:
                            problems.append(f"Video resolution {media['width']}x{media['height']} does not "
                                            f"match {expected[0]}x{expected[1]}")
                        if media["video_codec"] != "h264":
                            problems.append("Video codec must be H.264")
                        if media["audio_codec"] not in ("aac", "mp3"):
                            problems.append("Audio codec must be AAC or MP3")
                        if brief:
                            tolerance = max(brief["duration_tolerance_seconds"],
                                            round(brief["target_duration_seconds"] * 0.10))
                            if abs(duration - brief["target_duration_seconds"]) > tolerance:
                                problems.append(
                                    f"Video duration {duration:.1f}s does not match the approved "
                                    f"target {brief['target_duration_seconds']}s ± {tolerance}s"
                                )
                    except StudioError as exc:
                        problems.append(str(exc))
            if project.get("subtitles") and Path(project["subtitles"]).is_file() and duration:
                try:
                    from scripts.MediaManagers.SRT_Processor import SRTProcessor
                    captions = SRTProcessor(project["subtitles"]).parse_srt()
                    if not captions:
                        problems.append("Subtitle file contains no caption entries")
                    elif captions[0]["start"] < 0 or captions[-1]["end"] > duration + 0.5:
                        problems.append("Subtitle timing falls outside the video duration")
                    if any(len(re.findall(r"\S+", caption["text"])) > 12 for caption in captions):
                        problems.append("Subtitle caption exceeds the 12-word readability limit")
                    if any(current["start"] < previous["end"] - 0.05
                           for previous, current in zip(captions, captions[1:])):
                        problems.append("Subtitle cues overlap or are out of order")
                except Exception:
                    problems.append("Subtitle file could not be parsed")
            if project.get("storyboard"):
                scene_ids = {scene.get("id") for scene in project["storyboard"]}
                asset_records = project.get("asset_records", [])
                asset_scene_ids = [asset.get("scene_id") for asset in asset_records]
                if set(asset_scene_ids) != scene_ids or len(asset_scene_ids) != len(scene_ids):
                    problems.append("Every storyboard scene must have exactly one associated visual asset")
                hashes = set()
                from PIL import Image, ImageStat
                for scene in project["storyboard"]:
                    record = next((asset for asset in asset_records if asset.get("scene_id") == scene.get("id")), None)
                    if not record:
                        continue
                    asset_path = Path(record.get("path", ""))
                    if (not asset_path.is_file() or not asset_path.stat().st_size
                            or record.get("sha256") != self._hash(asset_path)):
                        problems.append(f"Scene {scene['id']} image is missing or failed checksum validation")
                        continue
                    if record.get("sha256") in hashes:
                        problems.append(f"Duplicate image assigned to scene {scene['id']}")
                    hashes.add(record.get("sha256"))
                    provenance = record.get("provenance")
                    # Owner-staged original graphics use the public import contract
                    # (source + synthetic_media), not a remote provider name.
                    provider = (provenance.get("provider") or provenance.get("source", "")) if isinstance(provenance, dict) else str(provenance or "")
                    if not provider or provider.casefold() == "placeholder" or "placeholder" in asset_path.name.casefold():
                        problems.append(f"Scene {scene['id']} contains an unverified or placeholder visual")
                    try:
                        with Image.open(asset_path) as asset_image:
                            asset_image.verify()
                        with Image.open(asset_path) as asset_image:
                            portrait = asset_image.height > asset_image.width
                            expected_portrait = project.get("aspect_ratio") == "9:16"
                            if portrait != expected_portrait:
                                problems.append(f"Scene {scene['id']} visual orientation does not match project format")
                            if ImageStat.Stat(asset_image.convert("RGB")).stddev == [0.0, 0.0, 0.0]:
                                problems.append(f"Scene {scene['id']} visual is a flat-color placeholder")
                    except Exception:
                        problems.append(f"Scene {scene['id']} image is corrupt or unreadable")
            visual_contact_sheet = None
            if video and video.is_file() and video.stat().st_size:
                try:
                    contact_path = self._dir(job_id) / "qa_contact_sheet.jpg"
                    from PIL import Image, ImageOps, ImageDraw
                    sample_count = min(12, max(1, len(project.get("storyboard", []))))
                    duration_for_samples = duration or 0
                    tiles = []
                    sample_points = []
                    try:
                        scene_durations = self._scene_image_durations(project, duration_for_samples)
                    except (StudioError, ValueError):
                        scene_durations = None
                    if scene_durations and len(scene_durations) == len(project.get("storyboard", [])):
                        cursor = 0.0
                        for index, scene in enumerate(project["storyboard"]):
                            sample_points.append((scene["id"], cursor + scene_durations[index] / 2))
                            if index < len(scene_durations) - 1:
                                cursor += scene_durations[index]
                    else:
                        sample_points = [
                            (f"Frame {index + 1}",
                             min(max(0, duration_for_samples - 0.1),
                                 duration_for_samples * (index + 0.5) / sample_count))
                            for index in range(sample_count)
                        ]
                    sampled_black_frames = []
                    for index, (_scene_id, at) in enumerate(sample_points):
                        frame = contact_path.with_name(f"_qa_frame_{index}.jpg")
                        capture = subprocess.run(["ffmpeg", "-y", "-ss", f"{at:.3f}", "-i", str(video),
                                                  "-frames:v", "1", "-vf", "scale=320:-1", "-nostdin", str(frame)],
                                                 capture_output=True, text=True, timeout=30)
                        if capture.returncode or not frame.is_file():
                            problems.append("Could not extract representative frames for visual QA")
                            break
                        sampled = Image.open(frame).convert("RGB")
                        histogram = sampled.convert("L").histogram()
                        dark_fraction = sum(histogram[:8]) / max(1, sampled.width * sampled.height)
                        if dark_fraction >= 0.995:
                            sampled_black_frames.append(sample_points[index][0])
                        tiles.append(sampled)
                        frame.unlink(missing_ok=True)
                    if tiles:
                        columns = 3
                        rows = (len(tiles) + columns - 1) // columns
                        tile_w, tile_h = 320, max(image.height for image in tiles)
                        sheet = Image.new("RGB", (columns * tile_w, rows * (tile_h + 28)), (8, 18, 29))
                        draw = ImageDraw.Draw(sheet)
                        for index, tile in enumerate(tiles):
                            x, y = (index % columns) * tile_w, (index // columns) * (tile_h + 28)
                            sheet.paste(ImageOps.contain(tile, (tile_w, tile_h)), (x, y))
                            draw.text((x + 8, y + tile_h + 5),
                                      f"{sample_points[index][0]} @ {sample_points[index][1]:.1f}s",
                                      fill=(220, 245, 250))
                            tile.close()
                        sheet.save(contact_path, quality=88)
                        visual_contact_sheet = str(contact_path)
                    if sampled_black_frames:
                        problems.append("Representative scene frames are almost entirely black: " +
                                        ", ".join(sampled_black_frames))
                    from scripts.media_quality import inspect_streams
                    full_stream_quality = inspect_streams(video, duration or 0)
                    problems.extend(full_stream_quality["issues"])
                    if os.getenv("VIDEO_BACKGROUND_MUSIC_REQUIRED", "false").lower() in ("1", "true", "yes"):
                        music_path = self._config().get("video_result", {}).get("background_music", "")
                        if not music_path or not Path(music_path).is_file():
                            problems.append("Background music is required but no configured licensed file is available")
                except Exception as exc:
                    problems.append(f"Audiovisual QA could not complete: {type(exc).__name__}")
            result = {"job_id": job_id, "duration_seconds": duration, "issues": problems,
                      "full_stream_quality": full_stream_quality,
                      "target_duration_seconds": brief["target_duration_seconds"] if brief else None,
                      "aspect_ratio": brief["aspect_ratio"] if brief else None,
                      "requires_human_fact_check": True,
                      "requires_human_visual_review": bool(project.get("storyboard")),
                      "visual_semantics_verified": False,
                      "contact_sheet": visual_contact_sheet,
                      "sampled_frame_black_check": {
                          "method": "representative frame at each scene midpoint; not a full-frame decode",
                          "sample_count": len(sample_points) if video and video.is_file() else 0,
                          "almost_black_scenes": sampled_black_frames if video and video.is_file() else [],
                      },
                      "privacy": brief["privacy_status"] if brief else None,
                      "ready_for_editorial_review": not problems}
            from scripts.editorial_quality import script_diagnostics
            result["script_diagnostics"] = script_diagnostics(project, duration)
            if project.get("youtube_metadata", {}).get("title"):
                from scripts.packaging_quality import packaging_diagnostics
                result["packaging_diagnostics"] = packaging_diagnostics(project)
            from scripts.editorial_review import script_hash
            evidence = project.get('editorial_review', {})
            result['editorial_evidence_current'] = (
                evidence.get('script_sha256') == script_hash(project)
                and all(beat['source_url'] in {source['url'] for source in project['sources']}
                        for beat in evidence.get('beats', [])))
            return result

    def issue_owner_authorization(self, job_id: str, *, owner_confirmed: bool,
                                  target_account_id: str, privacy_status: str = "private",
                                  ttl_seconds: int = 600) -> dict:
        """Mint a one-use exact-video grant after explicit owner confirmation."""
        if not owner_confirmed:
            raise StudioError("Explicit owner confirmation is required")
        if not re.fullmatch(r"[A-Za-z0-9_-]{5,100}", target_account_id):
            raise ValueError("A YouTube channel ID is required")
        from scripts.publishing_policy import PRIVACY_STATUSES
        if privacy_status not in PRIVACY_STATUSES:
            raise ValueError("privacy_status must be public, private, or unlisted")
        if not 60 <= ttl_seconds <= 900:
            raise ValueError("Authorization lifetime must be 60-900 seconds")
        with _LOCK:
            project = self._read(job_id)
            report = self.review_video(job_id)
            if not report["ready_for_editorial_review"]:
                raise StudioError("Resolve review issues before owner authorization")
            video = Path(project["video"]).resolve()
            metadata = project.get("youtube_metadata", {})
            if not metadata.get("title"):
                raise StudioError("Save complete YouTube metadata before approval")
            authorization = {
                "token": uuid.uuid4().hex,
                "project_id": job_id,
                "video_sha256": self._hash(video),
                "target_account_id": target_account_id,
                "privacy": privacy_status, "operation": "youtube_upload",
                "expires_at": datetime.now(timezone.utc).timestamp() + ttl_seconds,
            }
            (self._dir(job_id) / "owner-authorization.json").write_text(
                json.dumps(authorization), encoding="utf-8")
            project["status"] = "owner_approved"
            self._save(project)
            return {"project_id": job_id, "target_account_id": target_account_id,
                    "privacy": privacy_status, "expires_in_seconds": ttl_seconds,
                    "video_sha256": authorization["video_sha256"]}

    def publish_youtube(self, job_id: str,
                        privacy_status: str | None = None) -> dict:
        """Publish at the owner-enrolled status (PRIVATE by default) after verification."""
        with _LOCK:
            project = self._read(job_id)
            if not (self._dir(job_id) / "owner-authorization.json").is_file():
                from scripts import publishing_policy
                enrolled = publishing_policy.load()
                if enrolled and privacy_status is not None and privacy_status not in enrolled["allowed_privacy_statuses"]:
                    raise StudioError("Requested privacy status is not allowed by the owner-enrolled policy")
            brief = self._require_approved_brief(project)
            if privacy_status is not None and privacy_status != brief["privacy_status"]:
                raise StudioError("Requested YouTube privacy differs from the approved editorial brief")
            if project["status"] == "published":
                return {"job_id": job_id, "video_id": project["video_id"],
                        "url": "https://www.youtube.com/watch?v=" + project["video_id"],
                        "privacy": project.get("privacy_status", "unknown"),
                        "already_published": True}
            if project["status"] in ("uploading", "upload_unknown",
                                      "upload_verification_failed"):
                raise StudioError("Upload outcome is uncertain; reconcile it before any retry")
            authorization_path = self._dir(job_id) / "owner-authorization.json"
            video = Path(project["video"]).resolve()
            if not video.is_file():
                raise StudioError("Rendered video is missing")
            video_hash = self._hash(video)
            from scripts import publishing_policy
            history = publishing_policy.records()
            automatic_policy = None
            if authorization_path.is_file():
                try:
                    authorization = json.loads(authorization_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    raise StudioError("Local owner authorization is missing or invalid") from exc
                if (project["status"] != "owner_approved"
                        or authorization.get("project_id") != job_id
                        or authorization.get("privacy") not in publishing_policy.PRIVACY_STATUSES
                        or privacy_status not in (None, authorization.get("privacy"))
                        or authorization.get("operation") != "youtube_upload"
                        or authorization.get("expires_at", 0) < datetime.now(timezone.utc).timestamp()
                        or not video.is_file()
                        or self._hash(video) != authorization.get("video_sha256")):
                    raise StudioError("Owner authorization expired or no longer matches this upload")
                requested_privacy = authorization["privacy"]
            else:
                automatic_policy = publishing_policy.load()
                if not automatic_policy:
                    raise StudioError("Owner must enroll once in automatic YouTube publishing from the local console")
                requested_privacy = privacy_status or automatic_policy["privacy_status"]
                if requested_privacy not in automatic_policy["allowed_privacy_statuses"]:
                    raise StudioError("Requested privacy status is not allowed by the owner-enrolled policy")
                report = self.review_video(job_id)
                if not report["ready_for_editorial_review"]:
                    raise StudioError("Resolve Studio quality issues before publishing")
                today = datetime.now(timezone.utc).date().isoformat()
                daily_projects = {
                    r.get("project_id") for r in history
                    if r.get("channel_id") == automatic_policy["channel_id"]
                    and r.get("outcome") == "upload_started"
                    and str(r.get("at", "")).startswith(today)
                }
                daily_count = len(daily_projects)
                upload_limit = automatic_policy["max_uploads_per_day"]
                if upload_limit is not None and daily_count >= upload_limit:
                    raise StudioError("Owner-configured daily YouTube upload limit reached")
                metadata = project.get("youtube_metadata", {})
                if not metadata.get("title"):
                    raise StudioError("Save complete YouTube metadata before publishing")
            config = self._config()
            secret_file = Path(config["youtube"]["credentials_file"]).resolve()
            token_file = Path(config["youtube"].get("token_file", ".secrets/token.json")).resolve()
            if not secret_file.is_file():
                raise StudioError("YouTube OAuth client secrets not configured")
            from scripts.Uploaders.youtube_uploader import YoutubeMediaUploader
            uploader = YoutubeMediaUploader(client_secrets_file=str(secret_file),
                                            token_file=str(token_file))
            channel = uploader.get_channel_info()
            account_id = channel["id"]
            if automatic_policy:
                if account_id != automatic_policy["channel_id"]:
                    raise StudioError("Authenticated YouTube channel does not match the owner-enrolled channel")
                if channel["title"].strip().casefold() != "newsphere":
                    raise StudioError("Authenticated YouTube channel is not NewSphere")
                if publishing_policy.load() != automatic_policy:
                    raise StudioError("Owner revoked or changed automatic publishing before upload")
            elif account_id != authorization["target_account_id"]:
                raise StudioError("Authorized YouTube account changed; create a new local approval")

            # Run all deterministic local checks before recording a non-idempotent
            # upload attempt. This prevents a bad path, metadata value or thumbnail
            # from being mislabeled as an uncertain YouTube insert.
            metadata = project.get("youtube_metadata", {})
            upload_title = metadata.get("title", project["title"])[:90]
            upload_description = metadata.get("description", project["summary"])
            upload_tags = metadata.get("tags", [])
            upload_language = metadata.get("language", "es")
            thumbnail_path = metadata.get("thumbnail_path") or None
            uploader.validate_short_parameters(
                str(video), upload_title, upload_description, upload_tags,
                upload_language, requested_privacy)
            if thumbnail_path:
                uploader.validate_thumbnail(
                    thumbnail_path, expected_aspect="16:9")

            history = publishing_policy.records()
            project_history = [r for r in history if r.get("project_id") == job_id]
            if project_history:
                latest = project_history[-1]
                details = latest.get("details", {})
                safe_preflight_recovery = (
                    latest.get("outcome") in ("preflight_failed", "preflight_failure_recovered")
                    and details.get("stage") in ("metadata_preflight", "thumbnail_preflight")
                    and not latest.get("video_id")
                    and latest.get("video_sha256") == video_hash
                    and all(r.get("outcome") in {
                                "upload_started", "upload_unknown",
                                "preflight_failed", "preflight_failure_recovered"}
                            and not r.get("video_id")
                            and r.get("video_sha256") == video_hash
                            for r in project_history)
                )
                if not safe_preflight_recovery:
                    raise StudioError("This project already has a publishing attempt; reconcile before retry")

            project["status"] = "uploading"
            project["privacy_status"] = requested_privacy
            if authorization_path.is_file():
                authorization_path.unlink(missing_ok=True)
            self._save(project)
            publishing_policy.audit(job_id, video_hash, account_id,
                                    "upload_started", privacy_status=requested_privacy)
            video_id = None
            try:
                response = uploader.upload(
                    str(video), title=upload_title,
                    description=upload_description,
                    tags=upload_tags, privacy_status=requested_privacy,
                    hashtags=metadata.get("hashtags", []),
                    contains_synthetic_media=metadata.get("contains_synthetic_media", False),
                    default_language=upload_language,
                    thumbnail_path=thumbnail_path,
                )
                video_id = response.get("id")
                if not video_id:
                    raise StudioError("YouTube response lacked a video ID")
                verification = uploader.verify_video(
                    str(video_id), account_id, requested_privacy)
            except BaseException as exc:
                known_id = video_id or getattr(exc, "video_id", None)
                stage = getattr(exc, "upload_stage", "")
                confirmed_preflight = (
                    not known_id
                    and getattr(exc, "video_insert_started", True) is False
                    and stage in ("metadata_preflight", "thumbnail_preflight")
                )
                project["status"] = (
                    "upload_verification_failed" if known_id
                    else "draft" if confirmed_preflight
                    else "upload_unknown"
                )
                if known_id:
                    project["video_id"] = str(known_id)
                self._save(project)
                publishing_policy.audit(
                    job_id, video_hash, account_id,
                    "verification_failed" if known_id else
                    "preflight_failed" if confirmed_preflight else "upload_unknown",
                    str(known_id or ""), requested_privacy,
                    details={"stage": stage, "error_type": type(exc).__name__}
                    if confirmed_preflight else None)
                raise
            project["video_id"] = str(video_id)
            project["privacy_status"] = verification["privacy_status"]
            project["youtube_verified_channel_id"] = verification["channel_id"]
            project["published_at"] = datetime.now(timezone.utc).isoformat()
            project["status"] = "published"
            thumbnail_status = ("not_requested" if not thumbnail_path
                                else "failed" if response.get("thumbnail_warning") else "set")
            project["youtube_thumbnail_status"] = thumbnail_status
            project["youtube_thumbnail_warning"] = response.get("thumbnail_warning", "")
            self._save(project)
            publishing_policy.audit(job_id, video_hash, account_id, "uploaded",
                                    str(video_id), verification["privacy_status"])
            result = {"job_id": job_id, "video_id": video_id,
                      "url": "https://www.youtube.com/watch?v=" + str(video_id),
                      "privacy": verification["privacy_status"],
                      "channel_id": verification["channel_id"],
                      "youtube_verified": True,
                      "thumbnail_status": thumbnail_status}
            if thumbnail_status == "failed":
                result["thumbnail_warning"] = project["youtube_thumbnail_warning"]
                result["next_step"] = "Call retry_youtube_thumbnail; the video itself is published"
            # Captions never put the verified video at risk: report their state and
            # let upload_youtube_captions retry or the owner grant the scope.
            captions = self._attach_youtube_captions(project, config)
            result["captions_status"] = captions["captions_status"]
            if captions.get("captions_warning"):
                result["captions_warning"] = captions["captions_warning"]
            return result

    def _attach_youtube_captions(self, project: dict[str, Any], config: dict[str, Any]) -> dict:
        from scripts import youtube_captions

        status: dict[str, Any] = {"captions_status": "failed", "captions_warning": ""}
        try:
            track = youtube_captions.build_caption_track(project, self._dir(project["id"]))
            token_files = [Path(config["youtube"].get(
                               "captions_token_file", youtube_captions.DEFAULT_CAPTIONS_TOKEN)).resolve(),
                           Path(config["youtube"].get("token_file", ".secrets/token.json")).resolve()]
            youtube = youtube_captions.captions_client(token_files)
            observed = youtube_captions.sync_captions(youtube, project, apply=True, subtitles=track)
            status = {"captions_status": "set", "captions_warning": "",
                      "caption_id": observed["caption_id"], "caption_sha256": observed["sha256"],
                      "caption_file": str(track)}
        except youtube_captions.CaptionsNotAuthorized as exc:
            status = {"captions_status": "not_authorized", "captions_warning": str(exc)}
        except Exception as exc:  # the video is already verified; never fail the publication
            status = {"captions_status": "failed",
                      "captions_warning": f"{type(exc).__name__}: {exc}"[:500]}
        project["youtube_captions"] = status
        self._save(project)
        return status

    def upload_youtube_captions(self, job_id: str) -> dict:
        """Attach the Spanish caption track to this project's verified upload; never uploads video."""
        with _LOCK:
            project = self._read(job_id)
            if project.get("status") != "published" or not project.get("video_id"):
                raise StudioError("Only a verified published project can receive captions")
            if not project.get("word_boundaries") and not project.get("subtitles"):
                raise StudioError("The project has no verified word boundaries or subtitles")
            status = self._attach_youtube_captions(project, self._config())
            if status["captions_status"] == "not_authorized":
                raise StudioError(status["captions_warning"])
            if status["captions_status"] != "set":
                raise StudioError("YouTube did not accept the captions: " + status["captions_warning"])
            return {"job_id": job_id, "video_id": project["video_id"], **status}

    def retry_youtube_thumbnail(self, job_id: str) -> dict:
        """Set the reviewed custom thumbnail on this project's verified upload; never uploads video."""
        with _LOCK:
            project = self._read(job_id)
            if project.get("status") != "published" or not project.get("video_id"):
                raise StudioError("Only a verified published project can retry its thumbnail")
            thumbnail = (project.get("youtube_metadata") or {}).get("thumbnail_path") or ""
            if not thumbnail or not Path(thumbnail).is_file():
                raise StudioError("Create the project thumbnail before retrying")
            config = self._config()
            secret_file = Path(config["youtube"]["credentials_file"]).resolve()
            token_file = Path(config["youtube"].get("token_file", ".secrets/token.json")).resolve()
            if not secret_file.is_file():
                raise StudioError("YouTube OAuth client secrets not configured")
            from scripts.Uploaders.youtube_uploader import YoutubeMediaUploader
            uploader = YoutubeMediaUploader(client_secrets_file=str(secret_file),
                                            token_file=str(token_file))
            expected = project.get("youtube_verified_channel_id")
            if not expected or uploader.get_channel_info()["id"] != expected:
                raise StudioError("Authenticated channel differs from the verified upload channel")
            uploader.validate_thumbnail(thumbnail, expected_aspect="16:9")
            try:
                uploader.set_thumbnail(project["video_id"], thumbnail)
            except Exception as exc:
                project["youtube_thumbnail_status"] = "failed"
                project["youtube_thumbnail_warning"] = f"{type(exc).__name__}: {exc}"[:500]
                self._save(project)
                raise StudioError("YouTube did not accept the thumbnail: "
                                  + project["youtube_thumbnail_warning"]) from exc
            project["youtube_thumbnail_status"] = "set"
            project["youtube_thumbnail_warning"] = ""
            self._save(project)
            return {"job_id": job_id, "video_id": project["video_id"],
                    "thumbnail": thumbnail, "thumbnail_status": "set"}

    def recover_upload_preflight_failure(self, job_id: str, *,
                                         video_sha256: str,
                                         error_stage: str,
                                         error_type: str) -> dict:
        """Owner-local recovery for a proven failure before any insert request.

        This method is intentionally not exposed as an MCP tool. It can clear an
        `upload_unknown` state only when the observed failure stage is before
        request construction, the local video hash is unchanged, the channel
        policy still matches, and the audit trail has exactly one unambiguous
        start/unknown pair without a YouTube video ID.
        """
        if error_stage not in ("metadata_preflight", "thumbnail_preflight"):
            raise StudioError("Only a recorded preflight failure can be recovered safely")
        if error_type not in ("OSError", "UnicodeEncodeError", "ValueError"):
            raise StudioError("The failure type is not a safe preflight-only error")
        with _LOCK:
            project = self._read(job_id)
            video = Path(project.get("video", "")).resolve()
            if (project.get("status") != "upload_unknown" or not video.is_file()
                    or self._hash(video) != video_sha256 or project.get("video_id")):
                raise StudioError("Project or video hash does not match the recoverable upload attempt")
            from scripts import publishing_policy
            owner_policy = publishing_policy.load()
            if not owner_policy or project.get("privacy_status") != owner_policy.get("privacy_status"):
                raise StudioError("Owner publishing policy changed; refusing preflight recovery")
            rows = [r for r in publishing_policy.records() if r.get("project_id") == job_id]
            if (len(rows) != 2 or [r.get("outcome") for r in rows] !=
                    ["upload_started", "upload_unknown"]
                    or any(r.get("video_id") or r.get("video_sha256") != video_sha256
                           or r.get("channel_id") != owner_policy.get("channel_id")
                           for r in rows)
                    or rows[-1].get("privacy_status") != owner_policy.get("privacy_status")):
                raise StudioError("Audit history is not a single, hash-bound ambiguous attempt")
            project["status"] = "draft"
            self._save(project)
            publishing_policy.audit(
                job_id, video_sha256, owner_policy["channel_id"],
                "preflight_failure_recovered", privacy_status=owner_policy["privacy_status"],
                details={"stage": error_stage, "error_type": error_type})
            return {"job_id": job_id, "status": project["status"],
                    "video_sha256": video_sha256,
                    "recovered_before_insert": True}

    def reconcile_youtube_upload(self, job_id: str, video_id: str) -> dict:
        """Read YouTube state and persist a previously ambiguous insert; never uploads."""
        if not isinstance(video_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
            raise ValueError("video_id must be an 11-character YouTube video ID")
        with _LOCK:
            project = self._read(job_id)
            if project.get("status") == "published":
                if project.get("video_id") != video_id:
                    raise StudioError("Project is already reconciled to a different YouTube video")
                return {"job_id": job_id, "video_id": video_id,
                        "url": "https://www.youtube.com/watch?v=" + video_id,
                        "privacy": project.get("privacy_status"), "already_reconciled": True}
            if project.get("status") not in ("upload_unknown", "upload_verification_failed"):
                raise StudioError("Only an uncertain or unverified upload can be reconciled")
            brief = self._require_approved_brief(project)
            video = Path(project.get("video", "")).resolve()
            if not video.is_file():
                raise StudioError("Rendered project video is missing")
            video_hash = self._hash(video)
            from scripts import publishing_policy
            history = [record for record in publishing_policy.records()
                       if record.get("project_id") == job_id
                       and record.get("video_sha256") == video_hash]
            attempt = next((record for record in reversed(history)
                            if record.get("outcome") == "upload_started"), None)
            if not attempt:
                raise StudioError("No audited upload attempt matches this project video")
            channel_id = attempt.get("channel_id", "")
            privacy = attempt.get("privacy_status", "")
            if (not channel_id or privacy not in publishing_policy.PRIVACY_STATUSES
                    or privacy != brief["privacy_status"]):
                raise StudioError("Audited upload attempt conflicts with the approved brief")
            owner_policy = publishing_policy.load()
            if owner_policy and owner_policy.get("channel_id") != channel_id:
                raise StudioError("Audited upload attempt does not match the owner-enrolled channel")

            config = self._config()
            secret_file = Path(config["youtube"]["credentials_file"]).resolve()
            token_file = Path(config["youtube"].get("token_file", ".secrets/token.json")).resolve()
            if not secret_file.is_file():
                raise StudioError("YouTube OAuth client secrets not configured")
            from scripts.Uploaders.youtube_uploader import YoutubeMediaUploader
            uploader = YoutubeMediaUploader(client_secrets_file=str(secret_file),
                                            token_file=str(token_file))
            channel = uploader.get_channel_info()
            if channel.get("id") != channel_id:
                raise StudioError("Authorized YouTube channel does not match the audited upload")
            if channel.get("title", "").strip().casefold() != "newsphere":
                raise StudioError("Authorized channel is not NewSphere")
            response = uploader.youtube.videos().list(
                part="snippet,status,contentDetails,processingDetails", id=video_id).execute()
            items = response.get("items", [])
            if len(items) != 1:
                raise StudioError("YouTube did not return the candidate video for reconciliation")
            remote = items[0]
            snippet, status = remote.get("snippet", {}), remote.get("status", {})
            if snippet.get("channelId") != channel_id:
                raise StudioError("Candidate YouTube video belongs to a different channel")
            if status.get("privacyStatus") != privacy:
                raise StudioError("Candidate YouTube video privacy differs from the approved upload")
            expected_title = str(project.get("youtube_metadata", {}).get("title", project["title"]))[:90]
            if snippet.get("title") != expected_title:
                raise StudioError("Candidate YouTube title does not match approved project metadata")
            processing = remote.get("processingDetails", {}).get("processingStatus", "unknown")

            project["video_id"] = video_id
            project["privacy_status"] = privacy
            project["youtube_verified_channel_id"] = channel_id
            project["youtube_processing_status"] = processing
            project["published_at"] = snippet.get("publishedAt") or datetime.now(timezone.utc).isoformat()
            project["status"] = "published"
            self._save(project)
            publishing_policy.audit(job_id, video_hash, channel_id, "uploaded",
                                    video_id, privacy)
            return {"job_id": job_id, "video_id": video_id,
                    "url": "https://www.youtube.com/watch?v=" + video_id,
                    "privacy": privacy, "channel_id": channel_id,
                    "title": snippet.get("title"), "processing_status": processing,
                    "already_reconciled": False, "youtube_verified": True}

    def studio_status(self) -> dict[str, Any]:
        """Read-only runtime and live, non-interactive account checks."""
        import importlib.metadata
        import shutil
        import sys

        config = self._config()
        try:
            edge_version = importlib.metadata.version("edge-tts")
        except importlib.metadata.PackageNotFoundError:
            edge_version = "not-installed"
        images = config.get("azure_images", {})
        paid_images = os.getenv("VIDEO_ENABLE_PAID_IMAGE_GENERATION", "false").lower() in ("true", "1", "yes")
        from scripts.publishing_policy import load as load_publish_policy
        publishing = load_publish_policy()
        from scripts.tts_service import kokoro_status
        youtube_auth = self._readonly_youtube_verification(config, publishing)
        media_source = os.getenv("MEDIA_SOURCE", config.get("settings", {}).get("media_source", "huggingface"))
        azure_ready = bool(images.get("endpoint") and images.get("api_key") and paid_images)
        return {
            "server": "VideoNews AI Studio",
            "transport": "stdio",
            "python_311": sys.version_info[:2] == (3, 11),
            "ffmpeg_available": shutil.which("ffmpeg") is not None,
            "ffprobe_available": shutil.which("ffprobe") is not None,
            "news_search_configured": bool(config.get("serpapi", {}).get("api_key")),
            "edge_tts_version": edge_version,
            "tts_provider": config["tts"]["provider"],
            "tts_auto_order": ["voicebox_local", "voicebox_lan", "kokoro_local"],
            "voicebox_lan_discovery": config.get("tts_voicebox", {}).get("discover_lan", True),
            "kokoro": kokoro_status(config),
            "image_import_inbox_ready": (self.workspace / "_imports").is_dir(),
            "paid_image_generation_enabled": bool(
                paid_images and images.get("endpoint") and images.get("api_key")
            ),
            "visual_provider_primary": "Azure MAI" if azure_ready else media_source,
            "visual_provider_legacy_alias": media_source,
            "visual_profile_default": "NewSphere Cinematic",
            "production_defaults": {"format": "long", "aspect_ratio": "16:9",
                                    "target_duration_seconds": 240, "minimum_duration_seconds": 180,
                                    "duration_range_seconds": [180, 300]},
            "image_generation_limits": {
                "max_scenes_per_job": int(os.getenv("VIDEO_IMAGE_MAX_SCENES_PER_JOB", "12")),
                "max_attempts_per_scene": int(os.getenv("VIDEO_IMAGE_MAX_ATTEMPTS_PER_SCENE", "2")),
            },
            **youtube_auth,
            "publishing_policy": "automatic_enabled" if publishing
            else "owner_enrollment_required",
            "publishing_default_privacy": publishing["privacy_status"] if publishing else None,
            "publishing_max_uploads_per_day": publishing["max_uploads_per_day"] if publishing else None,
            "publishing_uploads_unlimited": bool(publishing and publishing["max_uploads_per_day"] is None),
            "publishing_allowed_privacy": (publishing["allowed_privacy_statuses"]
                                           if publishing else []),
        }

    @staticmethod
    def _readonly_youtube_verification(config: dict[str, Any],
                                       publishing: dict[str, Any] | None) -> dict[str, Any]:
        """Verify the saved token against channels.list without launching OAuth UI."""
        settings = config.get("youtube", {})
        client_file = Path(settings.get("credentials_file", "")).resolve()
        token_file = Path(settings.get("token_file", ".secrets/token.json")).resolve()
        result = {
            "youtube_client_secrets_present": client_file.is_file(),
            "youtube_token_present": token_file.is_file(),
            "youtube_authorization_verified": False,
            "youtube_channel_id": None,
            "youtube_channel_title": None,
            "youtube_channel_matches_policy": False,
            "youtube_authorization_error": None,
        }
        if not client_file.is_file() or not token_file.is_file():
            result["youtube_authorization_error"] = "oauth_client_or_token_missing"
            return result
        try:
            from google.auth.transport.requests import Request
            from google.oauth2.credentials import Credentials
            from googleapiclient.discovery import build
            from scripts.Uploaders.youtube_uploader import YoutubeMediaUploader

            credentials = Credentials.from_authorized_user_file(
                str(token_file), scopes=YoutubeMediaUploader.SCOPES)
            if not credentials.valid:
                if credentials.expired and credentials.refresh_token:
                    credentials.refresh(Request())
                else:
                    result["youtube_authorization_error"] = "saved_token_invalid_or_not_refreshable"
                    return result
            service = build("youtube", "v3", credentials=credentials,
                            cache_discovery=False)
            response = service.channels().list(part="snippet", mine=True).execute()
            items = response.get("items", [])
            if len(items) != 1:
                result["youtube_authorization_error"] = "youtube_did_not_return_one_authenticated_channel"
                return result
            channel = items[0]
            channel_id = channel.get("id")
            channel_title = channel.get("snippet", {}).get("title")
            result.update(
                youtube_authorization_verified=bool(channel_id and channel_title),
                youtube_channel_id=channel_id,
                youtube_channel_title=channel_title,
                youtube_channel_matches_policy=bool(
                    publishing
                    and channel_id == publishing.get("channel_id")
                    and str(channel_title or "").strip().casefold() == "newsphere"
                ),
            )
        except Exception as exc:
            # Never return exception text from OAuth or Google client failures;
            # it may contain request details. The class and HTTP status suffice.
            status = getattr(getattr(exc, "resp", None), "status", None)
            result["youtube_authorization_error"] = (
                f"{type(exc).__name__}:{status}" if status else type(exc).__name__)
        return result

    def generate_graphic(self, job_id: str, scene_id: str, specification: dict) -> dict:
        from scripts.graphics_engine import GraphicsEngine
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            if scene_id not in {s['id'] for s in project.get('storyboard', [])}:
                raise ValueError('Unknown storyboard scene')
            if specification.get('aspect_ratio', '16:9') != project['aspect_ratio']:
                raise ValueError('Graphic orientation must match the approved project')
            if specification.get('kind')=='geographic_map':
                record=project.get('geometry_records',{}).get(specification.get('geometry_id'))
                if not record or self._hash(Path(record['path']))!=record['sha256']:
                    raise StudioError('Map requires an integrity-checked imported geometry_id')
                geometry=json.loads(Path(record['path']).read_text(encoding='utf-8'))
                if specification.get('geometry') and specification['geometry']!=geometry:
                    raise StudioError('Inline map geometry differs from the imported dataset')
                specification=dict(specification,geometry=geometry,geometry_source=record['source_url'])
            # Graphics open with a staggered card entrance unless the caller asks
            # for narration-timed motion (reveal/bars/...) or a still ('none').
            specification = dict(specification)
            specification.setdefault('animation', 'entrance')
            timing_sha = None
            if specification['animation'] not in ('none', 'entrance'):
                from scripts.graphic_timing import bind_timing
                if not project.get('voice') or not project.get('word_boundaries'):
                    raise StudioError('Generate aligned voice before animated graphics')
                specification = bind_timing(project, scene_id, specification,
                    self._probe_duration(Path(project['voice'])))
                timing_sha = self._hash(Path(project['word_boundaries']))
            result = GraphicsEngine(s['url'] for s in project['sources']).render(
                specification, self._dir(job_id) / 'graphics')
            existing = [a for a in project.get('asset_records', []) if a.get('scene_id') == scene_id]
            if (len(existing)==1 and existing[0].get('sha256')==result['sha256'] and
                Path(existing[0].get('path','')).is_file() and self._hash(Path(existing[0]['path']))==result['sha256'] and
                existing[0].get('animation_sha256')==result.get('animation_sha256')):
                if timing_sha and existing[0].get('animation_timing_sha256')!=timing_sha:
                    existing[0]['animation_timing_sha256']=timing_sha
                    project['video']=''
                    self._invalidate_review(project)
                    self._save(project)
                return dict(result, asset=existing[0], reused=True)
            project['asset_records']=[a for a in project.get('asset_records',[]) if a.get('scene_id')!=scene_id]
            project['images']=[a['path'] for a in project['asset_records']]
            for scene in project['storyboard']:
                if scene['id']==scene_id:scene['asset_ids']=[]
            project['video']=''
            self._invalidate_review(project)
            self._save(project)
            name = Path(result['png']).name
            shutil.copy2(result['png'], self.workspace / '_imports' / name)
            imported = self.import_asset(job_id, name, scene_id, {
                'source': 'Original source-bound local graphic', 'provider': 'NewSphere GraphicsEngine',
                'license': 'Original channel composition', 'synthetic_media': False,
                'specification': json.dumps(result['spec'], ensure_ascii=False)})
            if result.get('animation'):
                current = self._read(job_id)
                asset = next(a for a in current['asset_records'] if a['id']==imported['asset']['id'])
                asset['animation'] = result['animation']
                asset['animation_sha256'] = self._hash(Path(result['animation']))
                asset['animation_timing_sha256'] = timing_sha
                asset['animation_kind'] = result['spec']['animation']
                self._save(current)
            return dict(result, asset=imported['asset'])

    def select_music(self, job_id: str, mood: str = 'ambient', category: str = 'Neutral Ambient') -> dict:
        from scripts.music_library import MusicLibrary
        with _LOCK:
            project = self._read(job_id)
            self._require_editable(project)
            selection = MusicLibrary(os.getenv('VIDEO_MUSIC_LIBRARY', 'assets/music')).select(mood, category)
            project['music_selection'] = selection
            credit=(selection.get('track') or {}).get('attribution','')
            from scripts.music_credit import apply_credit
            metadata=project.setdefault('youtube_metadata',{})
            metadata['description']=apply_credit(metadata.get('description',''),credit)
            project['video'] = ''
            self._invalidate_review(project)
            self._save(project)
            return selection

    def _music_path(self, project):
        if 'music_selection' not in project:
            return self._config().get('video_result',{}).get('background_music') or None
        from scripts.music_library import MusicLibrary
        path=MusicLibrary(os.getenv('VIDEO_MUSIC_LIBRARY','assets/music')).verify_selection(project['music_selection'])
        if not path:return None
        from scripts.audio_engine import prepare_loop,probe_audio
        declared=project['music_selection']['track']['duration']
        if abs(probe_audio(path)[1]-declared)>max(.1,declared*.01):
            raise StudioError('Music duration differs from its licensed catalog record')
        target=self._dir(project['id'])/'music_loop.wav'
        prepare_loop(path,target)
        return str(target)

    def configure_audio(self, job_id: str, settings: dict) -> dict:
        from scripts.production_audio import AudioSettings
        validated=AudioSettings.model_validate(settings).model_dump()
        with _LOCK:
            project=self._read(job_id);self._require_editable(project)
            project['audio_settings']=validated;project['video']=''
            self._invalidate_review(project);self._save(project)
        return validated

    def import_geometry(self, job_id: str, staged_filename: str, source_url: str) -> dict:
        if Path(staged_filename).name!=staged_filename or not staged_filename.endswith('.geojson'):
            raise ValueError('Stage a plain .geojson filename in the import inbox')
        with _LOCK:
            project=self._read(job_id);self._require_editable(project)
            if source_url not in {s['url'] for s in project['sources']}:
                raise ValueError('Register the geographic dataset source first')
            path=(self.workspace/'_imports'/staged_filename).resolve()
            if path.parent!=(self.workspace/'_imports').resolve() or path.stat().st_size>5*1024*1024:
                raise ValueError('Geometry must be a staged file up to 5 MB')
            data=json.loads(path.read_text(encoding='utf-8'))
            from scripts.graphics_engine import GraphicsEngine
            GraphicsEngine([source_url]).validate({'kind':'geographic_map','title':'Geometry validation',
                'items':[{'label':'Dataset','source_url':source_url}], 'geometry':data,'geometry_source':source_url})
            digest=self._hash(path);folder=self._dir(job_id)/'geometry';folder.mkdir(exist_ok=True)
            target=folder/(digest+'.geojson');shutil.copy2(path,target)
            record={'id':digest,'path':str(target),'sha256':digest,'source_url':source_url}
            project.setdefault('geometry_records',{})[digest]=record;self._save(project)
            return record

    def _production_audio(self, project):
        music=self._music_path(project)
        if 'audio_settings' not in project:return Path(project['voice']),music,False,None
        from scripts.production_audio import master, AudioSettings
        settings=AudioSettings.model_validate(project['audio_settings'])
        audio=master(project['voice'],music,settings.model_dump(),self._dir(project['id']))
        return audio,None,True,f'{settings.bitrate_kbps}k'

    def list_projects(self, limit: int = 20) -> list[dict]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be 1-100")
        with _LOCK:
            projects = []
            for folder in sorted(self.workspace.iterdir(), key=lambda p: p.stat().st_mtime,
                                 reverse=True):
                if folder.is_dir() and _ID.fullmatch(folder.name) and (folder / "project.json").is_file():
                    data = self._read(folder.name)
                    projects.append({k: data[k] for k in ("id", "title", "status", "format", "video_id")})
                    if len(projects) >= limit:
                        break
            return projects
