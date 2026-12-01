"""Ensure presets retain the editorial scene instead of substituting generic art."""
from unittest.mock import Mock

import pytest

from scripts.AI.text_to_image import AspectRatio, FluxImageGenerator, StylePreset


@pytest.mark.parametrize("style", [StylePreset.NEWSPHERE_CINEMATIC,
                                  StylePreset.YOUTUBE_THUMBNAIL, StylePreset.RUBBER_HOSE,
                                  StylePreset.NONE])
def test_provider_receives_each_requested_subject_and_orientation(tmp_path, monkeypatch, style, capsys):
    generator = FluxImageGenerator(output_dir=str(tmp_path))
    monkeypatch.setattr(generator, "preflight", lambda: None)
    provider = Mock(return_value="generated.png")
    monkeypatch.setattr(generator, "_generate_with_azure", provider)
    scenes = [("A precision gauge aligned with a panel seam", AspectRatio.LANDSCAPE),
              ("An overhead physical workflow with a missing connection", AspectRatio.SHORTS)]
    for prompt, ratio in scenes:
        assert generator.generate_image(prompt, style, ratio) == "generated.png"
        actual, width, height = provider.call_args.args
        assert actual.startswith(prompt)
        assert (width, height) == ratio.value
    assert provider.call_count == 2
    # Provider diagnostics must not write through host stdout/stderr. In the
    # Windows MCP host, Colorama's wrapper can flush the JSON-RPC stream and
    # fail the job before or after a billable provider request.
    assert capsys.readouterr() == ("", "")


def test_rubber_hose_allows_public_figure_caricature_but_keeps_private_people_anonymous():
    preset = StylePreset.RUBBER_HOSE.value.casefold()
    assert "public figures" in preset
    assert "recognisable editorial caricatures" in preset
    assert "never a photorealistic likeness" in preset
    assert "stay anonymous" in preset
    assert "never real identifiable" not in preset
