"""Exercise actual map and panel rendering across stopped/returning frames."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class PresenceUITests(unittest.TestCase):
    def test_stopped_residents_leave_figures_but_keep_history_and_return(self):
        source = Path(__file__).parents[1] / "site/house.js"
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.attrs={};this.style={};this.open=false;this.listeners={};}
  appendChild(n){this.children.push(n);}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this.attrs[k]=String(v);}
  addEventListener(type,handler){this.listeners[type]=handler;}
}
const nodes={},get=id=>(nodes[id]||(nodes[id]=new Element('div')));
const document={getElementById:get,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
const text=n=>[n.textContent,...n.children.map(text)].join(' ');
const all=n=>[n,...n.children.flatMap(all)];
const context=vm.createContext({assert,document,nodes,text,all});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
const fern={id:'fern',name:'Fern',room:'door',pose:'standing',presence:'recorded awake',agent:'muse'};
const ash={id:'ash',name:'Ash',room:'bedroom',pose:'sleeping',presence:'asleep',agent:'agy'};
frame={seq:1,at:100,rooms:[{id:'door',name:'The Door'},{id:'bedroom',name:'Beds'}],
 residents:[fern,ash],runs:[],tasks:[],scars:[]};selected='door';
data={name:'House',timezone:'Europe/London',frames:[frame]};current=false;
// Compare resident membership while still detecting duplicate figures.
const figures=()=>Array.from(all(nodes.house).filter(n=>n.attrs['data-resident']),n=>n.attrs['data-resident']).sort();
const door=()=>all(nodes.house).find(n=>n.attrs['data-room']==='door');
drawHouse();roomPanel();assert.deepEqual(figures(),['ash','fern']);
assert.match(door().attrs['aria-label'],/1 residents/);
assert.doesNotMatch(text(nodes['room-content']),/Remembered here/);
const prior=JSON.stringify(frame);
fern.pose='unconfirmed';fern.presence='interrupted; no sleep event';frame.seq=2;
frame.scars=[{id:'run:r1',room:'door',title:'Run interrupted',basis:'Supervisor receipt',sequence:2}];
frame.runs=[{id:'r1',resident:'fern',agent:'muse',start:100,sequence:1,status:'ended',outcome:'interrupted',end:101,last_sequence:2}];
drawHouse();roomPanel();assert.deepEqual(figures(),['ash']);
assert.match(door().attrs['aria-label'],/0 residents/);
assert.match(text(door()),/1 historical mark, 0 mended/);
assert.match(text(door()),/not live alerts/);
const marks=all(nodes['room-content']).find(n=>n.tag==='details'&&n.className==='room-marks');
assert.ok(marks);assert.match(text(marks),/1 old mark kept here/);
assert.equal(marks.open,false);
marks.open=true;marks.listeners.toggle();
assert.match(text(marks),/Run interrupted/);assert.match(text(marks),/Supervisor receipt/);
marks.open=false;
assert.equal(marks.open,false); // Receipts remain in a native collapsed disclosure.
const history=all(nodes['room-content']).find(n=>n.tag==='details'&&text(n).includes('Remembered here'));
assert.ok(history);assert.equal(history.open,false);
history.open=true;history.listeners.toggle();
assert.match(text(history),/Fern/);assert.match(text(history),/interrupted; no sleep event/);
assert.match(text(history),/not current occupancy/);
const runHistory=all(history).find(n=>n.tag==='details'&&n.className==='resident-history');
assert.ok(runHistory);assert.equal(runHistory.open,false);
runHistory.open=true;runHistory.listeners.toggle?.();
assert.match(text(runHistory),/r1/);
assert.doesNotMatch(text(history),/Arrived · no later/);
history.open=false;history.listeners.toggle(); // Native disclosure can close again.
const stopped=JSON.stringify(frame);
// A wake restores the same resident, without deleting their past receipt/scar.
fern.pose='standing';fern.presence='recorded awake';frame.seq=3;
drawHouse();roomPanel();assert.deepEqual(figures(),['ash','fern']);
assert.match(text(nodes['room-content']),/Arrived · no later room activity recorded/);
assert.doesNotMatch(text(nodes['room-content']),/Remembered here/);
assert.match(text(door()),/1 historical mark/);
const returnedMarks=all(nodes['room-content']).find(n=>n.className==='room-marks');
returnedMarks.open=true;returnedMarks.listeners.toggle();
assert.match(text(returnedMarks),/Run interrupted/);assert.equal(frame.runs.length,1);
// Scrubbing back restores exactly the earlier display state.
frame=JSON.parse(stopped);drawHouse();roomPanel();assert.deepEqual(figures(),['ash']);
frame=JSON.parse(prior);drawHouse();roomPanel();assert.deepEqual(figures(),['ash','fern']);
assert.doesNotMatch(text(door()),/historical mark/);
assert.doesNotMatch(text(nodes['room-content']),/Run interrupted/);
// A stopped run at the beds is history, not a sleeping or standing bunk occupant.
frame.residents[0].room='bedroom';frame.residents[0].pose='unconfirmed';selected='bedroom';
drawHouse();roomPanel();assert.deepEqual(figures(),['ash']);
assert.equal(dormView(frame,0).members.length,1);
assert.match(text(nodes['room-content']),/Remembered here · 1 stopped resident/);
`,context);
'''
        result = subprocess.run([shutil.which("node"), "-e", script, str(source)],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
