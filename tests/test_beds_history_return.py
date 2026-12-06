"""Beds receipt trips restore the reader's directory and independent run pages."""
import shutil
import unittest

from tests import test_beds_directory as directory


def write_fixture(destination):
    """Write an offline native-browser trial using the actual room renderer."""
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    source = (root / 'site/house.js').read_text().removesuffix(
        'refresh();\nsetInterval(watch,10000);\n')
    setup = r'''
const fixtureRoot=document.getElementById('fixture');
const person={id:'reader',name:'Willow',name_history:[],agent:'codex',room:'bedroom',pose:'sleeping',presence:'asleep'};
const rooms=[{id:'bedroom',name:'The Beds',status:'open',floor:0}];
const runs=Array.from({length:14},(_,i)=>({id:'stay'+i,resident:'reader',agent:'codex',model:'synthetic',sequence:30+i,last_sequence:50+i,start:1796020000+i,end:1796020100+i,status:'ended',outcome:'success'}));
const origin={seq:63,rooms,residents:[person],runs,tasks:[],scars:[]};
const earlier={...origin,seq:50,runs:runs.slice(0,1)};
data={timezone:'UTC',frames:[earlier,origin]};frame=origin;index=1;current=true;
selected='bedroom';
render=()=>{frame=data.frames[index];fixtureRoot.replaceChildren();renderBedsDirectory(fixtureRoot);};
roomPanel=render;choose=id=>{selected=id;render();};render();
'''
    path = Path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('<!doctype html><html><head><meta name="viewport" '
                    'content="width=device-width,initial-scale=1"><style>' +
                    (root / 'site/house.css').read_text() +
                    'body{padding:20px}main{max-width:850px;margin:auto}</style>'
                    '</head><body><main><h1>Synthetic Beds receipt return</h1>'
                    '<p>Actual room renderer with controlled records; not a live-house visit.</p>'
                    '<div id="fixture"></div></main><script>' + source + setup +
                    '</script></body></html>')


@unittest.skipUnless(shutil.which('node'), 'Node executes the renderer')
class BedsHistoryReturnTests(unittest.TestCase):
    run_renderer = directory.BedsDirectoryTests.run_renderer

    def run_trip(self, checks):
        self.run_renderer(r'''
(async()=>{
const records=Array.from({length:14},(_,i)=>({...runs[0],id:'stay'+i,
 sequence:30+i,last_sequence:50+i,start:3000+i,end:4000+i}));
const earlier={...frame,seq:50,runs:records.slice(0,1)};
const origin={...frame,seq:63,runs:records};
data.frames=[earlier,origin];frame=origin;index=1;
choose=id=>{selected=id;show();};
show();search('willow');
get('beds-person-r0').open=true;get('beds-person-r0').listeners.toggle();
get('beds-runs-older-r0').listeners.click();get('beds-runs-older-r0').listeners.click();
bedsRunPages.set('r1',1);
const saved=JSON.stringify(bedsState),before=JSON.stringify(data);
const visit=()=>get('beds-event-end-stay0').listeners.click();
// DOM dispatch returns a boolean. Let the navigation promise chain settle after a click.
const afterNavigation=()=>new Promise(resolve=>setTimeout(resolve,0));
''' + checks + '\n})()')

    def test_round_trip_restores_search_disclosure_pages_and_receipt_focus(self):
        self.run_trip(r'''
visit();assert.equal(frame.seq,50);assert.equal(current,false);
assert.match(text(get('beds-runs-status-r0')),/1 recorded run.*1–1 shown/);
assert.equal(document.activeElement,get('beds-name-r0'));
assert(get('beds-history-return'));
get('beds-history-return').listeners.click();
assert.equal(frame.seq,63);assert.equal(current,true);
assert.equal(JSON.stringify(bedsState),saved);
assert.equal(bedsRunPages.get('r0'),2);assert.equal(bedsRunPages.get('r1'),1);
assert(get('beds-person-r0').open);
assert.equal(document.activeElement,get('beds-event-end-stay0'));
assert.equal(bedsHistoryTrail,null);assert.equal(JSON.stringify(data),before);
''')

    def test_directory_page_and_filters_survive_a_receipt_trip(self):
        self.run_renderer(r'''
const records=Array.from({length:14},(_,i)=>({...runs[0],resident:'r7',id:'stay'+i,
 sequence:30+i,last_sequence:50+i,start:3000+i,end:4000+i}));
const earlier={...frame,seq:50,runs:records.slice(0,1),residents:people.slice(0,3)};
const origin={...frame,seq:63,runs:records};
data.frames=[earlier,origin];frame=origin;index=1;choose=id=>{selected=id;show();};
show();
for(const [key,value] of [['agent','codex'],['presence','asleep']]){
 get('beds-'+key).value=value;get('beds-'+key).listeners.change();
}
get('beds-next').listeners.click();
get('beds-person-r7').open=true;get('beds-person-r7').listeners.toggle();
get('beds-runs-older-r7').listeners.click();get('beds-runs-older-r7').listeners.click();
const saved=JSON.stringify(bedsState),before=JSON.stringify(data);
get('beds-event-end-stay0').listeners.click();assert.equal(frame.seq,50);
assert.equal(document.activeElement,get('beds-list'));
get('beds-history-return').listeners.click();assert.equal(frame.seq,63);
assert.equal(JSON.stringify(bedsState),saved);assert.equal(bedsState.page,1);
assert(get('beds-person-r7').open);assert.equal(bedsRunPages.get('r7'),2);
assert.equal(document.activeElement,get('beds-event-end-stay0'));
assert.equal(JSON.stringify(data),before);
''')

    def test_nested_visits_and_refresh_keep_the_first_origin(self):
        self.run_trip(r'''
data.frames.unshift({...earlier,seq:30,runs:[records[0]]});index=2;
visit();const trail=bedsHistoryTrail;
refreshView(true);assert(get('beds-history-return'));assert.equal(bedsHistoryTrail,trail);
get('beds-event-start-stay0').listeners.click();assert.equal(frame.seq,30);
assert.equal(bedsHistoryTrail,trail);
get('beds-history-return').listeners.click();
assert.equal(frame.seq,63);assert.equal(JSON.stringify(bedsState),saved);
assert.equal(bedsRunPages.get('r0'),2);
''')

    def test_same_moment_and_failed_jump_create_no_return(self):
        self.run_trip(r'''
get('beds-event-end-stay13');
visitBedsMoment(63,'unused','beds-name-r0');assert.equal(bedsHistoryTrail,null);
jumpToSequence=()=>false;visit();assert.equal(bedsHistoryTrail,null);
assert.equal(JSON.stringify(bedsState),saved);assert.equal(bedsRunPages.get('r0'),2);
''')

    def test_missing_origin_has_no_false_return(self):
        self.run_trip(r'''
visit();data.frames=[earlier];index=0;show();
assert.equal(get('beds-history-return'),null);
assert.match(text(root),/original moment is absent/);
''')

    def test_historical_origin_stays_historical(self):
        self.run_trip(r'''
data.frames.push({...origin,seq:64});current=false;
visit();get('beds-history-return').listeners.click();
assert.equal(frame.seq,63);assert.equal(current,false);
''')

    def test_deferred_history_restores_the_pre_navigation_pages(self):
        self.run_trip(r''' 
const frames=[...data.frames];data.frames=[origin];index=0;
data.history={current_only:true,last_sequence:63,total_frames:2};
let complete;ensureHistory=()=>new Promise(resolve=>{complete=()=>{
 data.frames=frames;delete data.history;resolve(true);
};});
visit();assert.equal(bedsHistoryTrail,null);assert.equal(frame.seq,63);
complete();await afterNavigation();
assert.equal(frame.seq,50);assert(get('beds-history-return'));
get('beds-history-return').listeners.click();
assert.equal(frame.seq,63);assert.equal(bedsRunPages.get('r0'),2);
assert.equal(JSON.stringify(bedsState),saved);
''')

    def test_bounded_return_failure_keeps_the_origin_available(self):
        self.run_trip(r'''
const identity={journal_head:'j',source_head:'s',last_sequence:63,total_frames:2};
publicationIdentity=()=>({...identity});
boundedNavigation={present:{identity},jump:async()=>{
 index=0;frame=earlier;show();return {sequence:50};
}};
visit();await afterNavigation();
const trail=bedsHistoryTrail;boundedNavigation.jump=async()=>null;
get('beds-history-return').listeners.click();
await afterNavigation();
assert.equal(frame.seq,50);assert.equal(bedsHistoryTrail,trail);
assert(get('beds-history-return'));assert.equal(trail.pages.get('r0'),2);
''')

    def test_bounded_success_and_return_restore_after_selection(self):
        self.run_trip(r'''
const identity={journal_head:'j',source_head:'s',last_sequence:63,total_frames:2};
publicationIdentity=()=>({...identity});
boundedNavigation={present:{identity},jump:async seq=>{
 index=seq===50?0:1;frame=data.frames[index];current=seq===63;show();return {sequence:seq};
}};
visit();await afterNavigation();
assert.equal(frame.seq,50);assert(get('beds-history-return'));
get('beds-history-return').listeners.click();
await afterNavigation();
assert.equal(frame.seq,63);assert.equal(JSON.stringify(bedsState),saved);
assert.equal(bedsRunPages.get('r0'),2);assert.equal(bedsRunPages.get('r1'),1);
assert.equal(document.activeElement,get('beds-event-end-stay0'));
assert.equal(bedsHistoryTrail,null);assert.equal(JSON.stringify(data),before);
''')

    def test_bounded_failed_selection_and_new_publication(self):
        self.run_trip(r'''
const identity={journal_head:'j',source_head:'s',last_sequence:63,total_frames:2};
publicationIdentity=()=>({...identity});
boundedNavigation={present:{identity},jump:async()=>null};
visit();await afterNavigation();
assert.equal(bedsHistoryTrail,null);assert.equal(bedsRunPages.get('r0'),2);
boundedNavigation.jump=async()=>{index=0;frame=earlier;show();return {sequence:50};};
visit();
await afterNavigation();
boundedNavigation.present.identity={...identity,journal_head:'new'};show();
assert.equal(get('beds-history-return'),null);
assert.match(text(root),/earlier publication/);
// A fresh trip in the new publication replaces the unusable old trail.
identity.journal_head='new';frame=origin;index=1;bedsRunPages.set('r0',2);show();
visit();
await afterNavigation();
assert.equal(bedsHistoryTrail.identity.journal_head,'new');
assert(get('beds-history-return'));
''')


if __name__ == '__main__':
    unittest.main()
