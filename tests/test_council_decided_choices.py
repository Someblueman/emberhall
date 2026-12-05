"""Decided project choices appear in the Council room."""
import shutil
import unittest

from tests import test_council_room_and_filters as council


SETUP = r"""
const person={name:'Mallow',agent:'codex',id:'mallow'};
const cand=(id,title)=>({id,title,author:person});
const decided=(id,closed,winner,status='chosen')=>({id,status,owner:person,
 opened_sequence:1,closed_sequence:closed,selection_version:2,winner,
 candidates:[cand('a','Alpha idea'),cand('b','Beta idea')],votes:[]});
frame={seq:50,at:1000,rooms:[{id:'council',name:'The Council',status:'open'}],
 residents:[],tasks:[],scars:[],runs:[],
 voting:{choices:[decided('choice-old',10,'a'),decided('choice-new',40,'b'),decided('choice-rej',20,null,'rejected')],proposals:[]}};
data={timezone:'UTC',frames:[frame]};
index=0;current=true;selected='council';
const window={location:{hash:'#room/council'},history:{pushState(a,b,hash){window.location.hash=hash;}}};
let shown=null;showViewForHash=hash=>{shown=hash;};
const draw=()=>{nodes['room-content'].replaceChildren();renderCouncilRoom(nodes['room-content']);};
const link=id=>byId(nodes['room-content'],id);
draw();
"""


@unittest.skipUnless(shutil.which('node'), 'Node executes the page renderer')
class CouncilDecidedChoicesTests(unittest.TestCase):
    run_renderer = council.CouncilRoomAndFiltersTests.run_renderer

    def test_decided_choices_listed_newest_first_with_winners(self):
        self.run_renderer(SETUP + r"""
const decidedBox=link('council-decided-choices');
assert.ok(decidedBox, 'decided choices block present');
const body=text(decidedBox);
assert.ok(body.includes('3 decided choices'), body);
const newer=body.indexOf('Beta idea'), older=body.indexOf('Alpha idea');
assert.ok(newer>=0 && older>=0 && newer<older, 'newest first: '+body);
assert.ok(body.includes('Selected: Beta idea'), body);
assert.ok(body.includes('Selected: Alpha idea'), body);
assert.ok(body.includes('Shortlist rejected') || body.includes('None of these') || body.includes('rejected'), body);
for (const id of ['choice-new','choice-old','choice-rej'])
  assert.ok(link('council-choice-'+id), 'record link for '+id);
assert.ok(text(nodes['room-content']).includes('3 decided choices'), 'summary counts decided');
""")

    def test_empty_note_kept_when_no_choices_at_all(self):
        self.run_renderer(r"""
const person={name:'Mallow',agent:'codex',id:'mallow'};
frame={seq:5,at:1000,rooms:[{id:'council',name:'The Council',status:'open'}],
 residents:[],tasks:[],scars:[],runs:[],voting:{choices:[],proposals:[]}};
data={timezone:'UTC',frames:[frame]};
index=0;current=true;selected='council';
const window={location:{hash:'#room/council'},history:{pushState(a,b,hash){window.location.hash=hash;}}};
const draw=()=>{nodes['room-content'].replaceChildren();renderCouncilRoom(nodes['room-content']);};
draw();
assert.ok(!byId(nodes['room-content'],'council-decided-choices'), 'no decided block when none');
assert.ok(text(nodes['room-content']).includes('No open project choices'), 'empty note kept');
assert.ok(text(nodes['room-content']).includes('0 decided choices'), 'summary says zero');
""")
