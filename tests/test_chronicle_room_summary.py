"""The Chronicle shows room counts at its top."""
from pathlib import Path
import shutil
import subprocess
import unittest

@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class ChronicleRoomSummaryTests(unittest.TestCase):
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
}
const document={createElement:tag=>new Element(tag),getElementById:id=>nodes[id]||null};
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const all=node=>[node,...node.children.flatMap(all)];
const root=new Element('div');
const ctx=vm.createContext({assert,document,URL,root,nodes,text,all,Element});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run([shutil.which("node"), "-e", harness, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_summary_counts_by_status(self):
        self.run_js(r'''
data={timezone:'UTC',frames:[]};
frame={seq:5,rooms:[
 {id:'door',name:'The door',history:[]},
 {id:'hearth',name:'Hearth',history:[{kind:'room-plan',sequence:1}]},
 {id:'workshop',name:'Workshop',status:'construction',history:[{kind:'room-plan',sequence:2}]},
 {id:'archive',name:'Archive',status:'closed',history:[{kind:'room-open',sequence:3}]}
],tasks:[],residents:[]};
renderChronicleRoom(root);
assert.match(text(root),/House growth: 4 rooms · 2 rooms open · 1 room under construction · 1 room closed/);
assert(nodes['chronicle-room-summary']);
''')

    def test_singular_forms(self):
        self.run_js(r'''
data={timezone:'UTC',frames:[]};
frame={seq:1,rooms:[{id:'door',name:'The door',history:[]}],tasks:[],residents:[]};
renderChronicleRoom(root);
assert.match(text(root),/House growth: 1 room · 1 room open · 0 rooms under construction · 0 rooms closed/);
''')

    def test_summary_uses_viewed_moment(self):
        self.run_js(r'''
data={timezone:'UTC',frames:[]};
frame={seq:2,rooms:[
 {id:'door',name:'The door',history:[]},
 {id:'hearth',name:'Hearth',status:'construction',history:[]}
],tasks:[],residents:[]};
renderChronicleRoom(root);
assert.match(text(root),/2 rooms · 1 room open · 1 room under construction · 0 rooms closed/);
''')

if __name__ == "__main__":
    unittest.main()
