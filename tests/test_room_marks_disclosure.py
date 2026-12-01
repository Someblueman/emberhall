"""Folded historical marks retain their original content and working visits."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class RoomMarksDisclosureTests(unittest.TestCase):
    def test_folded_marks_build_once_with_original_standings_and_links(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.attrs={};this.style={};this.listeners={};}
  appendChild(n){this.children.push(n);}
  replaceChildren(){this.children=[];}
  setAttribute(k,v){this.attrs[k]=String(v);}
  addEventListener(type,handler){this.listeners[type]=handler;}
  focus(){document.activeElement=this;}
}
const nodes={},get=id=>(nodes[id]||(nodes[id]=new Element('div')));
const document={getElementById:id=>all(get('room-content')).find(n=>n.id===id)||get(id),createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
const text=n=>[n.textContent,...n.children.map(text)].join(' ');
const all=n=>[n,...n.children.flatMap(all)];
const context=vm.createContext({assert,document,nodes,text,all});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
frame={seq:8,at:100,rooms:[{id:'door',name:'Door'}],residents:[],runs:[],tasks:[],scars:[
 {id:'run:one',room:'door',title:'First failure',detail:'No unfinished claim remained',sequence:2,basis:'Receipt'},
 {id:'run:two',room:'door',title:'Second failure',detail:'task-a',sequence:3,basis:'Receipt'},
 {id:'run:three',room:'door',title:'Old repair',sequence:4,basis:'Receipt',mended:true},
 {id:'lease:x',room:'door',title:'Inferred lease',sequence:8,basis:'Inferred from clock'}]};
data={timezone:'Europe/London',frames:[frame],history:{total_frames:8,last_sequence:8,current_only:true}};
selected='door';current=false;
scarTaskStates=()=>new Map([['task-a','done']]);
let visits=[];jumpToSequence=seq=>visits.push(seq);
roomPanel();
const marks=all(nodes['room-content']).find(n=>n.className==='room-marks');
const rows=()=>all(marks).filter(n=>n.className==='scar');
const buttons=()=>all(marks).filter(n=>n.className==='scar-jump');
assert.match(text(marks),/4 old marks kept here/);assert.equal(rows().length,0);
const originalFrame=frame,originalData=data;
marks.listeners.toggle();assert.equal(rows().length,0,'closed toggle builds nothing');
// A delayed native toggle must keep the original frame, standings and links.
frame={seq:1,rooms:[],residents:[],tasks:[],scars:[]};data={frames:[frame]};
scarTaskStates=()=>new Map([['task-a','open']]);
marks.open=true;marks.listeners.toggle();assert.equal(rows().length,4);
assert.match(text(rows()[0]),/Nothing was left unfinished/);
assert.match(text(rows()[1]),/Finished later/);assert.match(text(rows()[2]),/Mended/);
assert.equal(buttons().length,3,'inferred mark has no historical visit button');
buttons()[1].listeners.click();assert.deepEqual(visits,[3]);
const first=rows()[0];marks.open=false;marks.listeners.toggle();marks.open=true;marks.listeners.toggle();
assert.equal(rows().length,4);assert.equal(rows()[0],first,'reopening retains the original rows');
assert.match(text(rows()[3]),/Inferred lease/);
// The refresh replaces the button but keeps keyboard focus on the same event.
frame=originalFrame;data=originalData;
const originalButton=buttons()[1];
originalButton.focus();
preserveRefreshPosition(roomPanel);
const focused=document.activeElement;
assert.notEqual(focused,originalButton);
assert.ok(all(nodes['room-content']).includes(focused));
assert.match(text(focused),/View event 3/);
focused.listeners.click();
assert.deepEqual(visits,[3,3]);
// Changing a native disclosure queues its toggle event. Redraw before delivery.
const currentMarks=()=>all(nodes['room-content']).find(n=>n.className==='room-marks');
const oldOpen=currentMarks();
oldOpen.open=false;
roomPanel();
const oldClosed=currentMarks();
assert.equal(oldClosed.open,false,'a close survives a redraw before its toggle event');
oldClosed.open=true;
roomPanel();
assert.equal(currentMarks().open,true,'an open survives a redraw before its toggle event');
assert.equal(all(currentMarks()).filter(n=>n.className==='scar').length,4);
oldOpen.listeners.toggle();
roomPanel();
assert.equal(currentMarks().open,true,'a replaced disclosure cannot close the current one');
// A room with no marks has no empty disclosure.
frame={seq:1,at:100,rooms:[{id:'door',name:'Door'}],residents:[],runs:[],tasks:[],scars:[]};
data={timezone:'Europe/London',frames:[frame]};roomPanel();
assert(!all(nodes['room-content']).some(n=>n.className==='room-marks'));
`,context);
'''
        result = subprocess.run(
            ['node', '-e', script, str(Path(__file__).parents[1] / 'site/house.js')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
