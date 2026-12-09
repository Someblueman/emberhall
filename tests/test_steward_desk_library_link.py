"""The Steward's Desk links into the Library room when it is open.

Follows the Council-to-Charter link pattern: the link renders only when the
recorded moment shows the Library room open, and keeps the viewed moment.
"""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardDeskLibraryLinkTests(unittest.TestCase):
    def run_js(self, checks):
        source = Path(__file__).parents[1] / "site/house.js"
        harness = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes={};
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.listeners={};this.style={};}
  set id(value){this._id=value;nodes[value]=this;} get id(){return this._id;}
  appendChild(node){node.parentElement=this;this.children.push(node);return node;}
  get tagName(){return this.tag.toUpperCase();}
  replaceChildren(){this.children=[];}
  setAttribute(key,value){this[key]=value;}
  addEventListener(key,fn){this.listeners[key]=fn;}
  focus(){document.activeElement=this;}
  scrollIntoView(options){this.scrollOptions=options;}
}
const document={createElement:tag=>new Element(tag),getElementById:id=>nodes[id]||null};
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const all=node=>[node,...node.children.flatMap(all)];
const root=new Element('div');
const ctx=vm.createContext({assert,document,URL,root,nodes,text,all,Element});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`data={timezone:'UTC'};frame={residents:[{id:'r',name:'Rowan'}]};\n`,ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run([shutil.which("node"), "-e", harness, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_link_appears_only_when_library_room_open(self):
        self.run_js(r'''
frame.shelf={enabled:true,needs:[]};
frame.rooms=[{id:'door',name:'The Door',status:'open'},{id:'charter',name:'The Charter Room',status:'open'}];
renderStewardDesk(root);
assert.equal(nodes['steward-library-link'],undefined);
root.replaceChildren();
frame.rooms=[{id:'door',name:'The Door',status:'open'},{id:'library',name:'The Library',status:'closed'}];
renderStewardDesk(root);
assert.equal(nodes['steward-library-link'],undefined);
root.replaceChildren();
frame.rooms=[{id:'door',name:'The Door',status:'open'},{id:'library',name:'The Library',status:'open'}];
renderStewardDesk(root);
const link=nodes['steward-library-link'];
assert(link);
assert.equal(link.href,'#room/library');
assert.match(text(root),/Open the Library room for lasting documents/);
''')

    def test_link_keeps_the_viewed_moment(self):
        self.run_js(r'''
frame.seq=42;current=false;
frame.shelf={enabled:true,needs:[]};
frame.rooms=[{id:'library',name:'The Library',status:'open'}];
renderStewardDesk(root);
const link=nodes['steward-library-link'];
assert(link);
assert.equal(link.href,'#room/library');
assert.equal(frame.seq,42);
assert.equal(current,false);
''')
