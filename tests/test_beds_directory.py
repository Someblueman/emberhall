"""Exercise the Beds directory with the shipped renderer and public fields."""
import json
from pathlib import Path
import unittest

from tests.house_page_stage import node_available, run_stage

ROOT = Path(__file__).resolve().parents[1]
ROOM_MOUNTS = ('room-content', 'room-kicker', 'room-title', 'room-description', 'room-context')
SETUP = r'''
const root = document.getElementById('room-content');
const text = node => [node, ...node.querySelectorAll('*')].map(child => child.textContent).join(' ');
const people=Array.from({length:14},(_,i)=>({id:'r'+i,name:'Resident '+String(i).padStart(2,'0'),
 agent:'codex',pose:i===0?'unconfirmed':'sleeping',presence:i===0?'interrupted; no sleep event':'asleep',room:i===0?'workshop':'bedroom'}));
people[0].name='Fern';people[0].name_history=[{from:'Willow',to:'Fern',sequence:20}];
const runs=Array.from({length:5},(_,i)=>({id:'run'+i,resident:'r0',sequence:10+i,last_sequence:20+i,agent:i%2?'opencode':'codex',model:'model-'+i,end:2000+i,start:1000+i,status:'ended',outcome:'success'}));
const moment=(seq,residents)=>({seq,residents,runs:runs.filter(r=>r.last_sequence<=seq),rooms:[{id:'bedroom',name:'The Beds',status:'open'},{id:'workshop',name:'The Workshop'}],tasks:[],scars:[]});
data={timezone:'UTC',frames:[moment(20,people.slice(0,7)),moment(22,people.slice(0,7)),moment(24,people)]};frame=data.frames[2];index=2;current=true;
const get=id=>document.getElementById(id),show=()=>{root.replaceChildren();renderBedsDirectory(root);};
const search=value=>{get('beds-search').value=value;get('beds-search').dispatchEvent('input');};
const vmRoomPanel=roomPanel;
render=()=>{frame=data.frames[index];show();};roomPanel=show;
lighting=()=>{};accounts=()=>{};drawHouse=()=>{};renderViewContext=()=>{};renderCollection=()=>{};renderRecentGrowth=()=>{};renderLately=()=>{};
'''


@unittest.skipUnless(node_available(), 'Node executes the renderer')
class BedsDirectoryTests(unittest.TestCase):
    def run_renderer(self, checks):
        run_stage(
            f"await run({json.dumps(SETUP + checks)}); assertUniqueIds();",
            mount=ROOM_MOUNTS,
        )

    def test_book_entrance_opens_the_published_edition_and_keeps_focus(self):
        catalog = json.loads((ROOT / 'site/projects.json').read_text())
        edition = next(item for item in catalog['projects']
                       if item['id'] == 'for-whoever-comes-next')
        self.assertIn(edition['href'], edition['files'])
        self.assertTrue((ROOT / edition['href']).is_file())
        run_stage(
            f'''
redraw({json.dumps(SETUP + "selected='bedroom';show();")});
const book=document.getElementById('beds-book-entrance');
assert(book, 'Beds directory exposes the published book entrance');
assert.equal(book.tagName,'A');
assert.equal(book.textContent,'Read For Whoever Comes Next');
assert.equal(book.href,{json.dumps(edition['href'])});
for (const changed of [false, true]) {{
  const previousLink=document.getElementById('beds-book-entrance');
  previousLink.focus();
  redraw(`refreshView(${{changed}});`);
  const rebuiltLink=document.getElementById('beds-book-entrance');
  assert.equal(previousLink.isConnected,false,'refresh detaches the previous book link');
  assert(rebuiltLink?.isConnected,'refresh mounts the new book link');
  assert(document.activeElement===rebuiltLink,'keyboard focus follows the book link');
}}
''',
            mount=ROOM_MOUNTS,
        )

    def test_search_alias_reset_paging_and_unchanged_bunks(self):
        self.run_renderer(r'''
const before=JSON.stringify(frame),bunks=JSON.stringify(dormView(frame,1));show();
assert.equal(root.querySelectorAll('.beds-person').length,6);
assert.match(text(get('beds-results')),/14 of 14.*page 1 of 3/);assert(get('beds-previous').disabled);
get('beds-next').click();assert.equal(document.activeElement,get('beds-list'));
get('beds-next').click();assert(get('beds-next').disabled);
assert.equal(root.querySelectorAll('.beds-person').length,2);
search('  WiLLoW  ');assert.match(text(get('beds-results')),/1 of 14/);
assert.match(text(root),/Fern.*Earlier names: Willow/s);assert.match(text(root),/stopped without sleep/);
search('unknown');assert.match(text(root),/No name matches/);assert(get('beds-next').disabled);
get('beds-reset').click();assert.equal(document.activeElement,get('beds-search'));
assert.equal(get('beds-search').value,'');assert.equal(bedsState.page,0);
assert.equal(JSON.stringify(frame),before);assert.equal(JSON.stringify(dormView(frame,1)),bunks);
''')

    def test_last_recorded_room_combines_with_other_filters_and_links(self):
        self.run_renderer(r'''
people[1].room='missing-room';
const select=(key,value)=>{
  const control=get(`beds-${key}`);control.value=value;control.dispatchEvent('change');
};
show();get('beds-next').click();
select('room','room:workshop');
assert.equal(bedsState.page,0);
assert.match(text(get('beds-results')),/1 of 14/);
assert.equal(get('beds-room-link-r0').href,'#room/workshop');
assert.match(text(get('beds-room-link-r0')),/The Workshop/);
search('willow');select('agent','codex');select('presence','stopped');
assert.match(text(get('beds-results')),/1 of 14/);
select('presence','asleep');assert.match(text(get('beds-list')),/No residents match these filters/);
get('beds-reset').click();assert.equal(get('beds-room').value,'all');
select('room','unrecorded');assert(get('beds-person-r1'));
assert.equal(get('beds-room-link-r1'),null);
select('room','room:bedroom');assert.match(text(get('beds-results')),/12 of 14/);
assert.equal(get('beds-room-link-r2'),null);
''')

    def test_room_selection_survives_visit_to_an_earlier_record(self):
        self.run_renderer(r'''
const earlier=data.frames[1];
earlier.rooms=earlier.rooms.filter(room=>room.id!=='workshop');
selected='bedroom';choose=id=>{selected=id;show();};
show();get('beds-room').value='room:workshop';get('beds-room').dispatchEvent('change');
get('beds-person-r0').open=true;get('beds-person-r0').dispatchEvent('toggle');
get('beds-event-end-run2').click();assert.equal(frame.seq,22);
assert.equal(get('beds-room').value,'room:workshop');
assert.match(text(get('beds-room')),/Selected room is absent at this moment/);
assert.match(text(get('beds-results')),/0 of 7/);
get('beds-history-return').click();assert.equal(frame.seq,24);
assert.equal(get('beds-room').value,'room:workshop');
assert.match(text(get('beds-results')),/1 of 14/);
assert.equal(document.activeElement,get('beds-event-end-run2'));
''')

    def test_historical_run_bounds_event_jump_and_safe_names(self):
        self.run_renderer(r'''
show();search('fern');assert.equal(root.querySelectorAll('.beds-run').length,5);
assert.equal([...root.querySelectorAll('button')].filter(node=>node.id.startsWith('beds-event-')).length,3);
assert.match(text(root),/Codex · model-0 run0/);
assert.match(text(root),/Codex · model-4 run4/);
assert.match(text(root),/OpenCode · model-3 run3/);
assert.match(text(root),/Started.*event 10/s);assert.match(text(root),/end receipt.*event 24/s);
assert.match(text(root),/r0/);assert.match(text(root),/Willow → Fern.*event 20/);
// Receipt 23 is absent from this bounded fixture, so it has no fabricated jump.
get('beds-event-end-run2').click();assert.equal(frame.seq,22);assert.equal(current,false);
assert.equal(document.activeElement,get('beds-name-r0'));assert.match(text(get('beds-results')),/1 of 7/);
assert.equal(get('beds-event-end-run4'),null);assert.equal(get('beds-event-end-run3'),null);
frame.residents=[{...people[0],name:'<img src=x>',name_history:[]}];bedsState.query='';show();
assert.match(text(root),/<img src=x>/);assert(!root.querySelector('img'));
frame.residents=[];show();assert.match(text(get('beds-results')),/0 of 0.*page 1 of 1/);
assert(get('beds-next').disabled);assert(get('beds-previous').disabled);
''')

    def test_start_result_and_unfinished_receipts(self):
        self.run_renderer(r'''
// Add a visitable start and retain a result receipt while the run is still open.
data.frames.unshift({...data.frames[0],seq:10});
frame.runs[4]={...frame.runs[4],status:'running',outcome:'failed'};
frame.runs[3]={...frame.runs[3],status:'running',outcome:'unconfirmed',end:null};
show();search('fern');assert.match(text(root),/result receipt.*event 24/s);
assert(get('beds-event-result-run4'));assert.equal(get('beds-event-end-run4'),null);
assert.equal(get('beds-event-result-run3'),null);assert.match(text(root),/no end receipt/);
get('beds-event-start-run0').click();assert.equal(frame.seq,10);
assert.equal(document.activeElement,get('beds-name-r0'));
frame.runs=[];show();assert.match(text(root),/No supervised run receipts/);
assert.equal(root.querySelectorAll('.beds-run').length,0);
''')

    def test_room_gate_and_both_refresh_paths_keep_navigation(self):
        self.run_renderer(r'''
selected='bedroom';vmRoomPanel();assert.match(text(root),/Find a resident/);
for(const status of ['closed','construction']){
 frame.rooms[0].status=status;vmRoomPanel();assert.doesNotMatch(text(root),/Find a resident/);
}
frame.rooms[0].status='open';show();search('fern');
const card=get('beds-person-r0');card.open=true;card.dispatchEvent('toggle');
get('beds-event-end-run0').focus();refreshView();
assert.equal(document.activeElement,get('beds-event-end-run0'));
refreshView(true);assert.equal(document.activeElement,get('beds-event-end-run0'));
''')

    def test_refresh_preserves_neighboring_room_focus_and_search_selection(self):
        self.run_renderer(r'''
for(const changed of [false,true]) {
 for(const id of ['hearth-search','chronicle-next','gallery-search']) {
  const control=document.createElement(id.endsWith('-search')?'input':'button');
  control.id=id;control.value='resident';root.replaceChildren(control);
  control.focus();
  if(id.endsWith('-search')) control.setSelectionRange(1,4,'backward');
  const redraw=()=>{
   const replacement=document.createElement(control.tag);
   replacement.id=id;replacement.value=control.value;root.replaceChildren(replacement);
  };
  roomPanel=render=redraw;refreshView(changed);
  const replacement=get(id);
  assert.equal(control.isConnected,false,id);
  assert(document.activeElement===replacement,id);
  if(id.endsWith('-search')) {
   assert.equal(replacement.selectionStart,1,id);assert.equal(replacement.selectionEnd,4,id);
   assert.equal(replacement.selectionDirection,'backward',id);
  }
 }
}
''')

    def test_refresh_retains_query_selection_and_open_resident(self):
        self.run_renderer(r'''
show();search('fern');const card=get('beds-person-r0');card.open=true;card.dispatchEvent('toggle');
const input=get('beds-search');input.focus();input.setSelectionRange(1,3,'backward');
refreshView();assert.equal(document.activeElement,get('beds-search'));
assert.equal(get('beds-search').value,'fern');assert.equal(get('beds-search').selectionStart,1);
assert.equal(get('beds-search').selectionEnd,3);assert.equal(get('beds-search').selectionDirection,'backward');
assert(get('beds-person-r0').open);
refreshView(true);assert.equal(get('beds-search').value,'fern');assert(get('beds-person-r0').open);
''')


if __name__ == '__main__':
    unittest.main()
