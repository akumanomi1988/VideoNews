"""Plan or explicitly upload the local SRT for an owned, published project."""
import argparse
import hashlib
import json
from pathlib import Path

from scripts.MediaManagers.SRT_Processor import SRTProcessor
from scripts.youtube_performance import CHANNEL_ID

CAPTIONS_SCOPE = 'https://www.googleapis.com/auth/youtube.force-ssl'


def sync_captions(youtube, project, apply=False):
    if project.get('status') != 'published' or project.get('youtube_verified_channel_id') != CHANNEL_ID:
        raise ValueError('A locally verified NewSphere publication is required')
    video_id = project['video_id']
    videos = youtube.videos().list(part='snippet', id=video_id).execute().get('items', [])
    if len(videos) != 1 or videos[0]['snippet']['channelId'] != CHANNEL_ID:
        raise ValueError('Video ownership does not match NewSphere')
    subtitles = Path(project['subtitles'])
    entries = SRTProcessor(str(subtitles)).parse_srt()
    if (not entries or any(cue['end'] <= cue['start'] for cue in entries)
            or any(a['end'] > b['start'] for a, b in zip(entries, entries[1:]))):
        raise ValueError('A valid, monotonic SRT track is required')
    language = project['youtube_metadata']['language']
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project_file', type=Path)
    parser.add_argument('token_file', type=Path)
    parser.add_argument('--apply-to-video', metavar='AUTHORIZED_VIDEO_ID')
    args = parser.parse_args()
    project = json.loads(args.project_file.read_text(encoding='utf-8'))
    if args.apply_to_video and args.apply_to_video != project.get('video_id'):
        parser.error('The authorized video ID must match this project')
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials.from_authorized_user_file(str(args.token_file))
    if not credentials.has_scopes([CAPTIONS_SCOPE]):
        parser.error('An existing token with the captions scope is required')
    youtube = build('youtube', 'v3', credentials=credentials, cache_discovery=False)
    print(json.dumps(sync_captions(youtube, project, bool(args.apply_to_video)), ensure_ascii=False))


if __name__ == '__main__':
    main()
