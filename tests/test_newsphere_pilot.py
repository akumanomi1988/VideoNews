import json
from pathlib import Path
import shutil
import subprocess

from PIL import Image
import pytest

from scripts.editorial_overlays import words
from scripts.editorial_quality import minimum_duration_seconds
from scripts.editorial_review import validate_review
from scripts.graphics_engine import GraphicsEngine
from scripts.spoken_spanish import prepare_spoken_text
from scripts.visual_timeline import visual_timeline


@pytest.mark.parametrize('name', ['vivienda', 'resumen', 'hipoteca'])
def test_authored_pilot_has_exact_anchors_and_rubber_hose_only(name):
    specification = json.loads((Path('examples/newssphere-pilots') / f'{name}.json').read_text(encoding='utf-8'))
    scenes = specification['scenes']
    sources = specification['brief']['verified_sources']
    assert specification['brief']['privacy_status'] == 'private'
    illustrations = [scene for scene in scenes if scene['visual_type'] == 'illustration']
    assert illustrations and all(scene['style'] == 'RUBBER_HOSE' for scene in illustrations)
    narration = [{'scene_id': scene['id'], 'text': scene['narration']} for scene in scenes]
    project = {'narration': narration, 'sources': sources,
               'script': ' '.join(segment['text'] for segment in narration)}
    assert validate_review(project, specification['editorial_review'])['script_sha256']
    for graphic in specification['graphics']:
        spoken = words(next(scene['narration'] for scene in scenes if scene['id'] == graphic['scene_id']))
        previous_end = 0
        for phrase in graphic['specification']['cue_phrases']:
            anchor = words(phrase)
            matches = [i for i in range(len(spoken)) if spoken[i:i + len(anchor)] == anchor]
            assert len(matches) == 1, phrase
            assert matches[0] >= previous_end, phrase
            previous_end = matches[0] + len(anchor)


def test_breaking_minimum_preserves_the_historic_default():
    project = {'production_preferences': {'minimum_duration_seconds': 180}}
    assert minimum_duration_seconds(project) == 180
    project['editorial_brief'] = {'format': 'long', 'editorial_format': 'BREAKING_EXPLAINER'}
    assert minimum_duration_seconds(project) == 120


def test_explicit_pronunciations_do_not_cascade_or_replace_inside_words():
    text = 'El INE registró un 3,05 % en septiembre. CINE.'
    replacements = {'INE': 'Instituto Nacional de Estadística', '3,05 %': 'tres coma cero cinco por ciento',
                    'Estadística': 'estadística aplicada'}
    assert prepare_spoken_text(text, replacements) == (
        'El Instituto Nacional de Estadística registró un tres coma cero cinco por ciento en septiembre. CINE.')


def test_visual_timeline_distinguishes_cues_from_camera_motion():
    scene = {'id': 'a', 'narration': 'Sale el primer dato.', 'camera_movement': 'slow_push_in'}
    record = {'id': 'x', 'animation': 'x.mp4', 'provenance': {
        'provider': 'NewSphere GraphicsEngine', 'specification': json.dumps({
            'items': [{'label': 'Dato', 'source_url': 'https://example.org'}], 'cue_seconds': [2.1]})}}
    cue = {'scene_id': 'a', 'start': 3, 'end': 4, 'text': 'Detalle', 'source_url': 'https://example.org'}
    result = visual_timeline({'storyboard': [scene]}, [6], [record], [cue], 6)[0]
    assert result['end'] == 6
    assert [(event['kind'], event['time']) for event in result['events']] == [
        ('primary_asset', 0), ('graphic_reveal', 2.1), ('editorial_callout', 3)]


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='FFmpeg is required')
@pytest.mark.parametrize('kind,animation,aspect', [('statistical_chart', 'bars', '16:9'),
                                                  ('timeline', 'timeline', '9:16')])
def test_motion_strip_reveals_a_real_frame(tmp_path, kind, animation, aspect):
    url = 'https://example.org/statistics'
    items = [{'label': 'Dato oficial', 'source_url': url, 'value': 12}]
    result = GraphicsEngine([url]).render({'kind': kind, 'title': 'Dato', 'items': items,
                                          'animation': animation, 'aspect_ratio': aspect,
                                          'cue_seconds': [0.3], 'duration': 1.7, 'unit': 'viviendas'}, tmp_path)
    colors = []
    for time in ('0.1', '1.5'):
        frame = tmp_path / f'{time}.png'
        subprocess.run(['ffmpeg', '-v', 'error', '-ss', time, '-i', result['animation'],
                        '-frames:v', '1', str(frame)], check=True, timeout=20)
        with Image.open(frame) as picture:
            colors.append(picture.getpixel((int(picture.width * .30), int(picture.height * .45))))
    assert colors[0] != colors[1]
