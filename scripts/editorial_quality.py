"""Deterministic diagnostics. Claim support and novelty are editorial judgments."""
from collections import Counter
import re

from scripts.editorial_overlays import words

FORMAT_RANGES = {
    "DAILY_BRIEF": (300, 480),
    "DEEP_DIVE": (360, 600),
    "BREAKING_EXPLAINER": (120, 240),
}

# Beats the NewSphere desk covers without a written exception. Channel data
# (2026-12) showed political conflict, named public figures, breaking events,
# technology, games and space far outperforming statistics explainers, so the
# desk is no longer limited to household finances.
DESK_TOPICS = frozenset({
    "política", "elecciones", "gobierno", "corrupción", "justicia", "tribunales",
    "inmigración", "sucesos", "clima", "tiempo", "tecnología", "inteligencia artificial",
    "videojuegos", "espacio", "ciencia", "deportes",
    "gasto público", "fiscalidad", "amnistía", "independentismo", "okupación",
    "seguridad", "fronteras", "defensa", "educación", "libertad de expresión",
    "vivienda", "alquiler", "hipotecas", "empleo", "salarios", "impuestos", "ayudas",
    "prestaciones", "consumo", "precios", "energía", "normativa", "servicios",
})
RUBRIC = ("practical_impact", "novelty", "source_support", "visual_explanation", "timeliness")


def rank_candidates(candidates, published_urls):
    """Rank the editor's evidence-backed assessments, never audience demand."""
    eligible = []
    rejected = []
    for candidate in candidates:
        ratings = candidate["ratings"]
        if (set(ratings) - {"audience_fit"} != set(RUBRIC)
                or any(type(v) is not int or not 0 <= v <= 2 for v in ratings.values())):
            raise ValueError("Each editorial criterion must use 0, 1 or 2")
        reason = None
        if candidate["repeats_event"] or set(candidate["source_urls"]) & published_urls:
            reason = "published_overlap"
        elif ratings["source_support"] != 2 or not candidate["source_urls"]:
            reason = "insufficient_corroboration"
        elif not ratings["practical_impact"] or not ratings["novelty"]:
            reason = "no_practical_change"
        elif candidate["topic"] not in DESK_TOPICS and not candidate["exception_reason"].strip():
            reason = "unjustified_exception"
        if reason:
            rejected.append({"title": candidate["title"], "reason": reason})
        else:
            eligible.append(candidate)
    # Attention first: the editor's sourced judgement of conflict, named actors
    # and stakes the audience already cares about (audience_fit), then the rubric.
    eligible.sort(key=lambda item: (
        item["ratings"].get("audience_fit", item["ratings"]["practical_impact"]),
        sum(item["ratings"][metric] for metric in RUBRIC),
        item["ratings"]["practical_impact"],
    ), reverse=True)
    return {"eligible": eligible, "rejected": rejected}


# Measured on Kokoro em_alex at speed 1.0: 631 Spanish words -> 233 s.
SPANISH_WORDS_PER_SECOND = 2.7
GREETING_OPENINGS = ("bienvenidos", "bienvenidas", "hola", "en el vídeo de hoy", "hoy vamos a hablar")
CTA_WORDS = frozenset({"suscríbete", "suscribete", "suscribirte", "suscríbanse", "campana",
                       "campanita", "like"})
#: About two minutes of narration. Asking for a like or subscription before the
#: viewer has received the stories drove viewers away; the CTA belongs late.
EARLY_CTA_WORDS_LONG = 300


def early_cta(tokens, video_format):
    """True when like/subscribe wording appears before the late CTA window."""
    if video_format == "short":
        cutoff = int(len(tokens) * 0.75)
    else:
        cutoff = min(EARLY_CTA_WORDS_LONG, int(len(tokens) * 0.8))
    return bool(set(tokens[:cutoff]) & CTA_WORDS)


def format_range(editorial_format):
    return FORMAT_RANGES.get(editorial_format)


def minimum_duration_seconds(project):
    brief = project.get('editorial_brief', {})
    if brief.get('editorial_format') == 'BREAKING_EXPLAINER' and brief.get('format') == 'long':
        return FORMAT_RANGES['BREAKING_EXPLAINER'][0]
    return project.get('production_preferences', {}).get('minimum_duration_seconds', 0)


def estimated_duration_seconds(script):
    return round(len(words(script)) / SPANISH_WORDS_PER_SECOND, 1)


def duplicate_segments(narration):
    seen = {}
    duplicates = []
    for index, segment in enumerate(narration, 1):
        tokens = tuple(words(segment.get('text', '')))
        scene_id = segment.get('scene_id', f'scene-{index}')
        if len(tokens) >= 6 and tokens in seen:
            duplicates.append({'scene_id': scene_id, 'repeats': seen[tokens]})
        seen.setdefault(tokens, scene_id)
    return duplicates


def script_diagnostics(project, duration=None):
    narration = project.get("narration", [])
    script = project.get("script", "")
    sentences = Counter(
        " ".join(parts)
        for item in re.split(r"[.!?]+", script)
        if len(parts := words(item)) >= 6
    )
    tokens = words(script)
    opening = " ".join(tokens[:15])
    brief = project.get("editorial_brief", {})
    editorial_format = brief.get("editorial_format")
    bounds = format_range(editorial_format)
    estimate = estimated_duration_seconds(script)
    measured_or_estimated = duration if duration is not None else estimate
    if bounds:
        # Editorial formats open on a sourced fact; the welcome and early CTA
        # belong to the classic single-story template only.
        generic_opening = opening.startswith(GREETING_OPENINGS)
    else:
        generic_opening = opening.startswith("en el vídeo de hoy")
    first_quarter = set(tokens[:max(1, len(tokens) // 4)])
    target = brief.get("target_duration_seconds")
    tolerance = None
    if isinstance(target, int):
        tolerance = max(brief.get("duration_tolerance_seconds", 0), round(target * 0.10))
    from scripts.packaging_quality import opening_reads_title
    headline = (project.get("youtube_metadata", {}).get("title")
                or brief.get("working_title") or "")
    return {
        **opening_reads_title(script, headline),
        "headline_checked": headline,
        "editorial_format": editorial_format,
        "segment_count": len(narration),
        "word_count": len(tokens),
        "estimated_duration_seconds": estimate,
        "generic_opening": generic_opening,
        "early_cta_in_editorial_format": bool(bounds and first_quarter & CTA_WORDS),
        "early_cta": early_cta(tokens, project.get("format") or brief.get("format")),
        "repeated_sentences": [s for s, count in sentences.items() if count > 1],
        "duplicate_segments": duplicate_segments(narration),
        "measured_duration_seconds": duration,
        "outside_format_guideline": bool(bounds and not bounds[0] <= measured_or_estimated <= bounds[1]),
        "outside_target_duration": bool(tolerance is not None
                                        and abs(measured_or_estimated - target) > tolerance),
        "editorial_review_required": [
            "opening_delivers_title_promise", "each_beat_adds_information", "sources_support_each_claim",
            "opinion_is_marked_and_grounded_in_cited_facts",
        ],
    }
