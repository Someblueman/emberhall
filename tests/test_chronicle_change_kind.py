"""Chronicle kinds compose with its reader and remain bounded to the viewed frame."""
import unittest
from tests import test_chronicle_room_reader as reader


@unittest.skipUnless(reader.shutil.which("node"), "Node executes the page renderer")
class ChronicleChangeKindTests(unittest.TestCase):
    run_js = reader.ChronicleRoomReaderTests.run_js
    def test_kind_room_search_order_and_page_compose(self):
        self.run_js(r'''
draw();get('chronicle-next').listeners.click();assert.equal(chronicleState.page,1);
change('chronicle-kind','room-open');
assert.equal(chronicleState.page,0);assert.match(text(root),/4 of 7 recorded changes/);
assert.equal(all(root).filter(n=>n.tag==='article').length,4);
assert(all(root).filter(n=>n.tag==='h4').every(n=>n.textContent.startsWith('Room opened')));
change('chronicle-room','study');assert.match(text(root),/3 of 7 recorded changes/);
change('chronicle-order','oldest');assert.equal(all(root).find(n=>n.tag==='h4').textContent,'Room opened · Room 3');
get('chronicle-search').value='Room 7';get('chronicle-search').listeners.input();
assert.match(text(root),/1 of 7 recorded changes/);
get('chronicle-clear').listeners.click();assert.match(text(root),/3 of 7 recorded changes/);
assert.equal(get('chronicle-kind').value,'room-open');
for(const kind of ['room-plan','room-close','room-repurpose']){
 change('chronicle-kind',kind);assert.match(text(root),/1 of 7 recorded changes/);
}
change('chronicle-room','archive');assert.match(text(root),/0 of 7 recorded changes/);
assert.match(text(root),/choose All changes/);
change('chronicle-kind','all');assert.match(text(root),/1 of 7 recorded changes/);
assert.equal(JSON.stringify(frame),before);
''')

    def test_kind_refresh_earlier_frame_and_missing_state(self):
        self.run_js(r'''
draw();change('chronicle-kind','room-open');get('chronicle-kind').focus();render=draw;refreshView(true);
assert.equal(get('chronicle-kind').value,'room-open');assert.equal(document.activeElement,get('chronicle-kind'));
frame.seq=2;draw();assert.match(text(root),/0 of 1 recorded changes/);
assert.equal(get('chronicle-kind').value,'room-open');
change('chronicle-kind','room-plan');assert.match(text(root),/1 of 1 recorded changes/);
chronicleState.kind='unknown';draw();assert.equal(get('chronicle-kind').value,'all');
delete chronicleState.kind;draw();assert.equal(get('chronicle-kind').value,'all');
assert.equal(get('chronicle-kind')['aria-describedby'],'chronicle-results');
assert(all(root).some(n=>n.tag==='label'&&n.htmlFor==='chronicle-kind'&&n.textContent==='Kind of change'));
''')

    def test_building_work_return_restores_kind(self):
        self.run_js(r'''
rooms.push({id:'workshop',name:'Workshop',status:'open',floor:1});
rooms[1].history[1].task='build-study';frame.tasks=[{id:'build-study',plain:'Make a place to read.',status:'done'}];
data.frames=[frame];index=0;draw();change('chronicle-kind','room-open');
get('chronicle-work-study-3').listeners.click();assert.equal(chronicleWorkTrail.state.kind,'room-open');
root.replaceChildren();renderChronicleReturn(root);chronicleState.kind='room-close';render=draw;
get('workshop-room-story').listeners.click();assert.equal(get('chronicle-kind').value,'room-open');
assert.equal(document.activeElement.id,'chronicle-work-study-3');assert.match(text(root),/4 of 7 recorded changes/);
''')
