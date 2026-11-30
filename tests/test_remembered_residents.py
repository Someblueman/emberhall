"""Closed stopped-resident directories defer cards without losing their records."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.attrs={};this.style={};this.listeners={};}
 appendChild(n){this.children.push(n);}
 replaceChildren(){this.children=[];}
 setAttribute(k,v){this.attrs[k]=String(v);}
 addEventListener(k,v){this.listeners[k]=v;}
}
const nodes={},get=id=>nodes[id]??(nodes[id]=new Element('div'));
const document={getElementById:get,createElement:t=>new Element(t)};
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' ');
const context=vm.createContext({document,assert,all,text,nodes,console});
const source=fs.readFileSync(process.argv[1],'utf8'),startup=source.lastIndexOf('\nrefresh();');
assert(startup>0);vm.runInContext(source.slice(0,startup),context);
vm.runInContext(`
const stopped=Array.from({length:300},(_,i)=>({id:'resident-'+i,name:'Remembered '+i,
 room:'quiet',pose:'unconfirmed',presence:'interrupted; no sleep event',agent:'codex'}));
const receipt={id:'original-run',resident:stopped[0].id,agent:'codex',start:100,sequence:1,
 status:'ended',outcome:'interrupted',end:101,last_sequence:2};
frame={seq:2,at:101,rooms:[{id:'quiet',name:'Quiet room'}],residents:stopped,
 runs:[receipt],tasks:[],scars:[]};data={timezone:'UTC',frames:[frame]};
selected='quiet';current=false;roomPanel();
const root=nodes['room-content'],directory=all(root).find(n=>n.className==='remembered-residents');
const people=n=>all(n).filter(n=>n.className==='person');
assert(directory);assert.match(text(directory),/300 stopped residents/);
assert.equal(people(root).length,0);assert.equal(all(directory).length,3);
directory.listeners.toggle();assert.equal(people(root).length,0);
// A queued toggle from an old, detached panel must retain its original receipt frame.
frame={...frame,seq:3,runs:[{...receipt,id:'future-run',sequence:3}],residents:[]};
directory.open=true;directory.listeners.toggle();
assert.equal(people(root).length,300);
const names=people(directory).map(n=>all(n).find(c=>c.tag==='strong').textContent);
assert.equal(JSON.stringify(names),JSON.stringify(stopped.map(r=>r.name)));
const history=all(people(directory)[0]).find(n=>n.className==='resident-history');
assert.match(text(history),/1 recorded run/);
history.open=true;history.listeners.toggle();
assert.match(text(history),/inal-run/);assert(!text(history).includes('future-run'));
const count=all(directory).length;
directory.open=false;directory.listeners.toggle();directory.open=true;directory.listeners.toggle();
assert.equal(all(directory).length,count);assert.equal(people(directory).length,300);
// A new snapshot independently renders the current population and receipt count.
frame={...frame,residents:[{...stopped[0],name:'Returned',pose:'standing',presence:'recorded awake'},
 {...stopped[1],name:'Still remembered'}],runs:[]};roomPanel();
const fresh=all(root).find(n=>n.className==='remembered-residents');
assert.match(text(root),/Returned/);assert(!text(root).includes('Remembered 299'));
assert.equal(fresh.open,true);assert.equal(people(root).length,2);assert.match(text(fresh),/1 stopped resident/);
fresh.open=true;fresh.listeners.toggle();assert.equal(people(root).length,2);
assert.match(text(fresh),/Still remembered/);assert.match(text(fresh),/0 recorded runs/);
frame={...frame,residents:[frame.residents[0]]};roomPanel();
assert(!all(root).some(n=>n.className==='remembered-residents'));
console.log('300 cards deferred; order, original receipts, reopen, wake and empty cases pass');
`,context);
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual room renderer')
class RememberedResidentTests(unittest.TestCase):
    def test_closed_directory_keeps_original_records_when_opened(self):
        result = subprocess.run(['node', '-e', SCRIPT, str(ROOT / 'site/house.js')],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
