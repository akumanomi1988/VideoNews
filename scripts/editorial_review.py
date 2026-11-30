"""Validate an agent-authored evidence spine against a specific script revision."""
import hashlib

from scripts.editorial_overlays import words


def script_hash(project):
    return hashlib.sha256(project.get('script', '').encode('utf-8')).hexdigest()


def validate_review(project, review):
    fields = {'question', 'answer', 'change', 'why_it_matters', 'caveats', 'beats'}
    if not isinstance(review, dict) or set(review) != fields:
        raise ValueError('Review needs question, answer, change, why_it_matters, caveats and beats')
    for name in fields - {'beats'}:
        if not isinstance(review[name], str) or not review[name].strip() or len(review[name]) > 2000:
            raise ValueError(f'{name} must be a nonempty text field of at most 2000 characters')
    narration = project.get('narration', [])
    beats = review['beats']
    if not narration or not isinstance(beats, list) or len(beats) != len(narration):
        raise ValueError('Review needs one ordered beat for each saved narration segment')
    sources = {source['url'] for source in project.get('sources', [])}
    for beat, segment in zip(beats, narration):
        if (not isinstance(beat, dict) or set(beat) != {'scene_id', 'phrase', 'source_url', 'new_information'}
                or beat['scene_id'] != segment['scene_id'] or not isinstance(beat['source_url'], str)
                or beat['source_url'] not in sources):
            raise ValueError('Beat must match its scene and cite a registered source')
        if any(not isinstance(beat[key], str) or not beat[key].strip() or len(beat[key]) > 500
               for key in ('phrase', 'new_information')):
            raise ValueError('Beat requires an audible anchor and an editorial contribution')
        anchor, spoken = words(beat['phrase']), words(segment['text'])
        if not anchor or sum(spoken[i:i + len(anchor)] == anchor for i in range(len(spoken))) != 1:
            raise ValueError(f'Beat anchor must occur once in {segment["scene_id"]}')
    return {**review, 'script_sha256': script_hash(project), 'author': 'editorial_agent'}
