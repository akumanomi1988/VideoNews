"""Render an authored pilot locally through the same services as Studio MCP."""
import argparse
import json
from pathlib import Path

from scripts.atomic_storage import write_json
from scripts.spoken_spanish import prepare_spoken_text
from scripts.studio_mcp import VideoNewsStudio


def chapter_description(description, chapters, timeline):
    if not chapters:
        return description
    starts = {scene['scene_id']: int(scene['start']) for scene in timeline}
    markers = [(starts[chapter['scene_id']], chapter['title']) for chapter in chapters]
    if (len(markers) < 3 or markers[0][0] != 0
            or any(b[0] - a[0] < 10 for a, b in zip(markers, markers[1:]))
            or timeline[-1]['end'] - markers[-1][0] < 10):
        raise ValueError('Chapters require at least three ordered markers ten seconds apart, starting at zero')
    lines = [f'{at // 60:02d}:{at % 60:02d} {title}' for at, title in markers]
    paragraphs = description.split('\n\n')
    paragraphs.insert(2, 'Capítulos\n' + '\n'.join(lines))
    return '\n\n'.join(paragraphs)


def render(specification, output):
    spec = json.loads(specification.read_text(encoding='utf-8-sig'))
    output.mkdir(parents=True, exist_ok=True)
    studio = VideoNewsStudio()
    checkpoint = output / 'project.json'
    brief = spec['brief']
    if brief['privacy_status'] != 'private':
        raise ValueError('Local pilots require a private editorial brief')
    if checkpoint.is_file():
        project_id = json.loads(checkpoint.read_text(encoding='utf-8'))['id']
    else:
        project_id = studio.create_project(spec['metadata']['title'], video_format='long')['id']
        write_json(checkpoint, {'id': project_id})
    current = studio.get_project(project_id)
    if current['status'] != 'draft':
        raise ValueError('Pilot project must be an unpublished draft')
    if current.get('editorial_brief') != brief:
        saved = studio.save_editorial_brief(project_id, brief)
        if saved['editorial_brief']['approval_status'] != brief['approval_status']:
            studio.save_editorial_brief(project_id, brief)

    pronunciations = spec.get('pronunciations', {})
    scenes = [dict(scene, narration=prepare_spoken_text(scene['narration'], pronunciations))
              for scene in spec['scenes']]
    narration = [{'scene_id': scene['id'], 'text': scene['narration']} for scene in scenes]
    current = studio.get_project(project_id)
    if current.get('narration') != narration:
        studio.save_script(project_id, narration)
    stored_scenes = studio.get_project(project_id).get('storyboard', [])
    if len(stored_scenes) != len(scenes) or any(
        any(stored.get(key) != value for key, value in authored.items())
        for stored, authored in zip(stored_scenes, scenes)
    ):
        studio.save_storyboard(project_id, scenes)
    if spec.get('editorial_review'):
        from scripts.editorial_review import validate_review

        current = studio.get_project(project_id)
        evidence = validate_review(current, spec['editorial_review'])
        if current.get('editorial_review') != evidence:
            studio.save_editorial_review(project_id, spec['editorial_review'])
    if not studio.get_project(project_id).get('voice'):
        print(f'{project_id} · narration', flush=True)
        studio.generate_voice(project_id, provider='kokoro', voice='em_alex', speed=1.0)
    if not studio.get_project(project_id).get('subtitles'):
        studio.generate_subtitles(project_id, max_words=7)

    for graphic in spec['graphics']:
        print(f'{project_id} · graphic {graphic["scene_id"]}', flush=True)
        studio.generate_graphic(project_id, graphic['scene_id'], graphic['specification'])
    if spec.get('generate_illustrations'):
        studio.generate_images(project_id, style='RUBBER_HOSE')
    current_video = studio.get_project(project_id).get('video')
    if not current_video or not Path(current_video).is_file():
        print(f'{project_id} · render', flush=True)
        studio.render_video(project_id)
    else:
        studio.rebuild_visual_timeline(project_id)
    project = studio.get_project(project_id)
    metadata = dict(spec['metadata'])
    metadata['description'] = chapter_description(
        metadata['description'], spec.get('chapters'), project['visual_timeline'])
    saved_metadata = project.get('youtube_metadata', {})
    if not all(saved_metadata.get(key) == value for key, value in metadata.items()):
        project = studio.save_youtube_metadata(project_id, metadata)
    if not project['youtube_metadata'].get('thumbnail_path'):
        studio.create_thumbnail(project_id)
    if spec.get('continuation'):
        studio.plan_end_screen(project_id, **spec['continuation'])
    report = studio.review_video(project_id)
    project = studio.get_project(project_id)
    write_json(output / 'review.json', report)
    write_json(output / 'timeline.json', project['visual_timeline'])
    print(json.dumps({'id': project_id, 'video': project['video'], 'issues': report['issues']},
                     ensure_ascii=False), flush=True)
    if report['issues']:
        raise SystemExit(2)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('specification', type=Path)
    parser.add_argument('output', type=Path)
    arguments = parser.parse_args()
    render(arguments.specification, arguments.output)
