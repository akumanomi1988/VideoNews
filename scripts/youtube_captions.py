"""Build, plan and upload the Spanish caption track of a published NewSphere video.

captions.insert needs the ``youtube.force-ssl`` scope, which the upload token
does not carry. The owner grants it once, in a separate token, with::

    .\\.venv\\Scripts\\python.exe -m scripts.youtube_captions --authorize

Studio then attaches captions automatically after ``publish_youtube`` and
exposes ``upload_youtube_captions`` to retry or backfill a published project.
"""
import argparse
import hashlib
import json
import shutil
from pathlib import Path

from scripts.MediaManagers.SRT_Processor import SRTProcessor
from scripts.youtube_performance import CHANNEL_ID

CAPTIONS_SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'
# Granted together so the same owner consent also enables channel analytics.
EXTENDED_SCOPES = [CAPTIONS_SCOPE, 'https://www.googleapis.com/auth/yt-analytics.readonly']
DEFAULT_CAPTIONS_TOKEN = '.secrets/token_captions.json'
CAPTION_FILE = 'captions_youtube.srt'
AUTHORIZE_COMMAND = r'.\.venv\Scripts\python.exe -m scripts.youtube_captions --authorize'


class CaptionsNotAuthorized(RuntimeError):
    """No local token grants the captions scope; only the owner can add it."""


def build_caption_track(project, folder):
    """Write a reading-friendly caption file from the verified word boundaries.

    The burned-in subtitles use very short cues for the video frame; the YouTube
    track groups up to 12 words (about two caption lines) so it reads naturally
    and gives YouTube complete sentences to index and translate.
    """
    boundaries = Path(project.get('word_boundaries') or '')
    if not boundaries.is_file() or not boundaries.read_text(encoding='utf-8').strip():
        fallback = Path(project.get('subtitles') or '')
        if fallback.is_file():
            return fallback
        raise ValueError('Generate narration with verified word boundaries first')
    target = Path(folder) / CAPTION_FILE
    shutil.copy2(boundaries, target)
    SRTProcessor(str(target), max_words=12, max_duration=5.0, pause_threshold=0.45).process()
    if not target.stat().st_size:
        raise ValueError('Caption track processing produced an empty SRT')
    return target


def sync_captions(youtube, project, apply=False, subtitles=None):
    if project.get('status') != 'published' or project.get('youtube_verified_channel_id') != CHANNEL_ID:
        raise ValueError('A locally verified NewSphere publication is required')
    video_id = project['video_id']
    videos = youtube.videos().list(part='snippet', id=video_id).execute().get('items', [])
    if len(videos) != 1 or videos[0]['snippet']['channelId'] != CHANNEL_ID:
        raise ValueError('Video ownership does not match NewSphere')
    subtitles = Path(subtitles or project['subtitles'])
    entries = SRTProcessor(str(subtitles)).parse_srt()
    if (not entries or any(cue['end'] <= cue['start'] for cue in entries)
            or any(a['end'] > b['start'] for a, b in zip(entries, entries[1:]))):
        raise ValueError('A valid, monotonic SRT track is required')
    language = project['youtube_metadata'].get('language', 'es')
    if language not in ('es', 'es-ES'):
        raise ValueError('Expected Spanish narration and subtitles')
    checksum = hashlib.sha256(subtitles.read_bytes()).hexdigest()
    name = f'NewSphere {checksum[:16]}'

    def lookup():
        tracks = youtube.captions().list(part='snippet', videoId=video_id).execute().get('items', [])
        return [track for track in tracks if track['snippet'].get('language') == language
                and track['snippet'].get('name') == name]

    matches = lookup()
    if len(matches) > 1:
        raise ValueError('Multiple caption tracks match this file. Inspect YouTube Studio.')
    if not matches and not apply:
        return {'state': 'planned', 'video_id': video_id, 'language': language, 'sha256': checksum}
    if not matches:
        from googleapiclient.http import MediaFileUpload

        inserted = youtube.captions().insert(part='snippet', body={'snippet': {
            'videoId': video_id, 'language': language, 'name': name, 'isDraft': False,
        }}, media_body=MediaFileUpload(str(subtitles), mimetype='application/octet-stream')).execute()
        matches = lookup()
        if len(matches) != 1 or matches[0]['id'] != inserted['id']:
            raise RuntimeError('Caption upload requires a read-only reconciliation in YouTube Studio')
    return {'state': 'observed', 'video_id': video_id, 'caption_id': matches[0]['id'],
            'language': language, 'processing': matches[0]['snippet'].get('status'), 'sha256': checksum}


def captions_client(token_files):
    """Return a Data API client from the first token that grants the captions scope.

    Never opens a browser: a missing grant raises CaptionsNotAuthorized so the
    caller can report the owner command instead of blocking an unattended run.
    """
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    for token_file in token_files:
        path = Path(token_file)
        if not path.is_file():
            continue
        data = json.loads(path.read_text(encoding='utf-8'))
        if CAPTIONS_SCOPE not in (data.get('scopes') or []):
            continue
        credentials = Credentials.from_authorized_user_info(data, data['scopes'])
        if not credentials.valid and credentials.refresh_token:
            credentials.refresh(Request())
            path.write_text(credentials.to_json(), encoding='utf-8')
        return build('youtube', 'v3', credentials=credentials, cache_discovery=False)
    raise CaptionsNotAuthorized(
        f'No local YouTube token grants {CAPTIONS_SCOPE}. The owner must run once: {AUTHORIZE_COMMAND}')


def authorize(client_secrets, token_file):
    """Owner-only interactive consent for captions (and analytics) on NewSphere."""
    import webbrowser
    from google_auth_oauthlib.flow import InstalledAppFlow
    from scripts.Uploaders.youtube_uploader import _WindowsDefaultBrowser

    flow = InstalledAppFlow.from_client_secrets_file(str(client_secrets), EXTENDED_SCOPES)
    webbrowser.register('videonews-windows-default', None, _WindowsDefaultBrowser())
    credentials = flow.run_local_server(port=0, open_browser=True, browser='videonews-windows-default')
    token_file = Path(token_file)
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(credentials.to_json(), encoding='utf-8')
    return {'token_file': str(token_file), 'scopes': list(credentials.scopes or [])}


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('project_file', type=Path, nargs='?')
    parser.add_argument('token_file', type=Path, nargs='?', default=Path(DEFAULT_CAPTIONS_TOKEN))
    parser.add_argument('--apply-to-video', metavar='AUTHORIZED_VIDEO_ID')
    parser.add_argument('--authorize', action='store_true',
                        help='Owner consent: store a token with the captions and analytics scopes')
    parser.add_argument('--client-secrets', type=Path, default=Path('.secrets/client_secret.json'))
    args = parser.parse_args()
    if args.authorize:
        print(json.dumps(authorize(args.client_secrets, args.token_file), ensure_ascii=False))
        return
    if not args.project_file:
        parser.error('project_file is required unless --authorize is used')
    project = json.loads(args.project_file.read_text(encoding='utf-8'))
    if args.apply_to_video and args.apply_to_video != project.get('video_id'):
        parser.error('The authorized video ID must match this project')
    try:
        youtube = captions_client([args.token_file])
    except CaptionsNotAuthorized as exc:
        parser.error(str(exc))
    track = build_caption_track(project, args.project_file.parent)
    print(json.dumps(sync_captions(youtube, project, bool(args.apply_to_video), track),
                     ensure_ascii=False))


if __name__ == '__main__':
    main()
