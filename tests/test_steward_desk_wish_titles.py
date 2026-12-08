"""Show the work behind each wish at the Steward's Desk."""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardDeskWishTitlesTests(unittest.TestCase):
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
vm.runInContext(`data={timezone:'UTC'};frame={residents:[{id:'r',name:'Rowan'}]};`,ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run([shutil.which("node"), "-e", harness, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_wish_rows_name_finished_then_in_progress(self):
        self.run_js(r'''
frame.rooms=[{id:'door',status:'open'}];
frame.shelf={enabled:true,needs:[],ideas:[
 {id:'i-art-z',status:'shelved',title:'Zebra Song',brief:{field:'art',for:'field'}},
 {id:'i-art-a',status:'shelved',title:'Apple Song',brief:{field:'art',for:'field'}},
 {id:'i-art-m',status:'shelved',title:'Mango Song',brief:{field:'art',for:'play'}},
 {id:'i-art-b',status:'shelved',title:'Berry Song',brief:{field:'art',for:'field'}}
],projects:[
 {id:'p-math-done',idea:'i0',status:'done',title:'Math Done',brief:{field:'mathematics',for:'field'}},
 {id:'p-math-active',idea:'i1',status:'active',title:'Math Work',brief:{field:'mathematics',for:'field'}},
 {id:'p-house-active',idea:'i2',status:'active',title:'House Fix',brief:{field:'design',for:'house'}},
 {id:'p-field-done',idea:'i3',status:'done',title:'Field Result',brief:{field:'biology',for:'field'}}
]};
renderStewardDesk(root);
const wishes=all(root).filter(n=>n.className==='steward-wish');
assert.equal(wishes.length,6);
const wishText=wishes.map(text);
// Mathematics: finished first, then in progress, with the counting text untouched.
assert(wishText[1].includes('Finished · Math Done'));
assert(wishText[1].includes('In progress · Math Work'));
assert(wishText[1].indexOf('Finished · Math Done')<wishText[1].indexOf('In progress · Math Work'));
const counts=all(root).filter(n=>n.className==='small steward-wish-count').map(text);
assert.match(counts[1],/2 related attempts recorded: 1 finished, 1 in progress/);
// Art: all proposed, alphabetical, capped at three of four.
assert(wishText[0].includes('Proposed · Apple Song'));
assert(wishText[0].includes('Proposed · Berry Song'));
assert(wishText[0].includes('Proposed · Mango Song'));
assert(!wishText[0].includes('Zebra Song'));
// House and field groupings still hold.
assert(wishText[4].includes('In progress · House Fix'));
assert(wishText[3].includes('Finished · Field Result'));
// Language: no attempts, so nothing to list.
assert.match(wishText[2],/No related attempt recorded at this moment/);
assert(!/Finished ·|In progress ·|Proposed ·/.test(wishText[2]));
assert.match(counts[2],/No related attempt recorded/);
// Count strings keep their existing wording for every wish.
assert.equal(counts.length,6);
''')

    def test_no_list_without_a_shelf(self):
        self.run_js(r'''
frame.shelf={needs:[]};
renderStewardDesk(root);
assert.match(text(root),/Make art/);
assert.equal(all(root).filter(n=>n.className==='small steward-wish-count').length,0);
assert(!/Finished ·|In progress ·|Proposed ·/.test(text(root)));
''')
