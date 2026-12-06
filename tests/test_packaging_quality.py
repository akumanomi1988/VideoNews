import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.editorial_overlays import ass_document, opening_headline
from scripts.packaging_quality import (
    blocking_packaging_problems, normalize_hashtag, opening_reads_title, packaging_diagnostics,
    thumbnail_diagnostics, wrap_headline,
)
from scripts.Uploaders.youtube_uploader import YoutubeMediaUploader

TITLE = "Ceuta: 93.000 entradas y nadie asume responsabilidades en Interior"


def test_opening_must_read_the_video_title():
    reads = ("Bienvenidos a NewSphere. Ceuta: noventa y tres mil entradas y nadie asume "
             "responsabilidades en Interior. Y lo peor es lo que viene ahora.")
    vague = ("Bienvenidos a NewSphere. Hoy vamos a hablar de lo que pasa en la frontera sur "
             "y de por qué deberías prestar atención.")
    assert opening_reads_title(reads, TITLE)["opening_reads_title"] is True
    result = opening_reads_title(vague, TITLE)
    assert result["opening_reads_title"] is False
    assert "responsabilidades" in result["title_words_missing"]
    # Accents and spelled-out numbers do not defeat the check.
    assert opening_reads_title("La subida del alquiler explicada", "La subida del ALQUILER")["opening_reads_title"]


def test_opening_title_window_is_limited_to_the_start():
    late = " ".join(["relleno"] * 80) + " Ceuta entradas nadie asume responsabilidades Interior"
    assert opening_reads_title(late, TITLE)["opening_reads_title"] is False


@pytest.mark.parametrize("text, label_list", [
    ("CEUTA - 93.000 - INVESTIGACIÓN", True),
    ("VIVIENDA | ALQUILER", True),
    ("93.000 Y NADIE DIMITE", False),
    ("¿QUIÉN PAGA ESTO?", False),
])
def test_thumbnail_label_lists_are_flagged(text, label_list):
    assert thumbnail_diagnostics(text)["thumbnail_label_list"] is label_list


def test_thumbnail_rejects_glyphs_the_font_cannot_draw():
    found = thumbnail_diagnostics("CEUTA · 93.000 ✓")
    assert found["thumbnail_unsupported_characters"] == ["·", "✓"]
    assert thumbnail_diagnostics("¡TE SUBEN 40 €!")["thumbnail_unsupported_characters"] == []


def test_hashtags_are_single_tokens():
    assert normalize_hashtag("precio de la vivienda") == "#PrecioDeLaVivienda"
    assert normalize_hashtag("#España") == "#España"
    assert normalize_hashtag("   ") == ""


def test_uploader_footer_uses_selected_hashtags_not_every_tag():
    line = YoutubeMediaUploader.hashtag_line("Resumen. #España ya aparece.",
                                             ["#España", "precio de la vivienda", "NewSphere", "#España"])
    assert line == "\n\n#PrecioDeLaVivienda #NewSphere"
    assert YoutubeMediaUploader.hashtag_line("x", []) == ""


def test_upload_body_does_not_turn_tags_into_hashtags(tmp_path):
    uploader = YoutubeMediaUploader.__new__(YoutubeMediaUploader)
    uploader.channel_description = ""
    video = tmp_path / "video.mp4"
    video.write_bytes(b"mock")
    uploader.validate_short_parameters = lambda *args: None
    uploader.youtube = Mock()
    uploader.youtube.videos.return_value.insert.return_value.execute.return_value = {"id": "vid"}
    uploader.safe_print = lambda *_args: None
    uploader.upload(str(video), "Un título válido", "Descripción.",
                    ["precio de la vivienda", "alquiler"], hashtags=["Vivienda", "NewSphere"])
    body = uploader.youtube.videos.return_value.insert.call_args.kwargs["body"]
    assert body["snippet"]["description"].endswith("#Vivienda #NewSphere")
    assert "#precio" not in body["snippet"]["description"]
    assert body["snippet"]["tags"] == ["precio de la vivienda", "alquiler"]


def _project(tmp_path, script, title=TITLE, thumbnail="93.000 Y NADIE DIMITE"):
    boundaries = tmp_path / "word_boundaries.srt"
    boundaries.write_text("1\n00:00:00,400 --> 00:00:00,900\nBienvenidos\n\n", encoding="utf-8")
    return {"script": script, "aspect_ratio": "16:9", "word_boundaries": str(boundaries),
            "youtube_metadata": {"title": title, "description": "Ceuta: entradas e Interior.",
                                 "tags": ["NewSphere"] * 10, "hashtags": ["#Ceuta", "#España"],
                                 "thumbnail_text": thumbnail}}


def test_blocking_problems_cover_silent_opening_and_label_thumbnail(tmp_path):
    project = _project(tmp_path, "Bienvenidos a NewSphere. Hoy hablamos de la frontera.",
                       thumbnail="CEUTA - 93.000")
    problems = blocking_packaging_problems(project)
    assert any("titular" in p for p in problems)
    assert any("list of labels" in p for p in problems)
    good = _project(tmp_path, "Bienvenidos a NewSphere. " + TITLE + ". Vamos al grano.")
    assert blocking_packaging_problems(good) == []
    diagnostics = packaging_diagnostics(good)
    assert diagnostics["hashtags"] == ["#Ceuta", "#España"] and not diagnostics["hashtags_outside_2_3"]


def test_stale_rendered_headline_requires_a_new_render(tmp_path):
    project = _project(tmp_path, "Bienvenidos a NewSphere. " + TITLE + ".")
    project.update(video="video.mp4", rendered_headline="Un título anterior")
    assert any("render the video again" in p for p in blocking_packaging_problems(project))


def test_opening_headline_card_is_timed_to_the_narration(tmp_path):
    project = _project(tmp_path, "x")
    cue = opening_headline(project, 200.0, [])
    assert cue["start"] == pytest.approx(0.4) and cue["end"] == pytest.approx(8.4)
    clipped = opening_headline(project, 200.0, [{"start": 5.0, "end": 8.0}])
    assert clipped["end"] == pytest.approx(4.9)
    with pytest.raises(ValueError, match="opening headline"):
        opening_headline(project, 200.0, [{"start": 1.0, "end": 4.0}])
    assert opening_headline(dict(project, aspect_ratio="9:16"), 50.0, []) is None
    document = ass_document([cue])
    assert "Style: Headline" in document and "NEWSPHERE\\N" in document
    assert wrap_headline(TITLE) == ["Ceuta: 93.000 entradas y nadie asume", "responsabilidades en Interior"]


def test_brief_accepts_working_title_and_stance_and_script_diagnostics_use_it():
    from scripts.editorial_quality import script_diagnostics
    from scripts.studio_mcp import VideoNewsStudio
    from tests.test_conversational_editorial_workflow import brief

    valid = dict(brief(), working_title=TITLE,
                 editorial_stance="Opinión: el balance oficial esquiva quién responde.")
    VideoNewsStudio._validate_editorial_brief(valid)
    with pytest.raises(ValueError, match="working_title"):
        VideoNewsStudio._validate_editorial_brief(dict(valid, working_title=" "))
    project = {"script": "Bienvenidos a NewSphere. " + TITLE, "narration": [],
               "editorial_brief": {"working_title": TITLE}}
    found = script_diagnostics(project)
    assert found["opening_reads_title"] is True and found["headline_checked"] == TITLE


def test_published_project_attaches_captions_or_reports_missing_scope(tmp_path, monkeypatch):
    from scripts import youtube_captions
    from scripts.studio_mcp import StudioError, VideoNewsStudio

    studio = VideoNewsStudio(tmp_path / "studio")
    project = studio.create_project("Captions for a published story")
    folder = studio._dir(project["id"])
    boundaries = folder / "word_boundaries.srt"
    boundaries.write_text("".join(
        f"{i + 1}\n00:00:{i:02d},000 --> 00:00:{i:02d},800\npalabra{i}\n\n" for i in range(30)),
        encoding="utf-8")
    state = studio._read(project["id"])
    state.update(status="published", video_id="abcdefghijk", word_boundaries=str(boundaries),
                 youtube_verified_channel_id=youtube_captions.CHANNEL_ID,
                 youtube_metadata={"title": "Un título", "language": "es"})
    studio._save(state)
    monkeypatch.setattr(studio, "_config", lambda: {"youtube": {
        "captions_token_file": str(tmp_path / "none.json"), "token_file": str(tmp_path / "none2.json")}})
    with pytest.raises(StudioError, match="no captions token"):
        studio.upload_youtube_captions(project["id"])
    assert studio._read(project["id"])["youtube_captions"]["captions_status"] == "not_authorized"

    calls = {}

    def fake_sync(youtube, project_state, apply=False, subtitles=None):
        calls.update(apply=apply, subtitles=Path(subtitles))
        return {"caption_id": "cap-1", "sha256": "abc"}

    monkeypatch.setattr(youtube_captions, "captions_client", lambda _tokens: object())
    monkeypatch.setattr(youtube_captions, "sync_captions", fake_sync)
    result = studio.upload_youtube_captions(project["id"])
    assert result["captions_status"] == "set" and calls["apply"] is True
    cues = youtube_captions.SRTProcessor(str(calls["subtitles"])).parse_srt()
    assert calls["subtitles"].name == youtube_captions.CAPTION_FILE
    assert 1 < len(cues) < 30 and all(len(cue["text"].split()) <= 12 for cue in cues)


from scripts.youtube_captions import captions_client as _real_captions_client  # noqa: E402


def test_captions_client_explains_owner_authorization_without_opening_a_browser(tmp_path):
    from scripts.youtube_captions import CaptionsNotAuthorized

    upload_only = tmp_path / "token.json"
    upload_only.write_text(json.dumps({"scopes": ["https://www.googleapis.com/auth/youtube.upload"]}),
                           encoding="utf-8")
    with pytest.raises(CaptionsNotAuthorized, match="--authorize"):
        _real_captions_client([tmp_path / "missing.json", upload_only])


def test_early_cta_is_flagged_for_long_and_short_scripts():
    from scripts.editorial_quality import early_cta
    from scripts.editorial_overlays import words

    body = "Dato contrastado sobre la noticia con fuentes y consecuencias claras. " * 40
    early = words("Bienvenidos a NewSphere. Dale a like y suscríbete. " + body)
    late = words("Bienvenidos a NewSphere. " + body + "Si te ha servido, suscríbete.")
    assert early_cta(early, "long") is True
    assert early_cta(late, "long") is False
    short_body = "Dato con fuente y consecuencia. " * 20
    assert early_cta(words("Suscríbete. " + short_body), "short") is True
    assert early_cta(words(short_body + "Suscríbete."), "short") is False


def test_long_gate_blocks_an_early_subscribe_request():
    from scripts.packaging_quality import blocking_packaging_problems

    title = "Feijóo prometió bajar el IRPF: ahora dice que depende de la caja"
    body = "Dato contrastado sobre la promesa fiscal y sus consecuencias. " * 40
    project = {"script": f"Bienvenidos a NewSphere. {title}. Suscríbete y activa la campana. " + body,
               "format": "long", "youtube_metadata": {"title": title, "thumbnail_text": "PROMETIÓ Y CALLA"}}
    assert any("first two minutes" in p for p in blocking_packaging_problems(project))
    project["script"] = f"Bienvenidos a NewSphere. {title}. " + body + "Suscríbete si te ha servido."
    assert blocking_packaging_problems(project) == []


def test_short_gate_requires_the_title_hook_first():
    from scripts.packaging_quality import blocking_short_problems

    title = "Interior sabía lo de Ceuta y no movió un dedo"
    body = "La jueza tiene correos que lo muestran y la declaración llega el dieciocho. " * 8
    good = {"format": "short", "youtube_metadata": {"title": title},
            "script": "Interior sabía lo de Ceuta y no movió un dedo. " + body + "¿Dimisión o no? Síguenos."}
    assert blocking_short_problems(good) == []
    buried = dict(good, script=body + "Interior sabía lo de Ceuta y no movió un dedo.")
    assert any("first sentence" in p for p in blocking_short_problems(buried))


def test_ranking_puts_attention_ahead_of_household_desk():
    from scripts.editorial_quality import RUBRIC, rank_candidates

    base = dict(repeats_event=False, exception_reason="", source_urls=["https://example.com/a"])
    stats = dict(base, title="Paro de noviembre", topic="empleo",
                 ratings={**{k: 2 for k in RUBRIC}, "audience_fit": 0})
    clash = dict(base, title="Dimisión en Interior", topic="política", source_urls=["https://example.com/b"],
                 ratings={**{k: 2 for k in RUBRIC}, "novelty": 1, "audience_fit": 2})
    assert [c["title"] for c in rank_candidates([stats, clash], set())["eligible"]] == [
        "Dimisión en Interior", "Paro de noviembre"]
