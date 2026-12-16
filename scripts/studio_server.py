"""stdio MCP entry point for VideoNews AI Studio (Windows Python 3.11).

Run from the repository root: py -3.11 -m scripts.studio_server
All legacy print() output is redirected to stderr to protect JSON-RPC stdout.
"""
from __future__ import annotations

import contextlib
import sys
import threading
from typing import Annotated, Any, Literal

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, ConfigDict, Field

from scripts.studio_mcp import VideoNewsStudio, install_job_stdout_router
from scripts.production_audio import AudioSettings
from scripts.graphics_engine import GraphicSpec

mcp = FastMCP("VideoNews AI Studio")
_stdio_lock = threading.RLock()
_studio = VideoNewsStudio()
install_job_stdout_router()


class _StrictBriefModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class BriefStory(_StrictBriefModel):
    title: str = Field(min_length=1, max_length=500)
    summary: str = Field(min_length=1, max_length=3000)
    primary_url: str = Field(min_length=8, max_length=2000, pattern=r"^https://")
    why_selected: str = Field(min_length=1, max_length=2000)


class BriefAlternative(_StrictBriefModel):
    title: str = Field(min_length=1, max_length=500)
    primary_url: str = Field(min_length=8, max_length=2000, pattern=r"^https://")
    reason: str = Field(min_length=1, max_length=2000)


class BriefSource(_StrictBriefModel):
    title: str = Field(min_length=1, max_length=500)
    url: str = Field(min_length=8, max_length=2000, pattern=r"^https://")
    publisher: str = Field(min_length=1, max_length=200)
    published_at: str = Field(max_length=100)
    supports: str = Field(min_length=1, max_length=3000)


class EditorialBrief(_StrictBriefModel):
    editorial_format: Literal["DAILY_BRIEF", "DEEP_DIVE", "BREAKING_EXPLAINER"] | None = None
    selection_mode: Literal["manual", "delegated"]
    selected_story: BriefStory
    alternatives: list[BriefAlternative] = Field(max_length=20)
    verified_sources: list[BriefSource] = Field(min_length=1, max_length=30)
    format: Literal["short", "long"]
    aspect_ratio: Literal["9:16", "16:9"]
    target_duration_seconds: int = Field(ge=10, le=3600)
    editorial_angle: str = Field(min_length=1, max_length=2000)
    tone: str = Field(min_length=1, max_length=2000)
    target_audience: str = Field(min_length=1, max_length=2000)
    language: str = Field(min_length=1, max_length=2000)
    narrative_concept: str = Field(min_length=1, max_length=2000)
    opening_hook: str = Field(min_length=1, max_length=2000)
    visual_strategy: str = Field(min_length=1, max_length=2000)
    image_sources: list[Annotated[str, Field(min_length=1, max_length=300)]] = Field(min_length=1, max_length=20)
    destination: Literal["NewSphere"]
    privacy_status: Literal["public", "private", "unlisted"]
    approval_status: Literal["proposed", "approved"]
    duration_tolerance_seconds: int = Field(ge=3, le=300)
    # The YouTube title the opening narration reads aloud as its headline.
    working_title: str | None = Field(default=None, min_length=1, max_length=100)
    # NewSphere's one-sentence opinion, grounded in the verified sources.
    editorial_stance: str | None = Field(default=None, min_length=1, max_length=1000)


class CandidateAssessment(_StrictBriefModel):
    title: str = Field(min_length=1, max_length=500)
    topic: str = Field(min_length=1, max_length=80)
    source_urls: list[str] = Field(max_length=30)
    ratings: dict[str, int]
    repeats_event: bool
    assessment: str = Field(min_length=1, max_length=2000)
    exception_reason: str = Field(default="", max_length=500)


def call(method: str, **kwargs: Any) -> Any:
    # Legacy providers print progress and debug info. MCP stdio is JSON-RPC only.
    with _stdio_lock, contextlib.redirect_stdout(sys.stderr):
        return getattr(_studio, method)(**kwargs)


@mcp.tool()
def research_news(query: str, language: str = "es", limit: int = 10,
                  country: str = "es", category: str = "") -> dict:
    """Return recent source leads with freshness, duplicate, and local-project match heuristics."""
    return call("research_news", query=query, language=language, limit=limit,
                country=country, category=category)


@mcp.tool()
def retrieve_article(url: str) -> dict:
    """Retrieve bounded source material from a public article URL with redirect checks."""
    return call("retrieve_article", url=url)


@mcp.tool()
def create_script(title: str, source_text: str, source_url: str = "",
                  video_format: str = "short") -> dict:
    """Persist caller-authored narration without making any LLM call."""
    return call("create_script", title=title, source_text=source_text,
                source_url=source_url, video_format=video_format)


@mcp.tool()
def create_project(title: str, video_format: Literal["short", "long"] = "long") -> dict:
    """Create a blank structured project for ChatGPT-authored editorial materials."""
    return call("create_project", title=title, video_format=video_format)


@mcp.tool()
def save_sources(job_id: str, sources: list[dict]) -> dict:
    """Persist source references and retrieval dates; sources remain unverified leads."""
    return call("save_sources", job_id=job_id, sources=sources)


@mcp.tool()
def rank_editorial_candidates(candidates: list[CandidateAssessment]) -> dict:
    """Rank the agent's sourced assessments against the NewSphere desk rubric."""
    return call("rank_editorial_candidates", candidates=[item.model_dump() for item in candidates])


@mcp.tool()
def find_related_videos(job_id: str, terms: list[str], limit: int = 5) -> dict:
    """Find published catalogue candidates for an editor to consider as the next video."""
    return call('find_related_videos', job_id=job_id, terms=terms, limit=limit)


@mcp.tool()
def plan_end_screen(job_id: str, related_project_id: str, relationship: str,
                    playlist_id: str | None = None) -> dict:
    """Create a local handoff for placing a related video in YouTube Studio."""
    return call("plan_end_screen", job_id=job_id, related_project_id=related_project_id,
                relationship=relationship, playlist_id=playlist_id)


@mcp.tool()
def save_editorial_brief(job_id: str, brief: EditorialBrief) -> dict:
    """Persist strict, versioned editorial decisions; content changes reset approval to proposed."""
    return call("save_editorial_brief", job_id=job_id, brief=brief.model_dump(exclude_none=True))


@mcp.tool()
def save_script(job_id: str, narration: str | list[dict]) -> dict:
    """Persist ChatGPT-authored narration or scene-linked narration segments."""
    return call("save_script", job_id=job_id, narration=narration)


@mcp.tool()
def save_editorial_review(job_id: str, review: dict) -> dict:
    """Store the agent's question, answer and sourced beats for the saved narration."""
    return call('save_editorial_review', job_id=job_id, review=review)


@mcp.tool()
def save_storyboard(job_id: str, scenes: list[dict]) -> dict:
    """Persist ChatGPT-authored scene instructions and visual prompts."""
    return call("save_storyboard", job_id=job_id, scenes=scenes)


@mcp.tool()
def save_youtube_metadata(job_id: str, metadata: dict) -> dict:
    """Persist title, description, tags, 2-3 hashtags, thumbnail copy and synthetic-media flag; returns packaging_diagnostics."""
    return call("save_youtube_metadata", job_id=job_id, metadata=metadata)


@mcp.tool()
def revise_script(job_id: str, script: str) -> dict:
    """Replace project narration and invalidate obsolete assets/review approval."""
    return call("revise_script", job_id=job_id, script=script)


@mcp.tool()
def generate_images(job_id: str, prompts: list[str] | None = None,
                    count: int | None = None, style: str = "RUBBER_HOSE") -> dict:
    """Generate and persist one original cinematic AI visual per missing storyboard scene; never falls back to stock."""
    return call("start_job", action="generate_images", project_id=job_id,
                arguments={"prompts": prompts, "count": count, "style": style})


@mcp.tool()
def generate_stock_images(job_id: str) -> dict:
    """Explicitly fetch licensed Pexels visuals for a project that selected stock as its source."""
    return call("start_job", action="generate_stock_images", project_id=job_id)


@mcp.tool()
def create_thumbnail(job_id: str) -> dict:
    """Create a validated NewSphere thumbnail asynchronously from project visuals and metadata."""
    return call("start_job", action="create_thumbnail", project_id=job_id)


@mcp.tool()
def import_asset(job_id: str, staged_filename: str, scene_id: str,
                 provenance: dict) -> dict:
    """Import a validated image from output/studio/_imports into a project."""
    return call("import_asset", job_id=job_id, staged_filename=staged_filename,
                scene_id=scene_id, provenance=provenance)


@mcp.tool()
def list_assets(job_id: str) -> list[dict]:
    """List project-scoped assets with source provenance and SHA-256."""
    return call("list_assets", job_id=job_id)


@mcp.tool()
def generate_voice(job_id: str, voice: str | None = None, provider: str | None = None,
                   speed: float | None = None) -> dict:
    """Narrate with auto (Voicebox local, LAN, then Kokoro) or an explicit provider."""
    return call("start_job", action="generate_voice", project_id=job_id,
                arguments={"voice": voice, "provider": provider, "speed": speed})


@mcp.tool()
def generate_subtitles(job_id: str, max_words: int = 5) -> dict:
    """Group the existing TTS word-level subtitles using the existing SRT processor."""
    return call("start_job", action="generate_subtitles", project_id=job_id,
                arguments={"max_words": max_words})


@mcp.tool()
def render_video(job_id: str) -> dict:
    """Render the approved brief using FFmpeg and verify actual duration, resolution, and streams."""
    return call("start_job", action="render_video", project_id=job_id)


@mcp.tool()
def render_preview(job_id: str) -> dict:
    """Start a 360p preview render for inspection before final rendering."""
    return call("start_job", action="render_preview", project_id=job_id)


@mcp.tool()
def get_job(job_id: str) -> dict:
    """Poll a long-running media job for status and its result or safe error."""
    return call("get_job", job_id=job_id)


@mcp.tool()
def review_video(job_id: str) -> dict:
    """Compare the final artifact with its approved brief; report blocking technical/editorial issues."""
    return call("review_video", job_id=job_id)


@mcp.tool()
def publish_youtube(job_id: str,
                    privacy_status: Literal["public", "private", "unlisted"] | None = None) -> dict:
    """Publish only after brief QA and matching local owner authorization; verify effective YouTube status."""
    return call("publish_youtube", job_id=job_id, privacy_status=privacy_status)


@mcp.tool()
def retry_youtube_thumbnail(job_id: str) -> dict:
    """Set the project's custom thumbnail on its verified published video; never uploads a video."""
    return call("retry_youtube_thumbnail", job_id=job_id)


@mcp.tool()
def upload_youtube_captions(job_id: str) -> dict:
    """Attach the Spanish caption track to the project's verified published video; never uploads a video."""
    return call("upload_youtube_captions", job_id=job_id)


@mcp.tool()
def reconcile_youtube_upload(job_id: str, video_id: str) -> dict:
    """Read YouTube and persist an ambiguous existing upload; this tool never starts an upload."""
    return call("reconcile_youtube_upload", job_id=job_id, video_id=video_id)


@mcp.tool()
def get_project(job_id: str) -> dict:
    """Inspect current project state and artifact paths without reading credentials."""
    return call("get_project", job_id=job_id)


@mcp.tool()
def generate_graphic(job_id: str, scene_id: str, specification: GraphicSpec) -> dict:
    """Render a source-bound local graphic and import it into the scene.

    Motion defaults to a staggered card entrance (no voice needed). Use reveal/bars/
    highlight/timeline/path/move/before_after with cue_phrases after aligned voice
    for narration-timed motion, or animation="none" for a still.
    """
    return call("start_job", action="generate_graphic", project_id=job_id,
                arguments={"scene_id": scene_id,
                           # Unset fields stay unset so Studio can apply its motion default.
                           "specification": specification.model_dump(exclude_unset=True)})


@mcp.tool()
def select_music(job_id: str, mood: str = "ambient", category: str = "Neutral Ambient") -> dict:
    """Persist a licensed local music selection or an explicit no-track reason."""
    return call("select_music", job_id=job_id, mood=mood, category=category)


@mcp.tool()
def import_geometry(job_id: str, staged_filename: str, source_url: str) -> dict:
    """Register an owner-staged source-bound GeoJSON polygon, preserving its checksum."""
    return call('import_geometry',job_id=job_id,staged_filename=staged_filename,source_url=source_url)


@mcp.tool()
def configure_audio(job_id: str, settings: AudioSettings) -> dict:
    """Persist strict per-project EQ/compression, music level, ducking and AAC bitrate settings."""
    return call('configure_audio',job_id=job_id,settings=settings.model_dump())


@mcp.tool()
def studio_status() -> dict:
    """Read-only Windows readiness report without exposing tokens or keys."""
    return call("studio_status")


@mcp.tool()
def list_projects(limit: int = 20) -> list[dict]:
    """List recent local projects and publishing states."""
    return call("list_projects", limit=limit)


if __name__ == "__main__":
    # Windows NumPy/Pillow DLL initialization can block when first imported
    # inside a tool while stdio reader threads are already active. Initialize
    # the existing renderer dependencies before starting those readers.
    # This does not load optional Kokoro/ONNX dependencies into Studio.
    import numpy
    from PIL import Image
    mcp.run(transport="stdio")
