"""Whole-house records build only when their native disclosure opens."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual renderer")
class OverviewRecordDisclosureTests(unittest.TestCase):
    def test_overview_opening_preserves_summary_and_complete_rows(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.attrs={};this.style={};this.listeners={};}
  appendChild(n){this.children.push(n);}
  replaceChildren(...children){if(this.children.some(n=>all(n).includes(document.activeElement)))document.activeElement=document.body;this.children=children;}
  focus(){document.activeElement=this;}
  setAttribute(k,v){this.attrs[k]=String(v);}
  addEventListener(type,handler){this.listeners[type]=handler;}
}
const nodes={},get=id=>Object.values(nodes).flatMap(all).find(n=>n.id===id)||(id==='room-reader-overview'?null:(nodes[id]||(nodes[id]=Object.assign(new Element('div'),{id}))));
const document={body:new Element('body'),activeElement:null,getElementById:get,createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag)};
const text=n=>[n.textContent,...n.children.map(text)].join(' ');
const all=n=>[n,...n.children.flatMap(all)];
const context=vm.createContext({assert,document,nodes,text,all});
vm.runInContext(fs.readFileSync(process.argv[2],'utf8'),context);
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
const fern={id:'fern',name:'Fern',room:'door',pose:'standing',presence:'awake',agent:'muse'};
const ash={id:'ash',name:'Ash',room:'bedroom',pose:'sleeping',presence:'asleep',agent:'agy'};
frame={seq:1,at:100,rooms:[{id:'door',name:'Door'},{id:'workshop',name:'Workshop'},{id:'bedroom',name:'Beds'}],residents:[fern,ash],runs:[],tasks:[],scars:[]};
selected=null;current=false;data={name:'House',timezone:'Europe/London',frames:[frame]};
roomPanel();const record=nodes['room-content'].children[0];
assert.equal(record.className,'overview-record');assert.equal(record.children.length,1);
const summary=record.children[0];
record.listeners.toggle();assert.equal(record.children.length,1,'closed toggle builds nothing');
record.open=true;record.listeners.toggle();
assert.equal(record.children[0],summary,'opening preserves native summary and focus');
assert.match(text(record),/Fern/);assert.doesNotMatch(text(record),/Ash/);
assert.match(text(record),/No tasks are exposed/);assert.match(text(record),/1 residents asleep in the loft/);
assert.equal(all(record).filter(n=>n.className==='person').length,1);
const children=[...record.children],count=all(record).length;
record.open=false;record.listeners.toggle();record.open=true;record.listeners.toggle();
assert.equal(all(record).length,count);assert(record.children.every((n,i)=>n===children[i]),'reopening retains rows');
frame={...frame,seq:2,residents:[{...fern,name:'New arrival'},ash]};data.frames=[frame];
roomPanel();const replacement=nodes['room-content'].children[0];
assert.notEqual(replacement,record);assert.equal(replacement.open,true,'redraw keeps an opened record open');
replacement.listeners.toggle();
assert.match(text(replacement),/New arrival/);assert.doesNotMatch(text(replacement),/Fern/);
replacement.open=false;replacement.listeners.toggle();roomPanel();
assert.equal(nodes['room-content'].children[0].children.length,1,'redraw keeps a closed record unbuilt');
record.open=true;record.listeners.toggle();assert.equal(overviewRecordOpen,false,'detached toggle cannot change current choice');
selected='door';roomPanel();assert.match(text(nodes['room-content']),/New arrival/);
assert(!all(nodes['room-content']).some(n=>n.className==='overview-record'));

// Room introductions stay immediate; only their full reading records wait.
catalog=[];
for(const id of ['workshop','hearth','gallery']) {
  frame={seq:3,at:100,rooms:[{id,name:id,status:'open'}],residents:[{...fern,room:id}],runs:[],tasks:[],scars:[]};
  data.frames=[frame];selected=id;openRoomReaders.clear();roomPanel();
  const reader=all(nodes['room-content']).find(n=>n.className==='room-reading');
  assert(reader);assert.equal(reader.children.length,1,'closed room record has only its summary');
  assert(all(nodes['room-content']).some(n=>(n.className||'').includes('composed-room')),'room introduction stays visible');
  const summary=reader.children[0];reader.listeners.toggle();assert.equal(reader.children.length,1);
  reader.open=true;reader.listeners.toggle();assert.equal(reader.children[0],summary);
  assert.match(text(reader),/Fern/);assert.equal(all(reader).filter(n=>n.className==='person').length,1);
  if(id==='workshop')assert.match(text(reader),/No tasks are exposed/);
  const count=all(reader).length;reader.open=false;reader.listeners.toggle();reader.open=true;reader.listeners.toggle();
  assert.equal(all(reader).length,count);assert(openRoomReaders.has(id));
  roomPanel();const refreshed=all(nodes['room-content']).find(n=>n.className==='room-reading');
  assert(refreshed.open);assert.match(text(refreshed),/Fern/);
  refreshed.open=false;refreshed.listeners.toggle();roomPanel();
  const closed=all(nodes['room-content']).find(n=>n.className==='room-reading');assert.equal(closed.children.length,1);
  reader.open=true;reader.listeners.toggle();assert(!openRoomReaders.has(id),'detached room toggle is ignored');
  frame.rooms[0].status='closed';roomPanel();
  assert(!all(nodes['room-content']).some(n=>n.className==='room-reading'));
  assert.match(text(nodes['room-content']),/Fern/,'closed historical room record stays accessible');
}

// The visible Hearth voice opens the deferred full conversation before focusing it.
frame={seq:4,at:100,rooms:[{id:'hearth',name:'Hearth',status:'open'}],residents:[{...fern,room:'hearth'}],runs:[],tasks:[],scars:[],
 hearth:[{seq:4,at:100,resident:'fern',name:'Fern',text:'Read this original message in full.'}]};
data.frames=[frame];selected='hearth';openRoomReaders.clear();roomPanel();
let target=null;workshopFocus=id=>{target=id;};
const voice=all(nodes['room-content']).find(n=>n.id==='room-voice-1');assert(voice);
voice.listeners.click();assert.equal(target,'hearth-messages');assert(openRoomReaders.has('hearth'));
const conversation=all(nodes['room-content']).find(n=>n.className==='room-reading');
assert(conversation.open);assert.match(text(conversation),/Read this original message in full/);
assert(all(conversation).some(n=>n.id==='hearth-messages'));

// A normal refresh replaces the overview record. Keep its native keyboard target.
selected=null;overviewRecordOpen=false;
lighting=()=>{};drawHouse=()=>{};renderViewContext=()=>{};renderAuxiliaryViews=()=>{};
renderRecentGrowth=()=>{};renderLately=()=>{};render=()=>roomPanel();
roomPanel();
for(const [room,recordClass] of [[null,'overview-record'],['hearth','room-reading']]) {
  selected=room;roomPanel();
  const mountedRecord=()=>nodes['room-content'].children.find(n=>n.className===recordClass);
  for(const changed of [false,true]) {
    for(const open of [true,false]) {
      const previous=mountedRecord(),summary=previous.children[0];
      // Change the native state without delivering its queued toggle.
      previous.open=open;summary.focus();refreshView(changed);
      const replacement=mountedRecord();
      assert.equal(replacement.open,open,'refresh preserves native state before toggle delivery');
      assert.equal(replacement.children.length>1,open,'only the open record builds its rows');
      assert.notEqual(replacement.children[0],summary);
      assert.equal(document.activeElement,replacement.children[0],'refresh keeps summary focus');
    }
  }
}
selected=null;roomPanel();
const outside=$('outside-control');outside.focus();refreshView();
assert.equal(document.activeElement,outside,'outside focus stays outside');
all(nodes['room-content']).find(n=>n.tag==='summary').focus();selected='hearth';refreshView(true);
assert.equal(document.activeElement,document.body,'a disappeared overview target does not redirect focus');
selected='door';roomPanel();outside.focus();refreshView(true);
assert.equal(document.activeElement,outside,'room changes do not pull outside focus');

`,context);
'''
        result = subprocess.run(
            ['node', '-e', script, str(Path(__file__).parents[1] / 'site/house.js'),
             str(Path(__file__).parents[1] / 'site/gallery-room.js')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
