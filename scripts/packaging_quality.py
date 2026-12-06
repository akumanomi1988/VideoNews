"""Deterministic packaging checks: spoken headline, thumbnail copy, tags and hashtags.

These checks cannot judge whether a title is controversial or a thumbnail is
compelling; they catch the mechanical failures that make packaging say nothing
(label lists, unsupported glyphs, an opening that never reads the title).
"""
import re
import unicodedata

from scripts.editorial_overlays import words

# Function words that carry no search or promise value in a Spanish title.
_STOPWORDS = frozenset("""
a al algo ante antes como con contra cual cuando de del desde donde dos e el ella
ellas ellos en entre era es esa ese eso esta este esto estos estas fue ha han hasta
hay la las le les lo los mas más me mi mis muy ni no nos o os para pero por porque
qué que quien quién se sea ser si sí sin sobre su sus te tu tus un una uno unos unas
y ya yo
""".split())

#: Characters the thumbnail card font is known to render. A production thumbnail
#: once drew "·" as an empty box; anything outside this set is rejected up front.
THUMBNAIL_ALLOWED = set(
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    "ÁÉÍÓÚÜÑáéíóúüñ0123456789 ¿?¡!.,:%€$+-'\"«»"
)
_LABEL_SEPARATORS = re.compile(r"\s[-–—|/·•]\s|[·•|]")
HASHTAG_PATTERN = re.compile(r"^#[^\W_][\w]{1,49}$")


def _fold(token):
    return "".join(c for c in unicodedata.normalize("NFKD", token) if not unicodedata.combining(c))


def title_keywords(title):
    """Content words of a title, accent-folded; numerals are excluded because
    narration may spell them out ("noventa y tres mil")."""
    return [_fold(w) for w in words(title)
            if w not in _STOPWORDS and not w.isdigit() and len(w) > 2]


def opening_title_coverage(script, title, window=50):
    """Share of the title's content words spoken within the opening window."""
    keywords = title_keywords(title)
    if not keywords:
        return None, []
    opening = {_fold(w) for w in words(script)[:window]}
    missing = [w for w in dict.fromkeys(keywords) if w not in opening]
    unique = len(dict.fromkeys(keywords))
    return round((unique - len(missing)) / unique, 2), missing


OPENING_TITLE_MIN_COVERAGE = 0.7


def opening_reads_title(script, title):
    coverage, missing = opening_title_coverage(script, title)
    if coverage is None:
        return {"opening_reads_title": None, "title_coverage": None, "title_words_missing": []}
    return {"opening_reads_title": coverage >= OPENING_TITLE_MIN_COVERAGE,
            "title_coverage": coverage, "title_words_missing": missing}


def normalize_hashtag(value):
    """Turn "precio de la vivienda" or "#Vivienda" into a valid single-token hashtag."""
    parts = re.findall(r"[^\W_]+", str(value))
    if not parts:
        return ""
    if len(parts) == 1:
        token = parts[0]
    else:
        token = "".join(p[:1].upper() + p[1:] for p in parts)
    tag = "#" + token[:49]
    return tag if HASHTAG_PATTERN.match(tag) else ""


def thumbnail_diagnostics(text):
    text = str(text or "").strip()
    tokens = text.split()
    unsupported = sorted({c for c in text if c not in THUMBNAIL_ALLOWED})
    return {
        "thumbnail_text": text,
        "thumbnail_word_count": len(tokens),
        "thumbnail_unsupported_characters": unsupported,
        # "CEUTA - 93.000 - INVESTIGACIÓN" lists nouns instead of saying something.
        "thumbnail_label_list": bool(_LABEL_SEPARATORS.search(text)),
        "thumbnail_too_long": len(text) > 30 or len(tokens) > 5,
        "thumbnail_too_short": len(tokens) < 2,
    }


def packaging_diagnostics(project, metadata=None):
    metadata = metadata if metadata is not None else project.get("youtube_metadata", {})
    title = str(metadata.get("title", ""))
    description = str(metadata.get("description", ""))
    tags = [str(t) for t in metadata.get("tags", [])]
    hashtags = [normalize_hashtag(h) for h in metadata.get("hashtags", [])]
    diagnostics = {"title_length": len(title), "title_over_90": len(title) > 90}
    diagnostics.update(opening_reads_title(project.get("script", ""), title))
    keywords = list(dict.fromkeys(title_keywords(title)))
    head = {_fold(w) for w in words(description[:200])}
    diagnostics["description_opening_shares_title"] = (
        not keywords or sum(k in head for k in keywords) / len(keywords) >= 0.5)
    diagnostics["tag_count"] = len(tags)
    diagnostics["tags_outside_10_15"] = not 10 <= len(tags) <= 15
    diagnostics["brand_tag_missing"] = not any(t.strip().casefold() == "newsphere" for t in tags)
    diagnostics["hashtags"] = [h for h in hashtags if h]
    diagnostics["hashtags_invalid"] = [str(h) for h, n in zip(metadata.get("hashtags", []), hashtags) if not n]
    diagnostics["hashtags_outside_2_3"] = not 2 <= len(diagnostics["hashtags"]) <= 3
    diagnostics.update(thumbnail_diagnostics(metadata.get("thumbnail_text", "")))
    return diagnostics


def blocking_packaging_problems(project):
    """Packaging failures that must stop a NewSphere long-form release."""
    metadata = project.get("youtube_metadata", {})
    if not metadata.get("title"):
        return []
    found = packaging_diagnostics(project, metadata)
    problems = []
    if found["opening_reads_title"] is False:
        problems.append(
            "Opening narration must read the video title as its headline (titular); missing title words: "
            + ", ".join(found["title_words_missing"]))
    if found["thumbnail_unsupported_characters"]:
        problems.append("Thumbnail text uses characters the card font cannot draw: "
                        + " ".join(found["thumbnail_unsupported_characters"]))
    if found["thumbnail_label_list"]:
        problems.append("Thumbnail text is a list of labels; write one punchy claim, judgment or question")
    rendered = project.get("rendered_headline")
    if project.get("video") and rendered is not None and rendered != headline_text(metadata["title"]):
        problems.append("Rendered opening headline differs from the YouTube title; render the video again")
    problems.extend(_early_cta_problem(project))
    return problems


def _early_cta_problem(project):
    from scripts.editorial_quality import early_cta
    tokens = words(project.get("script", ""))
    if tokens and early_cta(tokens, project.get("format")):
        if project.get("format") == "short":
            return ["Short asks for like/subscribe before its final quarter; keep the CTA for the last line"]
        return ["Like/subscribe CTA appears in the first two minutes; move it to the closing despedida"]
    return []


SHORT_HOOK_WINDOW = 20


def blocking_short_problems(project):
    """Release blockers for a NewSphere Short: the hook is the title, said at once."""
    metadata = project.get("youtube_metadata", {})
    title = metadata.get("title")
    if not title:
        return []
    problems = []
    coverage, missing = opening_title_coverage(project.get("script", ""), title, window=SHORT_HOOK_WINDOW)
    if coverage is not None and coverage < OPENING_TITLE_MIN_COVERAGE:
        problems.append("A Short must say its title hook in the first sentence; missing title words: "
                        + ", ".join(missing))
    problems.extend(_early_cta_problem(project))
    return problems


def headline_text(title):
    """Title text safe for the libass headline card (no override markup)."""
    return re.sub(r"[{}\\]", "", " ".join(str(title).split()))[:100]


def wrap_headline(text, width=40, max_lines=3):
    lines, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines - 1] + [" ".join(lines[max_lines - 1:])]
    return lines
