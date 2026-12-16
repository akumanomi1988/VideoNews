"""Keep owner publishing consent and audit files outside the real user profile."""
import pytest


@pytest.fixture(autouse=True)
def isolated_owner_publishing_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("VIDEO_PUBLISH_POLICY_DIR", str(tmp_path / "owner-publishing-policy"))


@pytest.fixture(autouse=True)
def no_real_caption_tokens(monkeypatch):
    """Publishing tests must never pick up the owner's real captions token."""
    from scripts import youtube_captions

    def unauthorized(_token_files):
        raise youtube_captions.CaptionsNotAuthorized("test isolation: no captions token")

    monkeypatch.setattr(youtube_captions, "captions_client", unauthorized)
