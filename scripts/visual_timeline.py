"""Describe the visual events scheduled by the production renderer."""
from collections import defaultdict
import json


def visual_timeline(project, scene_durations, records, callouts, duration):
    scenes = project.get('storyboard', [])
    if not scene_durations or len(scenes) != len(scene_durations) or len(scenes) != len(records):
        return []

    scene_callouts = defaultdict(list)
    for cue in callouts:
        scene_callouts[cue['scene_id']].append(cue)

    result = []
    start = 0.0
    for scene, length, record in zip(scenes, scene_durations, records):
        end = min(duration, start + length)
        provenance = record.get('provenance', {})
        events = [{'kind': 'primary_asset', 'time': round(start, 3)}]
        specification = provenance.get('specification')
        if record.get('animation') and provenance.get('provider') == 'NewSphere GraphicsEngine':
            try:
                spec = json.loads(specification or '{}')
            except (TypeError, ValueError):
                spec = {}
            if not isinstance(spec, dict):
                spec = {}
            for item, cue in zip(spec.get('items', []), spec.get('cue_seconds', [])):
                if 0 <= cue < end - start:
                    events.append({'kind': 'graphic_reveal', 'time': round(start + cue, 3),
                                   'text': item['label'], 'source_url': item['source_url']})
        for cue in scene_callouts[scene['id']]:
            events.append({'kind': 'editorial_callout', 'time': round(cue['start'], 3),
                           'end': round(cue['end'], 3), 'text': cue['text'],
                           'source_url': cue['source_url']})
        result.append({
            'scene_id': scene['id'], 'start': round(start, 3), 'end': round(end, 3),
            'narration': scene['narration'], 'objective': scene.get('visual_concept', ''),
            'visual_type': scene.get('visual_type', 'illustration'),
            'asset_id': record['id'], 'asset_sha256': record.get('sha256'),
            'provenance': {key: provenance[key] for key in ('provider', 'source', 'license')
                           if key in provenance},
            'transition': scene.get('transition', 'crossfade'),
            'animation': record.get('animation_kind') or scene.get('camera_movement', 'static'),
            'subtitle_zone': 'bottom_center', 'validation': 'renderer_scheduled',
            'events': sorted(events, key=lambda event: event['time']),
        })
        start = end
    return result
