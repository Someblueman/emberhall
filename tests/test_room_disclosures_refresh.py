"""Open room disclosures survive the actual refresh rebuild (R66).

The "Remembered here" and "old marks kept here" disclosures in a room were
rebuilt closed on every house update, discarding their lazy-built rows and
dropping summary focus to the page body.
"""
import unittest

from tests.house_page_stage import node_available, run_stage


SCRIPT = r'''
run(`
frame={seq:8,at:100,rooms:[{id:'door',name:'Door'}],runs:[],tasks:[],
 residents:[{id:'r-old',name:'Old One',room:'door',pose:'unconfirmed',presence:'stopped'}],
 scars:[{id:'run:one',room:'door',title:'First failure',detail:'x',sequence:2,basis:'Receipt'},
        {id:'run:two',room:'door',title:'Second failure',detail:'y',sequence:3,basis:'Receipt'}]};
data={timezone:'Europe/London',frames:[frame],history:{total_frames:8,last_sequence:8,current_only:true}};
selected='door';current=false;
scarTaskStates=()=>new Map();jumpToSequence=()=>{};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
`);
const content=()=>document.getElementById('room-content');
const marks=()=>all(content()).find(n=>n.className==='room-marks');
const remembered=()=>all(content()).find(n=>n.className==='remembered-residents');
const summaryOf=d=>d.children.find(n=>n.tagName==='SUMMARY');
const scarRows=()=>all(marks()).filter(n=>n.className==='scar');
const people=()=>all(remembered()).filter(n=>n.className==='person');
redraw('roomPanel();');
assert(marks()&&remembered(),'both disclosures render');
assert.equal(scarRows().length,0,'marks rows stay lazy while closed');
toggle(marks(), true);
toggle(remembered(), true);
assert.equal(scarRows().length,2);assert.equal(people().length,1);
// Unchanged-record refresh: focus on the marks summary must survive.
summaryOf(marks()).focus();
redraw('refreshView(false);');
assert.equal(marks().open,true,'marks stay open after room refresh');
assert.equal(remembered().open,true,'remembered stays open after room refresh');
assert.equal(scarRows().length,2,'marks rows rebuilt while restored open');
assert.equal(people().length,1,'remembered rows rebuilt while restored open');
assert.equal(document.activeElement,summaryOf(marks()),'marks summary keeps focus');
// Changed-record refresh: focus on the remembered summary must survive.
summaryOf(remembered()).focus();
redraw('refreshView(true);');
assert.equal(remembered().open,true,'remembered stays open after record refresh');
assert.equal(marks().open,true,'marks stay open after record refresh');
assert.equal(document.activeElement,summaryOf(remembered()),'remembered summary keeps focus');
// Closing is remembered too.
toggle(marks(), false);
redraw('refreshView(false);');
assert.equal(marks().open,false,'closed marks stay closed');
assert.equal(remembered().open,true,'remembered unaffected by marks closing');
'''


@unittest.skipUnless(node_available(), "Node executes the actual renderer")
class RoomDisclosuresRefreshTests(unittest.TestCase):
    def test_marks_and_remembered_stay_open_with_focus_across_refresh(self):
        run_stage(
            SCRIPT,
            mount=('room-content', 'room-kicker', 'room-title', 'room-description', 'room-context'),
        )
