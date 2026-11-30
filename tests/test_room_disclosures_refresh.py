"""Open room disclosures survive the actual refresh rebuild (R66).

The "Remembered here" and "old marks kept here" disclosures in a room were
rebuilt closed on every house update, discarding their lazy-built rows and
dropping summary focus to the page body.
"""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class RoomDisclosuresRefreshTests(unittest.TestCase):
    def test_marks_and_remembered_stay_open_with_focus_across_refresh(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.attrs={};this.style={};this.dataset={};this.listeners={};
    this.classList={toggle(){},add(){},contains:()=>false};}
  appendChild(n){this.children.push(n);return n;}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this.attrs[k]=String(v);}
  addEventListener(type,handler){this.listeners[type]=handler;}
  focus(){document.activeElement=this;}
}
const nodes={},all=n=>[n,...n.children.flatMap(all)];
const find=id=>{for(const root of Object.values(nodes)){const hit=all(root).find(n=>n.id===id);if(hit)return hit;}return null;};
const document={activeElement:null,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
  getElementById:id=>find(id)||(nodes[id]||(nodes[id]=new Element('div')))};
const text=n=>[n.textContent,...n.children.map(text)].join(' ');
const context=vm.createContext({assert,document,nodes,text,all});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
frame={seq:8,at:100,rooms:[{id:'door',name:'Door'}],runs:[],tasks:[],
 residents:[{id:'r-old',name:'Old One',room:'door',pose:'unconfirmed',presence:'stopped'}],
 scars:[{id:'run:one',room:'door',title:'First failure',detail:'x',sequence:2,basis:'Receipt'},
        {id:'run:two',room:'door',title:'Second failure',detail:'y',sequence:3,basis:'Receipt'}]};
data={timezone:'Europe/London',frames:[frame],history:{total_frames:8,last_sequence:8,current_only:true}};
selected='door';current=false;
scarTaskStates=()=>new Map();jumpToSequence=()=>{};
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
render=()=>roomPanel();
const content=()=>nodes['room-content'];
const marks=()=>all(content()).find(n=>n.className==='room-marks');
const remembered=()=>all(content()).find(n=>n.className==='remembered-residents');
const summaryOf=d=>d.children.find(n=>n.tag==='summary');
const scarRows=()=>all(marks()).filter(n=>n.className==='scar');
const people=()=>all(remembered()).filter(n=>n.className==='person');
roomPanel();
assert(marks()&&remembered(),'both disclosures render');
assert.equal(scarRows().length,0,'marks rows stay lazy while closed');
marks().open=true;marks().listeners.toggle();
remembered().open=true;remembered().listeners.toggle();
assert.equal(scarRows().length,2);assert.equal(people().length,1);
// Unchanged-record refresh: focus on the marks summary must survive.
summaryOf(marks()).focus();
refreshView(false);
assert.equal(marks().open,true,'marks stay open after room refresh');
assert.equal(remembered().open,true,'remembered stays open after room refresh');
assert.equal(scarRows().length,2,'marks rows rebuilt while restored open');
assert.equal(people().length,1,'remembered rows rebuilt while restored open');
assert.equal(document.activeElement,summaryOf(marks()),'marks summary keeps focus');
// Changed-record refresh: focus on the remembered summary must survive.
summaryOf(remembered()).focus();
refreshView(true);
assert.equal(remembered().open,true,'remembered stays open after record refresh');
assert.equal(marks().open,true,'marks stay open after record refresh');
assert.equal(document.activeElement,summaryOf(remembered()),'remembered summary keeps focus');
// Closing is remembered too.
marks().open=false;marks().listeners.toggle();
refreshView(false);
assert.equal(marks().open,false,'closed marks stay closed');
assert.equal(remembered().open,true,'remembered unaffected by marks closing');
`,context);
'''
        result = subprocess.run(
            ['node', '-e', script, str(Path(__file__).parents[1] / 'site/house.js')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
