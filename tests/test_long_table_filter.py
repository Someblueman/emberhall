"""Long Table filtering keeps literal text, focus, and historical boundaries."""
import unittest
from tests import test_long_table_room


class LongTableFilterTests(unittest.TestCase):
    run_js = test_long_table_room.LongTableRoomTests.run_js

    def test_search_matches_printed_event_number_in_the_current_frame(self):
        self.run_js(r'''
frame.ambitions=[
 {id:'river',title:'River study',status:'growing',sequence:40},
 {id:'bridge',title:'Bridge study',status:'growing',sequence:4},
 {id:'undated',title:'Undated',status:'growing'},
];
renderLongTableRoom(root);
const search=nodes['long-table-search'];
const titles=()=>all(root).filter(n=>n.tag==='article').map(n=>text(n));
search.value='4';search.listeners.input();
assert.equal(titles().length,1);
assert.match(titles()[0],/Bridge study/);
search.value='River 40';search.listeners.input();
assert.equal(titles().length,1);
assert.match(titles()[0],/recorded at event 40/);
frame={...frame,seq:39};root.replaceChildren();renderLongTableRoom(root);
assert.equal(nodes['long-table-search'].value,'River 40');
assert.equal(titles().length,0);
''')

    def test_searches_all_words_across_fields_without_replacing_controls(self):
        self.run_js(r'''
frame.ambitions=[...ambitions.slice(0,2),
 {id:'resting-river',title:'River study',description:'Measure the current',status:'resting',next_step:'Try a blue vessel.',sequence:50},
 {id:'closed-loop',title:'Closed loop',status:'fulfilled',sequence:60},ambitions[2]];
renderLongTableRoom(root);
const input=nodes['long-table-search'],select=nodes['long-table-standing'];
const articles=()=>all(root).filter(n=>n.tag==='article');
assert.equal(articles().length,4);
input.focus();input.value='  RIVER   blue ';input.listeners.input();
assert.equal(articles().length,1);assert.match(text(articles()[0]),/River study/);
assert.equal(document.activeElement,input);assert.equal(nodes['long-table-search'],input);
assert.match(text(nodes['long-table-match-count']),/Showing 1 of 4 long threads/);
input.value='resting-river';input.listeners.input();assert.equal(articles().length,1);
select.value='growing';select.listeners.change();assert.equal(articles().length,0);
assert.match(text(root),/No long threads match/);
assert(!text(root).includes('Not yet recorded'));
nodes['long-table-clear'].listeners.click();
assert.equal(input.value,'');assert.equal(select.value,'all');
assert.equal(articles().length,4);assert.equal(document.activeElement,input);
select.value='fulfilled';select.listeners.change();assert.equal(articles().length,1);
assert.match(text(articles()[0]),/Closed loop/);
assert.equal(input['id'],all(root).find(n=>n.tag==='label'&&n['for']==='long-table-search')['for']);
assert.equal(nodes['long-table-match-count']['aria-live'],'polite');
''')

    def test_literal_search_unknown_standing_and_rerender_preserve_filters(self):
        self.run_js(r'''
const literal='<img src=x onerror=alert(1)>';
frame.ambitions=[{id:'unsafe-text',title:literal,status:'unrecorded',next_step:'Read twice',sequence:30},...ambitions];
renderLongTableRoom(root);
const input=nodes['long-table-search'];input.value=literal;input.listeners.input();
assert.match(text(root),/Showing 1 of 3 long threads/);
assert(text(root).includes(literal));assert(!all(root).some(n=>['img','script'].includes(n.tag)));
root.replaceChildren();renderLongTableRoom(root);
assert.equal(nodes['long-table-search'].value,literal);
assert.match(text(root),/Showing 1 of 3 long threads/);
frame={...frame,seq:20};root.replaceChildren();renderLongTableRoom(root);
assert.match(text(root),/No ambition has been recorded/);
frame={...frame,seq:100};root.replaceChildren();renderLongTableRoom(root);
assert.equal(nodes['long-table-search'].value,literal);
nodes['long-table-clear'].listeners.click();
assert.match(text(root),/Showing 3 of 3 long threads/);
''')

    def test_history_visit_and_return_keeps_query_and_original_button(self):
        self.run_js(r'''
const table={id:'longtable',status:'open',floor:0},door={id:'door',status:'open'};
frame={...frame,rooms:[door,table],ambitions:ambitions.slice(0,2)};
const origin=frame,earlier={seq:40,rooms:[door],ambitions:[]};
data.frames=[earlier,origin];index=1;current=true;selected='longtable';
render=()=>{frame=data.frames[index]};choose=id=>{selected=id};
document.querySelector=()=>({focus(){},scrollIntoView(){}});
renderLongTableRoom(root);
const input=nodes['long-table-search'];input.value='nested';input.listeners.input();
const button=all(root).find(n=>n.id?.startsWith('long-table-visit-'));
button.listeners.click();assert.equal(frame,earlier);
const returnRoot=new Element('div');renderLongTableHistoryReturn(returnRoot);
nodes['long-table-history-return'].listeners.click();
root.replaceChildren();renderLongTableRoom(root);
assert.equal(frame,origin);assert.equal(nodes['long-table-search'].value,'nested');
assert.match(text(root),/Showing 1 of 2 long threads/);
assert(all(root).some(n=>n.id===button.id));
''')
