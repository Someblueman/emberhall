"""Exercise the Chronicle reader against the real page script."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the page renderer")
class ChronicleRoomReaderTests(unittest.TestCase):
    def run_js(self, checks):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.listeners={};this.style={};this.textContent='';}
 appendChild(n){this.children.push(n);return n;} replaceChildren(){this.children=[];}
 setAttribute(k,v){this[k]=v;} addEventListener(k,fn){this.listeners[k]=fn;}
 focus(){document.activeElement=this;} scrollIntoView(){}
 setSelectionRange(start,end,direction){Object.assign(this,{selectionStart:start,selectionEnd:end,selectionDirection:direction});}
 querySelectorAll(s){return all(this).filter(n=>s==='details'&&n.tag==='details');}
}
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' ');
const root=new Element('div'),nodes={};
const get=id=>all(root).find(n=>n.id===id)||nodes[id]||null;
const card=new Element('section');
const document={activeElement:null,createElement:t=>new Element(t),getElementById:get,
 querySelector:s=>s==='.room-card'?card:null};
const ctx=vm.createContext({assert,document,root,all,text,get,card,nodes,Element});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
const event=(sequence,kind='room-open')=>({sequence,kind,at:1000+sequence,name:'Room '+sequence,actor:'r',purpose:'A place for reading',reason:'Build a place to read' });
const rooms=[{id:'chronicle',name:'Chronicle',status:'open'},
 {id:'study',name:'Study',history:[event(2,'room-plan'),event(3),event(5,'room-close'),event(6,'room-repurpose'),event(7),event(8),event(9)]},
 {id:'archive',name:'Archive',history:[event(4)]},{id:'door',name:'Door'}];
frame={seq:8,rooms,residents:[{id:'r',name:'Rowan'}],scars:[],tasks:[],runs:[]};
data={timezone:'UTC',frames:[{seq:2},{seq:3},{seq:8}],commits:[]};
const before=JSON.stringify(frame);
const change=(id,value)=>{get(id).value=value;get(id).listeners.change();};
const draw=()=>{root.replaceChildren();renderChronicleRoom(root);};
let visitedRoom=null,visitedSequence=null;
const chooseRoom=choose;
choose=id=>{visitedRoom=id;};jumpToSequence=(seq,afterJump)=>{visitedSequence=seq;afterJump?.();};
`,ctx);
        vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run(
            [shutil.which("node"), "-e", script, str(Path(__file__).parents[1] / "site/house.js"), checks],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_filters_order_paging_and_event_visits(self):
        self.run_js(r'''
draw();assert.match(text(root),/7 of 7 recorded changes.*1–5 shown.*latest change first/);
assert.equal(all(root).filter(n=>n.tag==='article').length,5);
assert.equal(all(root).find(n=>n.tag==='h4').textContent,'Room opened · Room 8');
assert.equal(get('chronicle-keyboard-checklist').href,'chronicle/index.html#keyboard-checklist');
const previous=get('chronicle-previous'),next=get('chronicle-next');
const pages=all(root).find(n=>n.children.includes(previous));
assert.equal(pages['aria-label'],'Room change pages');
assert.equal(pages['data-room-pager'],'');
assert.match(get('chronicle-entries').className,/\broom-page-results\b/);
assert.equal(previous.disabled,true);
assert.equal(next.disabled,false);
assert.match(text(pages),/Page 1 of 2/);
assert.equal(get('chronicle-reason-study-8')['aria-label'],'Read what was built: Room 8, event 8');
assert.doesNotMatch(text(root),/Room 2|Room 9/);
assert.match(text(root),/no visitable frame/);
next.listeners.click();assert.equal(document.activeElement.id,'chronicle-entries');
assert.match(text(root),/6–7 shown/);assert.equal(next.disabled,true);
assert.match(text(pages),/Page 2 of 2/);
change('chronicle-order','oldest');assert.match(text(root),/1–5 shown.*first change first/);
assert.equal(all(root).find(n=>n.tag==='h4').textContent,'Building began · Room 2');
get('chronicle-visit-study-2').listeners.click();
assert.equal(visitedRoom,'study');assert.equal(visitedSequence,2);assert.equal(document.activeElement,card);
change('chronicle-room','archive');assert.match(text(root),/1 of 7 recorded changes/);
assert.equal(pages.hidden,true);
assert.equal(get('chronicle-next').disabled,true);assert.equal(all(root).filter(n=>n.tag==='article').length,1);
assert.doesNotMatch(text(root),/Room 2|Room 8/);assert.equal(JSON.stringify(frame),before);
change('chronicle-room','door');assert.match(text(root),/No room changes.*No opening date is guessed/);
''')

    def test_open_room_redraws_navigation_only_when_changing_floors(self):
        self.run_js(r'''
choose=chooseRoom;
rooms[1].floor=1;
selectedFloor=0;
draw();
document.querySelectorAll=()=>[];
nodes.overview=new Element('button');
const renderedFloors=[];
const selectionUpdates=[];
render=()=>renderedFloors.push(selectedFloor);
drawHouse=selectionOnly=>selectionUpdates.push(selectionOnly);
roomPanel=dormControls=()=>{};
get('chronicle-open-study-8').listeners.click();
assert.equal(selected,'study');
assert.deepEqual(renderedFloors,[1]);
assert.deepEqual(selectionUpdates,[]);
assert.equal(document.activeElement,card);
get('chronicle-open-study-8').listeners.click();
assert.deepEqual(renderedFloors,[1]);
assert.deepEqual(selectionUpdates,[true]);
''')

    def test_shareable_event_opens_on_initial_load_and_preserves_browsing(self):
        self.run_js(r'''
const snapshot=frame;
const window={location:{hash:'#room/chronicle/event/4'}};
nodes['house-view']=new Element('section');
document.querySelectorAll=()=>[];
render=()=>{selected=linkedRoom();draw();};
frame=null;
showViewForHash(window.location.hash,true);
assert.equal(pendingRoomTarget.chronicleEvent,4);
frame=snapshot;
refreshView(true);
assert.equal(pendingRoomTarget,null);
assert.equal(linkedRoom(),'chronicle');
assert.equal(document.activeElement,get('chronicle-event-4'));
assert.equal(document.activeElement.textContent,'Room opened · Room 4');
assert.equal(all(root).filter(n=>n.tag==='article').length,1);
assert.equal(frame.seq,8);
assert(all(root).some(n=>n.href==='#room/chronicle'&&n.textContent==='See all room changes'));

const navigate=hash=>{window.location.hash=hash;showViewForHash(hash,true);};
navigate('#room/chronicle');
change('chronicle-room','study');
get('chronicle-next').listeners.click();
const link=get('chronicle-link-2');
assert.equal(link.href,'#room/chronicle/event/2');
navigate(link.href);
assert.equal(document.activeElement,get('chronicle-event-2'));
navigate('#room/chronicle');
assert.equal(get('chronicle-room').value,'study');
assert.match(text(root),/6–6 shown/);

rooms.push({id:'workshop',name:'Workshop',status:'open'});
rooms[2].history[0].task='build-archive';
frame.tasks=[{id:'build-archive',title:'Build Archive',status:'done'}];
data.frames=[frame];
navigate('#room/chronicle/event/4');
const follow=get('chronicle-work-archive-4');
assert(follow);
choose=(id,address)=>{window.location.hash=address||`#room/${id}`;};
follow.listeners.click();
root.replaceChildren();renderChronicleReturn(root);
get('workshop-room-story').listeners.click();
assert.equal(window.location.hash,'#room/chronicle/event/4');
assert.equal(document.activeElement,get(follow.id));
assert.equal(get('chronicle-room').value,'study');

navigate('#room/chronicle/event/9');
assert.equal(document.activeElement,get('chronicle-entries'));
assert.match(text(root),/This room change is not recorded at the selected moment/);
assert.equal(all(root).filter(n=>n.tag==='article').length,0);
for(const invalid of ['0','-1','1.2','9007199254740993','4/extra'])
  assert.equal(linkedChronicleEvent('#room/chronicle/event/'+invalid),null);
''')

    def test_enter_brings_search_results_into_view_without_interrupting_composition(self):
        self.run_js(r'''
draw();
const search=get('chronicle-search'),list=get('chronicle-entries');
let scroll;
list.scrollIntoView=options=>{scroll=options.block;};
for(const [query,expected] of [['Rowan',/7 of 7/],['unmatched phrase',/No room changes match/]]) {
  search.focus();search.value=query;search.listeners.input();
  assert.match(text(root),expected);
  for(const keyEvent of [{key:'Escape'},{key:'Enter',isComposing:true},{key:'Enter',keyCode:229}]) {
    search.listeners.keydown({...keyEvent,preventDefault(){assert.fail('Unexpected prevention');}});
    assert.equal(document.activeElement,search);
  }
  let prevented=false;scroll=undefined;
  search.listeners.keydown({key:'Enter',preventDefault(){prevented=true;}});
  assert.equal(prevented,true);
  assert.equal(document.activeElement,list);
  assert.equal(scroll,'start');
}
''')

    def test_opening_shows_elapsed_time_from_its_recorded_construction(self):
        self.run_js(r'''
const history=rooms[1].history;
Object.assign(history[0],{task:'build-study',at:1000});
Object.assign(history[1],{task:'build-study',at:4720});
Object.assign(history[3],{task:'rebuild-study',at:5000});
Object.assign(history[4],{task:'rebuild-study',at:91700});
Object.assign(history[5],{task:'rebuild-study',at:91800});
draw();change('chronicle-kind','room-open');
const row=sequence=>all(root).find(n=>n.tag==='article'&&text(n).includes('Event '+sequence+' '));
assert.match(text(row(3)),/Opened 1 hour, 2 minutes after construction began/);
assert.match(text(row(7)),/Opened 1 day, 5 minutes after construction began/);
assert.doesNotMatch(text(row(8)),/after construction began/);
assert.doesNotMatch(text(row(4)),/after construction began/);
history[3].at=null;
draw();assert.doesNotMatch(text(row(7)),/after construction began/);
history[3].at=92000;
draw();assert.doesNotMatch(text(row(7)),/after construction began/);
history[3].at=91690;
draw();assert.match(text(row(7)),/Opened less than a minute after construction began/);
history[3].task='other-task';
draw();assert.doesNotMatch(text(row(7)),/after construction began/);
history[2].kind='room-repurpose';
Object.assign(history[2],{task:'rebuild-study',at:5000});
draw();assert.doesNotMatch(text(row(7)),/after construction began/);
''')

    def test_room_history_opens_exact_event_in_the_same_moment(self):
        self.run_js(r'''
rooms[2].history.push(event(40));
frame.seq=40;
const window={location:{hash:'#room/archive'}};
nodes['house-view']=new Element('section');
document.querySelectorAll=()=>[];
render=()=>{selected=linkedRoom();draw();};
roomRecord(rooms[2],root);
const link=get('room-reader-chronicle-archive-4');
assert.equal(link.tag,'a');
assert.equal(link.textContent,'Read event 4 in the Chronicle');
assert.equal(link.href,'#room/chronicle/event/4');
Object.assign(chronicleState,{room:'study',kind:'room-close',query:'Build',page:0});
const navigate=hash=>{window.location.hash=hash;showViewForHash(hash,true);};
navigate(link.href);
assert.equal(selected,'chronicle');assert.equal(visitedSequence,null);
assert.equal(frame.seq,40);
assert.equal(all(root).filter(node=>node.tag==='article').length,1);
assert.equal(get('chronicle-event-40'),null);
assert.equal(document.activeElement,get('chronicle-event-4'));
navigate('#room/chronicle');
assert.equal(get('chronicle-search').value,'Build');
assert.equal(get('chronicle-room').value,'study');
assert.equal(get('chronicle-kind').value,'room-close');
change('chronicle-room','archive');change('chronicle-kind','all');
const search=value=>{get('chronicle-search').value=value;get('chronicle-search').listeners.input();};
for(const value of ['4',' EVENT   4 ']){
 search(value);
 assert.match(text(root),/1 of 9 recorded changes/);
 assert(get('chronicle-event-4'));assert.equal(get('chronicle-event-40'),null);
}
frame.seq=8;draw();search('Event 40');assert.match(text(root),/0 of 7 recorded changes/);
root.replaceChildren();roomRecord(rooms[2],root);
assert(!get('room-reader-chronicle-archive-40'));
rooms[0].status='closed';root.replaceChildren();roomRecord(rooms[2],root);
assert(!get('room-reader-chronicle-archive-4'));
''')

    def test_search_uses_viewed_record_and_combines_with_room_filter(self):
        self.run_js(r'''
rooms[1].history[1].reason='A quiet corner for algebra';
rooms[1].history[1].task='build-study';
frame.tasks=[{id:'build-study',plain:'Read proofs together.',status:'done'}];
data.frames.push({seq:99,tasks:[{id:'build-study',plain:'FUTURE SECRET'}]});
const search=value=>{get('chronicle-search').value=value;get('chronicle-search').listeners.input();};
draw();get('chronicle-next').listeners.click();search('ALGEBRA');
assert.equal(chronicleState.page,0);assert.match(text(root),/1 of 7 recorded changes/);
assert.match(text(root),/Room opened · Room 3/);assert.equal(get('chronicle-clear').disabled,false);
search('Read proofs together');assert.match(text(root),/1 of 7 recorded changes/);
search('proofs ROWAN  algebra');assert.match(text(root),/1 of 7 recorded changes/);
assert.match(text(root),/Room opened · Room 3/);
change('chronicle-room','archive');assert.match(text(root),/0 of 7 recorded changes/);
change('chronicle-room','all');
search('algebra 4');assert.match(text(root),/0 of 7 recorded changes/);
search('FUTURE SECRET');assert.match(text(root),/0 of 7 recorded changes/);
assert.match(text(root),/Clear search or choose All rooms/);
search('Rowan');assert.match(text(root),/7 of 7 recorded changes/);
change('chronicle-room','archive');assert.match(text(root),/1 of 7 recorded changes/);
search('<script>');assert.match(text(root),/0 of 7/);assert(!all(root).some(n=>n.tag==='script'));
get('chronicle-clear').listeners.click();assert.equal(document.activeElement.id,'chronicle-search');
assert.equal(get('chronicle-search').value,'');assert.equal(get('chronicle-clear').disabled,true);
assert.equal(get('chronicle-room').value,'archive');assert.match(text(root),/1 of 7 recorded changes/);
change('chronicle-room','all');search('Room');get('chronicle-next').listeners.click();draw();
assert.equal(get('chronicle-search').value,'Room');assert.equal(chronicleState.page,1);
frame.seq=2;draw();search('algebra');assert.match(text(root),/0 of 1 recorded changes/);
''')

    def test_earlier_frames_missing_dates_and_literal_text(self):
        self.run_js(r'''
rooms[1].history.push(event(0),event(-1),event(2.5),event(3,'unknown'));
rooms[1].history[0].name='<img src=x onerror=alert(1)>';
rooms[1].history[0].purpose='<script>not executable</script>';rooms[1].history[0].at=null;
frame.seq=2;draw();assert.match(text(root),/1 of 1 recorded changes/);
assert.match(text(root),/date unrecorded/);assert.match(text(root),/<img src=x/);
assert.match(text(root),/<script>not executable/);assert(!all(root).some(n=>['img','script'].includes(n.tag)));
assert.doesNotMatch(text(root),/Room opened|Room 9/);
change('chronicle-room','study');frame.rooms=[rooms[0],rooms[3]];draw();
assert.equal(get('chronicle-room').value,'all');assert.match(text(root),/0 of 0 recorded changes/);
assert.doesNotMatch(text(root),/Room 9|not executable/);
''')

    def test_building_trail_uses_viewed_tasks_and_returns_to_exact_story(self):
        self.run_js(r'''
rooms.push({id:'workshop',name:'Workshop',status:'open',floor:1});
rooms[1].history[0].task='build-study';rooms[1].history[1].task='absent';
frame.tasks=[{id:'build-study',plain:'Make a place to read.',title:'internal',status:'done'}];
data.frames=[frame,{seq:99,rooms,tasks:[{id:'absent',title:'FUTURE SECRET',status:'done'}]}];
index=0;current=false;const beforeTrail=JSON.stringify(data);draw();
change('chronicle-room','study');change('chronicle-order','oldest');
get('chronicle-search').value='Room';get('chronicle-search').listeners.input();
assert.match(text(root),/Building work: Make a place to read.*Finished/);
assert.doesNotMatch(text(root),/acceptance and delivery unknown/);
assert.match(text(root),/State at this viewed moment/);assert.match(text(root),/details are absent/);
assert.match(text(root),/No building task was recorded/);assert.doesNotMatch(text(root),/FUTURE SECRET/);
const reason=all(root).find(n=>n.tag==='details');reason.open=true;reason.listeners.toggle();
const follow=get('chronicle-work-study-2');follow.listeners.click();
assert.equal(visitedRoom,'workshop');assert.equal(selectedFloor,1);
assert.equal(workshopState.selectedId,'build-study');assert.equal(frame.seq,8);assert.equal(current,false);
assert.equal(chronicleWorkTrail.target,follow.id);
root.replaceChildren();renderChronicleReturn(root);assert(get('workshop-room-story'));
// Following an earlier task handoff must not lose the original story, filter or page.
frame={seq:1,rooms:[]};chronicleState.room='all';chronicleState.page=0;chronicleState.opened.clear();
chronicleWorkTrail.current=true; // A newer publication must not turn the old story into Latest.
render=draw;get('workshop-room-story').listeners.click();
assert.equal(frame.seq,8);assert.equal(index,0);assert.equal(current,false);
assert.equal(visitedRoom,'chronicle');assert.equal(selectedFloor,0);
assert.equal(chronicleState.room,'study');assert.equal(chronicleState.order,'oldest');
assert.equal(chronicleState.query,'Room');
assert.equal(document.activeElement.id,follow.id);assert.equal(JSON.stringify(data),beforeTrail);
assert.equal(all(root).find(n=>n.tag==='details').open,true);
rooms[1].history[5].task='build-study';draw();change('chronicle-room','all');
change('chronicle-order','oldest');get('chronicle-next').listeners.click();
get('chronicle-work-study-8').listeners.click();root.replaceChildren();renderChronicleReturn(root);
get('workshop-room-story').listeners.click();assert.equal(chronicleState.page,1);
assert.equal(document.activeElement.id,'chronicle-work-study-8');
workshopState.selectedId='different';root.replaceChildren();renderChronicleReturn(root);
assert(!get('workshop-room-story'));
workshopState.selectedId='build-study';data.frames=[];renderChronicleReturn(root);
assert.match(text(root),/original moment is absent/);assert(!get('workshop-room-story'));
// Missing/closed Workshop and hostile titles never create links or executable markup.
data.frames=[frame];chronicleState.page=0;rooms.at(-1).status='closed';frame.tasks[0].plain='<script>literal</script>';draw();
assert.match(text(root),/Workshop is not open/);assert(!get('chronicle-work-study-2'));
assert.match(text(root),/<script>literal<\/script>/);assert(!all(root).some(n=>n.tag==='script'));
''')

    def test_pending_reason_toggles_survive_both_refresh_paths(self):
        self.run_js(r'''
selected='chronicle';draw();
render=draw;roomPanel=draw;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
const reason=()=>all(root).find(n=>n.tag==='details');
for(const changed of [true,false]){
 const opening=reason();
 opening.open=true;opening.children[0].focus();
 refreshView(changed);
 assert.equal(reason().open,true,'a pending open survives refresh');
 assert.equal(document.activeElement,reason().children[0]);
 const closing=reason();
 closing.open=false;
 refreshView(changed);
 assert.equal(reason().open,false,'a pending close survives refresh');
 assert.equal(document.activeElement,reason().children[0]);
 opening.isConnected=false;
 opening.listeners.toggle();
 assert.equal(chronicleState.opened.size,0,'a detached toggle cannot reopen a reason');
}
''')

    def test_room_gate_and_refresh_preserve_filters_page_and_focus(self):
        self.run_js(r'''
for(const id of ['room-content','room-kicker','room-title','room-description','room-context']){
 nodes[id]=new Element('div');nodes[id].id=id;
}
// Use the real room gate, then capture the reader root for the refresh test.
selected='chronicle';roomPanel();assert.match(text(nodes['room-content']),/How the house grew/);
for(const status of ['closed','construction']){
 rooms[0].status=status;roomPanel();assert.doesNotMatch(text(nodes['room-content']),/How the house grew/);
}
rooms[0].status='open';draw();get('chronicle-next').listeners.click();get('chronicle-order').focus();
render=draw;refreshView(true);
assert.equal(document.activeElement,get('chronicle-order'));assert.match(text(root),/6–7 shown/);
change('chronicle-room','study');change('chronicle-order','oldest');get('chronicle-room').focus();
const reason=all(root).find(n=>n.tag==='details');reason.open=true;reason.listeners.toggle();
get('chronicle-reason-study-2').focus();refreshView(true);
assert.equal(document.activeElement,get('chronicle-reason-study-2'));
assert.equal(all(root).find(n=>n.tag==='details').open,true);
get('chronicle-room').focus();refreshView(true);assert.equal(document.activeElement,get('chronicle-room'));
assert.equal(get('chronicle-room').value,'study');assert.equal(get('chronicle-order').value,'oldest');
assert.match(text(root),/6 of 7 recorded changes/);
get('chronicle-search').value='Room';get('chronicle-search').listeners.input();
get('chronicle-search').focus();get('chronicle-search').setSelectionRange(1,3,'backward');
refreshView(true);assert.equal(document.activeElement,get('chronicle-search'));
assert.equal(get('chronicle-search').value,'Room');assert.equal(get('chronicle-search').selectionStart,1);
assert.equal(get('chronicle-search').selectionEnd,3);assert.equal(get('chronicle-search').selectionDirection,'backward');
''')

    def test_open_room_links_follow_viewed_room_state_and_keep_refresh_focus(self):
        self.run_js(r'''
rooms[0].history=[event(1)];
rooms[1].floor=1;
rooms[2].status='closed';
rooms.push({id:'loft',name:'<script>Loft</script>',status:'construction',floor:2,history:[event(6,'room-plan')]});
document.querySelectorAll=()=>[];
nodes.overview=new Element('button');
render=drawHouse=roomPanel=dormControls=()=>{};
choose=id=>{visitedRoom=id;chooseRoom(id);};
draw();
// Event 4 is not in data.frames ([2,3,8]), yet Archive is present at the viewed moment.
change('chronicle-room','archive');
const openArchive=get('chronicle-open-archive-4');
assert(openArchive,'entries without a visitable historical frame still offer the room at this moment');
assert.equal(openArchive.textContent,'Visit Archive (closed) →');
assert.equal(openArchive['aria-label'],'Visit Archive at this moment');
assert.match(text(root),/no visitable frame/);
openArchive.listeners.click();
assert.equal(visitedRoom,'archive');assert.equal(visitedSequence,null);assert.equal(selectedFloor,0);
assert.equal(document.activeElement,card);
// Construction room with hostile name renders literal text and switches floor cleanly.
change('chronicle-room','loft');
const openLoft=get('chronicle-open-loft-6');
assert(openLoft);
assert.equal(openLoft.textContent,'Visit <script>Loft</script> (building) →');
assert(!all(root).some(n=>n.tag==='script'));
openLoft.listeners.click();
assert.equal(visitedRoom,'loft');assert.equal(visitedSequence,null);assert.equal(selectedFloor,2);
assert.equal(document.activeElement,card);
// Open room on another floor uses its current name (Study, not Room 8) and opens without jumping history.
change('chronicle-room','study');
const openStudy=get('chronicle-open-study-8');
assert(openStudy);
assert.equal(openStudy.textContent,'Open Study →');
assert.equal(openStudy['aria-label'],'Open Study at this moment');
assert(get('chronicle-visit-study-8'),'historical moment jump remains separate');
openStudy.listeners.click();
assert.equal(visitedRoom,'study');assert.equal(visitedSequence,null);assert.equal(selectedFloor,1);
assert.equal(document.activeElement,card);
// Chronicle Room's own history does not render a redundant self-open button.
change('chronicle-room','chronicle');
assert(!get('chronicle-open-chronicle-1'),'no self-link for Chronicle Room');
// Live refreshes keep keyboard focus on a Chronicle room-open button.
change('chronicle-room','study');
selected='chronicle';render=draw;roomPanel=draw;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
for(const changed of [true,false]){
 get('chronicle-open-study-8').focus();
 refreshView(changed);
 assert.equal(document.activeElement,get('chronicle-open-study-8'));
}
''')


if __name__ == "__main__":
    unittest.main()
