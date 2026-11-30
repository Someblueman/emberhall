"""Publication reading contract, including adverse input and historical truth."""
import copy
from html.parser import HTMLParser
import unittest
from unittest.mock import patch

from house.first_page import render, select, safe_creation_href


def inputs():
    frame = dict(seq=10, at=100, rooms=[dict(id='hearth', name='Hearth', floor=0)],
                 residents=[dict(id='mica', name='Mica', room='hearth', presence='recorded awake')],
                 tasks=[dict(id='building', title='Old title', plain='Make the house readable',
                             owner='mica', status='claimed', until=100.5)],
                 shelf={'projects': [dict(id='house', title='The First Page', status='active',
                                         owner='mica', milestone='A readable house')]})
    return (dict(house_id='house', journal_head='journal', source_head='source', frames=[frame]),
            dict(projects=[dict(id='loom', title='Loom', category='creation',
                                href='projects/tessera-loom/index.html', summary='A real loom')]))


class Links(HTMLParser):
    def __init__(self, body):
        super().__init__(); self.ids=[]; self.hrefs=[]; self.tags=[]; self.feed(body)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag); a=dict(attrs)
        if 'id' in a: self.ids.append(a['id'])
        if 'href' in a: self.hrefs.append(a['href'])


class FirstPageModelTests(unittest.TestCase):
    def test_native_journeys_and_no_live_dependencies(self):
        p,c=inputs(); body=render(p,c); links=Links(body)
        self.assertEqual(len(links.ids), len(set(links.ids)))
        for href in links.hrefs:
            if href.startswith('#'): self.assertIn(href[1:], links.ids)
        for dest in ('room/hearth','resident/mica','task/building','projects','creations'):
            self.assertIn(dest, links.ids)
        self.assertIn('projects/tessera-loom/index.html', links.hrefs)
        self.assertNotIn('script', links.tags)
        self.assertNotIn('link', links.tags)
        self.assertIn('Make the house readable', body)
        self.assertNotIn('Old title', body)

    def test_last_frame_not_observed_time_controls_expiry_and_presence(self):
        p,c=inputs(); p['observed_at']=99999999
        self.assertFalse(select(p,c)['tasks'][0]['expired'])
        p['frames'].append(copy.deepcopy(p['frames'][0])); p['frames'][-1]['at']=100.5
        self.assertTrue(select(p,c)['tasks'][0]['expired'])
        self.assertEqual(select(p,c)['residents'][0]['presence'], 'recorded awake')
        self.assertIn('1970-01-01T00:01:40.500Z', render(p,c))

    def test_unknown_room_and_holder_never_make_missing_fragments(self):
        p,c=inputs(); p['frames'][0]['residents'][0]['room']='gone'
        p['frames'][0]['tasks'][0]['owner']='departed'
        body=render(p,c); links=Links(body)
        self.assertIn('People without a recorded room', body)
        self.assertIn('resident/mica',links.ids)
        self.assertIn('departed',body)
        self.assertNotIn('#resident/departed',links.hrefs)

    def test_fields_are_selected_without_mutation(self):
        p,c=inputs(); p['private']='secret'; p['frames'][0]['runs']=['private']
        p['frames'][0]['residents'][0]['private']='secret'
        before=copy.deepcopy((p,c)); model=select(p,c)
        self.assertEqual((p,c),before)
        self.assertNotIn('secret',str(model)); self.assertNotIn('private',str(model))
        self.assertEqual(render(p,c),render(p,c))

    def test_hostile_labels_escaped_and_creation_urls_filtered(self):
        p,c=inputs(); attack='<img src=x onerror="alert(1)"> & text'
        p['frames'][0]['residents'][0]['name']=attack
        for href in ('javascript:alert(1)', '//host/x', 'projects/../x', 'projects/%2e%2e/x',
                     'projects/x?go=1', 'projects/x#go', 'projects/x\\y', 'https://host/x'):
            self.assertFalse(safe_creation_href(href))
            c['projects'].append(dict(id='bad'+str(len(c['projects'])), category='creation',href=href))
        body=render(p,c)
        self.assertNotIn('<img',body); self.assertIn('&lt;img',body)
        self.assertNotIn('javascript:',body)

    def test_archives_external_guides_and_done_work_are_not_promoted(self):
        p,c=inputs(); c['projects'][0]['display']='archive'
        p['frames'][0]['tasks'][0]['status']='done'
        self.assertEqual(select(p,c)['creations'],[])
        self.assertEqual(select(p,c)['tasks'],[])
        self.assertIn('No local creations recorded',render(p,c))

    def test_missing_identity_and_ambiguous_frames_fail_closed(self):
        p,c=inputs()
        for field in ('house_id','source_head','journal_head'):
            bad=copy.deepcopy(p); del bad[field]
            with self.assertRaises(ValueError): select(bad,c)
        for value in ([],None,{},[None]):
            bad=copy.deepcopy(p); bad['frames']=value
            with self.assertRaises(ValueError): select(bad,c)

    def test_duplicate_ids_and_unsafe_native_ids_refused(self):
        p,c=inputs(); p['frames'][0]['rooms']*=2
        with self.assertRaises(ValueError): select(p,c)
        for key in ('a b','a/b','a" onclick="x','',None):
            p,c=inputs(); p['frames'][0]['rooms'][0]['id']=key
            with self.assertRaises(ValueError): select(p,c)

    def test_nonfinite_dates_boolean_sequences_and_floors_refused(self):
        for key,value in [('at',float('nan')),('at',float('inf')),('at',True),('at',1e100),('seq',True)]:
            p,c=inputs(); p['frames'][0][key]=value
            with self.assertRaises(ValueError): select(p,c)
        p,c=inputs(); p['frames'][0]['rooms'][0]['floor']=True
        with self.assertRaises(ValueError): select(p,c)

    def test_budgets_refuse_instead_of_silently_losing_people(self):
        p,c=inputs()
        with patch('house.first_page.MAX_ROWS',0):
            with self.assertRaises(ValueError): select(p,c)
        with patch('house.first_page.MAX_HTML_BYTES',100):
            with self.assertRaises(ValueError): render(p,c)
        p['frames'][0]['residents'][0]['name']='x'*201
        with self.assertRaises(ValueError): select(p,c)

    def test_empty_house_and_projects_still_have_usable_native_destinations(self):
        p,c=inputs(); p['frames'][0].update(rooms=[],residents=[],tasks=[],shelf={}); c['projects']=[]
        body=render(p,c)
        self.assertIn('No active projects',body)
        self.assertIn('No held work',body)
        self.assertIn('id="rooms"',body)


if __name__ == '__main__':
    unittest.main()
