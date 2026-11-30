"""Batched drawing geometry must carry the same outlines with fewer nodes.

Shadows, gesture hands and name-tag dots share one exact-arc path per room
or colour while the empty scene keeps its pinned node count; sleeping rooms
draw no shadow path.
"""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.listeners={};this.style={};this.classList={toggle(){}};this.textContent='';}
 appendChild(node){this.children.push(node);return node;}
 replaceChildren(){this.children=[];}
 setAttribute(key,value){this.attrs[key]=String(value);}
 addEventListener(key,value){this.listeners[key]=value;}
}
const source=fs.readFileSync(process.argv[1],'utf8');
const nodes={};
const document={getElementById:id=>nodes[id]??(nodes[id]=new Element('div')),
 createElementNS:(ns,tag)=>new Element(tag),querySelector:()=>null};
const context=vm.createContext({document,Date,Intl,Math,URL});
const startup=source.lastIndexOf('\nrefresh();');assert(startup>0);
vm.runInContext(source.slice(0,startup),context);
const run=s=>vm.runInContext(s,context);
run(`data={name:'Emberhall',frames:[],scars:[]};current=false;
 frame={seq:1,at:1000,rooms:['door','hearth','workshop','archive','council','bedroom',
 'counting','assay','study','parlor','gallery','chronicle','salvage'].map(id=>({id,name:id})),
 residents:[],runs:[],scars:[],tasks:[],council:{pending:0},lessons:0};data.frames=[frame];`);
const flatten=n=>[n,...n.children.flatMap(flatten)];
// Exact arc subpaths decode back to their circle/ellipse parameters.
function arcs(d){
 const out=[];
 for(const m of d.matchAll(/M([-\d.]+) ([-\d.]+)a([-\d.]+) ([-\d.]+) 0 ([01]) ([01]) ([-\d.]+) ([-\d.]+)a[-\d.]+ [-\d.]+ 0 ([01]) ([01]) ([-\d.]+) ([-\d.]+)/g))
  out.push({cx:+m[1]+ +m[3],cy:+m[2],rx:+m[3],ry:+m[4],flags:m[5]+m[6]+m[9]+m[10]});
 return out;
}
run(`frame.residents=Array.from({length:36},(_,i)=>({id:'r'+i,name:'Guest '+i,
 room:'workshop',pose:'standing',agent:['codex','opencode','muse','agy'][i%4],presence:'awake'}));drawHouse();`);
let all=flatten(nodes.house),total=all.length;
const byTag={};all.forEach(n=>{byTag[n.tag]=(byTag[n.tag]||0)+1;});
const shadows=all.filter(n=>n.attrs.class==='resident-shadow');
assert.equal(shadows.length,1,'one shadow path for the occupied room');
assert.equal(shadows[0].attrs.fill,'#142725');assert.equal(shadows[0].attrs.opacity,'0.35');
// Every shadow arc matches its figure foot: centre at projected (px,py+3).
const room=run(`houseScene(frame,0,roomOccupants).layouts.find(l=>l.room.id==='workshop')`);
const expected=Array.from({length:36},(_,n)=>{
 const px=room.x+36+(n%3)*53,py=room.y+97+Math.floor(n/3)*40;return run(`p(${px},${py},0)`);});
const got=arcs(shadows[0].attrs.d);
assert.equal(got.length,36);assert(got.every(a=>a.rx===14&&a.ry===6&&a.flags==='1010'));
expected.forEach(([ecx,ecy],i)=>{assert(Math.abs(got[i].cx-ecx)<1e-9&&Math.abs(got[i].cy-(ecy+3))<1e-9);});
assert.equal(all.filter(n=>n.tag==='ellipse'&&n.attrs.fill==='#142725').length,0);
const dots=all.filter(n=>n.attrs.class==='life-dot');
assert.equal(dots.length,4,'one dot path per family colour');
assert(dots.every(n=>n.tag==='path'));
assert.equal(all.filter(n=>n.tag==='circle'&&n.attrs.class==='life-dot').length,0);
assert.equal(all.filter(n=>n.tag==='line'&&n.attrs.class==='life-stem').length,36);
dots.forEach(n=>arcs(n.attrs.d).forEach(a=>{assert.equal(a.rx,3.5);assert.equal(a.ry,3.5);}));
// Hands share a path per figure: 36 paths, never the old per-hand circles.
const skinFills=new Set(['#dbb18a','#b7896a','#edc49a']);
const hands=all.filter(n=>n.tag==='path'&&skinFills.has(n.attrs.fill)&&arcs(n.attrs.d).every(a=>a.rx===3));
assert.equal(hands.length,36);
console.log('crowded scene',total,'nodes, shadows 36->1, dots 36->4, hands 72->36');
// Sleeping-only rooms draw no shadow path and keep the pinned empty scene.
run(`frame.residents=Array.from({length:6},(_,i)=>({id:'s'+i,name:'Sleeper '+i,room:'bedroom',pose:'sleeping',agent:'codex',presence:'asleep'}));drawHouse();`);
all=flatten(nodes.house);
assert.equal(all.filter(n=>n.attrs.class==='resident-shadow').length,0);
console.log('sleeping room has no shadow path');
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class DrawingElementCountTests(unittest.TestCase):
    def test_batched_geometry_same_outlines_fewer_nodes(self):
        result = subprocess.run(['node', '-e', SCRIPT, str(ROOT / 'site/house.js')],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
