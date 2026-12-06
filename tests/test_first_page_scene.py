"""Cross-language geometry and native composition contract for the dated house."""
import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import shutil
import subprocess
import unittest

from house import first_page_scene as scene

ROOT = Path(__file__).resolve().parents[1]


def record():
    return {'house_id': 'house', 'journal_head': 'journal', 'source_head': 'source', 'frames': [{
        'seq': 10, 'at': 100, 'rooms': [
            {'id': 'hearth', 'name': 'The Hearth', 'floor': 0},
            {'id': 'bedroom', 'name': 'Beds', 'floor': 0},
            {'id': 'workshop', 'name': 'A' * 20 + '🌳' + 'Laboratory', 'floor': 1},
            {'id': 'gallery', 'name': '<Gallery & rooms>', 'floor': 1, 'status': 'closed'},
            {'id': 'empty', 'name': 'Empty', 'floor': -1}],
        'residents': [{'id': f'p{i}', 'name': f'Person {i}', 'room': 'hearth' if i < 30 else 'bedroom',
                       'pose': 'unconfirmed' if i == 0 else 'sleeping' if i % 2 else 'awake'} for i in range(48)],
        'tasks': [{'id': 'job', 'title': 'Build & remember', 'owner': 'p2', 'status': 'claimed', 'until': 200}]}]}


class Links(HTMLParser):
    def __init__(self, body):
        super().__init__(); self.ids = []; self.fragments = []; self.tags = []
        self.feed(body)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs); self.tags.append(tag)
        if 'id' in a: self.ids.append(a['id'])
        if a.get('href', '').startswith('#'): self.fragments.append(a['href'][1:])


class SceneTests(unittest.TestCase):
    def test_composition_links_truth_and_no_mutation(self):
        projection = record(); old = copy.deepcopy(projection)
        body = scene.render(projection, {'projects': []})
        self.assertEqual(projection, old)
        links = Links(body)
        self.assertEqual(len(links.ids), len(set(links.ids)))
        self.assertTrue(set(links.fragments) <= set(links.ids))
        self.assertEqual(links.tags.count('svg'), 3)
        self.assertNotIn('script', links.tags)
        self.assertNotIn('omits the house drawing', body)
        self.assertIn('small figures are symbolic', body)
        self.assertIn('Person 0', body)  # unconfirmed still has a readable directory entry
        self.assertIn('Person 47', body)  # bedroom drawing caps do not hide the directory
        self.assertIn('&lt;Gallery &amp; rooms&gt;', body)
        self.assertIn('id="task/job"', body)
        self.assertIn('Event 10', body)
        self.assertEqual(links.tags.count('circle'), 35)  # 29 Hearth + 6 symbolic Beds
        self.assertEqual(links.tags.count('polygon'), 15)
        self.assertTrue('�…' in body)  # JS truncation splits this emoji; browser uses replacement
        self.assertTrue('A' * 20 + '🌳Laboratory' in body)  # full readable name survives

    def test_pose_is_drawing_only_and_labels_are_escaped(self):
        projection = record()
        projection['frames'][0]['residents'][2]['name'] = '<script>bad</script>'
        projection['frames'][0]['residents'][2]['pose'] = '<img onerror=bad>'
        body = scene.render(projection, {'projects': []})
        self.assertTrue('&lt;script&gt;bad&lt;/script&gt;' in body)
        self.assertFalse('<script>' in body or '<img' in body)
        # Selected scene has no extra public-input fields even if supplied upstream.
        projection['frames'][0]['residents'][2]['private_diagnostic'] = 'PRIVATE-SENTINEL'
        model, drawings = scene.select_scenes(projection, {'projects': []})
        self.assertFalse('PRIVATE-SENTINEL' in json.dumps([model, drawings]))

    def test_invalid_pose_refuses_instead_of_using_unvalidated_text(self):
        projection = record(); projection['frames'][0]['residents'][0]['pose'] = ['awake']
        with self.assertRaises(ValueError): scene.render(projection, {'projects': []})

    def test_empty_house_and_point(self):
        projection = record(); projection['frames'][0]['rooms'] = []
        body = scene.render(projection, {'projects': []})
        self.assertNotIn('<svg', body)
        self.assertNotIn('hall-in-words', body)
        self.assertIn('People without a recorded room', body)
        self.assertEqual(scene.point(0, 0), [470, 140])
        self.assertEqual(scene.point(100, 100, 62), [470, 164])

    def test_ground_floor_reading_in_dated_page(self):
        projection = json.loads((ROOT / 'previews/first-page/record.json').read_text())
        body = scene.render(projection, {'projects': []})
        reading = body.split('<section id="hall-in-words"', 1)[1].split('</section>', 1)[0]
        self.assertIn('Ground floor at event 67339', reading)
        self.assertIn('Threshold &amp; Living: <a href="#room/hearth">Read the room record for The Hearth</a> (open). '
                      'Opens onto: Central Hearth Courtyard. Next in Threshold &amp; Living: The Parlor.', reading)
        self.assertIn('Council &amp; Study: <a href="#room/longtable">Read the room record for The Long Table</a> (open). '
                      'Across the passage: The Counting Room. Next in Council &amp; Study: The Study.', reading)
        self.assertNotIn('<svg', reading)
        self.assertTrue(set(Links(reading).fragments) <= set(Links(body).ids))
        self.assertIn('href="#hall-in-words">Read the ground floor', body)

        frame = projection['frames'][-1]
        frame['rooms'].extend([
            {'id': 'tool:shed', 'name': 'Tool Shed & Store', 'floor': 0, 'status': 'closed'},
            {'id': 'bench', 'name': 'Repair Bench', 'floor': 0},
        ])
        body = scene.render(projection, {'projects': []})
        reading = body.split('<section id="hall-in-words"', 1)[1].split('</section>', 1)[0]
        self.assertIn('Making &amp; Exhibits: <a href="#room/bench">Read the room record for Repair Bench</a> (open). '
                      'Opens onto: Central Hearth Courtyard. Next in Making &amp; Exhibits: The Gallery.', reading)
        self.assertIn('Courtyard Annex: <a href="#room/tool:shed">Read the room record for Tool Shed &amp; Store</a> (closed). '
                      'Across the passage: The Long Table. End of this wing.', reading)
        self.assertTrue(set(Links(reading).fragments) <= set(Links(body).ids))

        frame['rooms'] = [room for room in frame['rooms'] if room['id'] == 'hearth']
        body = scene.render(projection, {'projects': []})
        reading = body.split('<section id="hall-in-words"', 1)[1].split('</section>', 1)[0]
        self.assertIn('Opens onto: Garden path.', reading)
        self.assertNotIn('Hearth Courtyard', reading)

    def test_courtyard_grounds_and_mobile_scroll_in_composed_page(self):
        retained = json.loads((ROOT / 'previews/first-page/record.json').read_text())
        body = scene.render(retained, {'projects': []})
        self.assertEqual(body.count('class="courtyard-plaza"'), 2)
        self.assertEqual(body.count('class="courtyard-walkway"'), 1)
        self.assertEqual(body.count('class="courtyard-garden"'), 1)
        self.assertEqual(body.count('class="courtyard-lantern"'), 1)
        self.assertIn('.recorded-map{overflow-x:auto;overscroll-behavior-x:contain;', body)
        self.assertIn('.recorded-map:focus-visible{outline:', body)
        self.assertIn('@media(max-width:600px){.recorded-map svg{width:960px;max-width:none}}', body)

        single_wing = copy.deepcopy(retained)
        single_wing['frames'][-1]['rooms'] = [
            {'id': 'hearth', 'name': 'The Hearth', 'floor': 0},
            {'id': 'bedroom', 'name': 'Beds', 'floor': 0},
            {'id': 'upper', 'name': 'Upper Room', 'floor': 1},
        ]
        single_wing['frames'][-1]['residents'] = []
        single_body = scene.render(single_wing, {'projects': []})
        for floor in (0, 1):
            self.assertIn(
                f'<h2 id="floor-{floor}-drawing">Floor {floor}</h2>'
                f'<div class="recorded-map" role="region" aria-labelledby="floor-{floor}-drawing" tabindex="0">',
                single_body,
            )
        for cls in ('courtyard-plaza', 'courtyard-walkway', 'courtyard-garden', 'courtyard-lantern'):
            self.assertNotIn(cls, single_body)

    def test_composed_size_budget_includes_drawing(self):
        from unittest.mock import patch
        with patch.object(scene, 'MAX_HTML_BYTES', 100):
            with self.assertRaisesRegex(ValueError, 'Composed'): scene.render(record(), {'projects': []})

    @unittest.skipUnless(shutil.which('node'), 'Node is needed only as independent parity oracle')
    def test_actual_shared_javascript_parity(self):
        def courtyard_elements(html_text):
            class Collector(HTMLParser):
                def __init__(self):
                    super().__init__()
                    self.items = []

                def handle_starttag(self, tag, attrs):
                    attr_map = dict(attrs)
                    cls = attr_map.get('class', '')
                    if cls.startswith('courtyard-'):
                        self.items.append((tag, sorted(attr_map.items())))

            collector = Collector()
            collector.feed(html_text)
            return collector.items

        cases = [record()]
        retained = json.loads((ROOT / 'previews/first-page/record.json').read_text())
        cases.append(retained)
        nineteen = copy.deepcopy(retained)
        existing = {room['id'] for room in nineteen['frames'][-1]['rooms']}
        for room_id, name in (
            ('library', 'The Library'),
            ('toolshed', 'The Tool Shed'),
            ('bench', 'The Repair Bench'),
            ('charter', 'The Charter Room'),
        ):
            if room_id not in existing:
                nineteen['frames'][-1]['rooms'].append({'id': room_id, 'name': name, 'floor': 0})
        cases.append(nineteen)
        for count in (0, 1, 2, 3, 4, 5):
            p = record(); p['frames'][0]['rooms'] = p['frames'][0]['rooms'][:count]
            # include an odd room pair and a surrogate split at the exact label cut
            if p['frames'][0]['rooms']: p['frames'][0]['rooms'][0]['name'] = 'A' * 20 + '🌳' + 'B'
            cases.append(p)
        for projection in cases:
            with self.subTest(rooms=len(projection['frames'][-1]['rooms'])):
                model, actual = scene.select_scenes(projection, {'projects': []})
                floors = sorted({r['floor'] for r in model['rooms']})
                js = r'''const fs=require('fs');const {render,scene}=require('./scripts/first_page_preview.js');
const p=JSON.parse(fs.readFileSync(0,'utf8'));const f=p.frames.at(-1);
const floors=[...new Set(f.rooms.map(r=>r.floor??0))].sort((a,b)=>a-b);
const simple=s=>({totalDepth:s.totalDepth,span:s.span,bounds:s.bounds,courtyard:s.courtyard,
layouts:s.layouts.map(i=>({room:i.room.id,members:i.members.map(p=>p.id),depth:i.depth,label:i.label,col:i.col,x:i.x,y:i.y,wing:i.wing,wingName:i.wingName,facing:i.facing,opensToCourtyard:i.opensToCourtyard}))});
process.stdout.write(JSON.stringify({scenes:floors.map(l=>simple(scene(f,l))),html:render(p,{projects:[]})}));'''
                result = subprocess.run(['node', '-e', js], input=json.dumps(projection), text=True,
                                        capture_output=True, cwd=ROOT, check=True)
                js_out = json.loads(result.stdout)
                expected = js_out['scenes']
                normalized = [{'totalDepth': s['totalDepth'], 'span': s['span'], 'bounds': s['bounds'],
                               'courtyard': s['courtyard'],
                               'layouts': [dict(room=i['room']['id'], members=[p['id'] for p in i['members']],
                                                **{k: i[k] for k in ('depth','label','col','x','y','wing','wingName','facing','opensToCourtyard')}) for i in s['layouts']]}
                              for s in actual]
                self.assertEqual(normalized, expected)
                self.assertEqual(len(actual), len(floors))
                py_html = scene.render(projection, {'projects': []})
                self.assertEqual(courtyard_elements(py_html), courtyard_elements(js_out['html']))
