"""Read NewSphere performance with explicit availability and date granularity."""
import argparse
from datetime import datetime, timedelta
from pathlib import Path
import re

from scripts.atomic_storage import write_json

CHANNEL_ID = 'UCXX3S1RI4iahIcbsOl_m3gw'
METRICS = 'views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage'
ANALYTICS_SCOPE = 'https://www.googleapis.com/auth/yt-analytics.readonly'
DATA_SCOPE = 'https://www.googleapis.com/auth/youtube.readonly'


def report_query(analytics, **parameters):
    from googleapiclient.errors import HttpError

    try:
        result = analytics.reports().query(ids='channel==MINE', **parameters).execute()
    except HttpError as error:
        return {'status': 'unavailable', 'http_status': error.resp.status, 'rows': None}
    columns = [header['name'] for header in result.get('columnHeaders', [])]
    rows = [dict(zip(columns, row)) for row in result.get('rows', [])]
    return {'status': 'reported' if rows else 'no_rows', 'rows': rows}


def duration_seconds(value):
    match = re.fullmatch(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', value)
    if not match:
        return None
    return sum(int(number or 0) * scale for number, scale in zip(match.groups(), (3600, 60, 1)))


def collect(data, analytics, video_id, test_traffic):
    owned = data.channels().list(part='id', mine=True).execute().get('items', [])
    videos = data.videos().list(part='snippet,contentDetails,statistics', id=video_id).execute().get('items', [])
    if (len(owned) != 1 or owned[0]['id'] != CHANNEL_ID or len(videos) != 1
            or videos[0]['snippet']['channelId'] != CHANNEL_ID):
        raise ValueError('The authorized channel and the requested video must belong to NewSphere')
    video = videos[0]
    published = datetime.fromisoformat(video['snippet']['publishedAt'].replace('Z', '+00:00'))
    from dateutil.tz import gettz

    reporting_zone = gettz('America/Los_Angeles') or gettz('Pacific Standard Time')
    if reporting_zone is None:
        raise ValueError('The YouTube reporting time zone is unavailable')
    first_day = published.astimezone(reporting_zone).date()
    today = datetime.now(reporting_zone).date()
    windows = {}
    for days in (1, 2, 7):
        end = first_day + timedelta(days=days - 1)
        if end >= today:
            windows[str(days)] = {'status': 'window_open', 'rows': None}
            continue
        windows[str(days)] = report_query(
            analytics, startDate=first_day.isoformat(), endDate=end.isoformat(),
            filters=f'video=={video_id}', metrics=METRICS, dimensions='day', sort='day')
    period = {'startDate': first_day.isoformat(), 'endDate': today.isoformat(),
              'filters': f'video=={video_id}'}
    retention = report_query(analytics, **period, metrics='audienceWatchRatio',
                             dimensions='elapsedVideoTimeRatio', sort='elapsedVideoTimeRatio')
    length = duration_seconds(video['contentDetails'].get('duration', ''))
    if length and length >= 30 and retention['rows']:
        nearest = min(retention['rows'], key=lambda row: abs(row['elapsedVideoTimeRatio'] - 30 / length))
        retention['nearest_30s_bucket'] = dict(nearest, seconds=round(nearest['elapsedVideoTimeRatio'] * length, 2))
    traffic = report_query(analytics, **period, metrics='views,estimatedMinutesWatched',
                           dimensions='insightTrafficSourceType', sort='-views')
    continuation = report_query(analytics, **period,
                                metrics='endScreenElementImpressions,endScreenElementClicks,endScreenElementClickRate')
    return {
        'video_id': video_id, 'published_at': published.isoformat(), 'test_traffic_reported': test_traffic,
        'calendar_windows': windows, 'granularity': 'provider_calendar_days_not_rolling_hours',
        'public_view_counter': video.get('statistics', {}).get('viewCount'),
        'retention': retention, 'traffic': traffic, 'end_screens': continuation,
        'other_metrics': {'thumbnail_impressions': None, 'impression_ctr': None,
                          'unique_viewers': None, 'returning_viewers': None,
                          'status': 'not_queried_by_this_analytics_endpoint'},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video_id')
    parser.add_argument('token_file', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--test-traffic', action='store_true')
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', args.video_id):
        parser.error('Specify a valid YouTube video ID')
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials.from_authorized_user_file(str(args.token_file))
    if not credentials.has_scopes([DATA_SCOPE, ANALYTICS_SCOPE]):
        parser.error('An existing token with YouTube Data and Analytics read scopes is required')
    data = build('youtube', 'v3', credentials=credentials, cache_discovery=False)
    analytics = build('youtubeAnalytics', 'v2', credentials=credentials, cache_discovery=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.output, collect(data, analytics, args.video_id, args.test_traffic))


if __name__ == '__main__':
    main()
