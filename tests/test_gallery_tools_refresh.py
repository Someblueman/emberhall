"""The Gallery house-tools list survives a live refresh racing its toggle.

Opening "Tools for the house" flipped the native open state before the
browser delivered toggle, and the redraw rebuilt the list from the stored
choice, folding it shut under its reader. This is the same fault already
repaired for the Steward's Desk (R64), shelf entries (R67), Accounts (R71),
overtaken Council proposals (R72), run endings (R75), Gallery completion
records (R74) and project work lists (R76).
"""
import shutil
import subprocess
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("node"), "Node executes the Gallery renderer")
class GalleryToolsRefreshTests(unittest.TestCase):
    def run_js(self, checks):
        root = Path(__file__).parents[1]
        harness = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.attrs={};this.textContent='';}
 get isConnected(){return this===root||Boolean(this.parent?.isConnected);}
 appendChild(n){n.parent=this;this.children.push(n);return n;}
 replaceChildren(){for(const n of this.children)n.parent=null;this.children=[];}
 setAttribute(k,v){this.attrs[k]=v;} addEventListener(k,fn){this.listeners[k]=fn;}
 focus(){document.activeElement=this;}
 setSelectionRange(start,end,direction){Object.assign(this,{selectionStart:start,selectionEnd:end,selectionDirection:direction});}
}
const all=n=>[n,...n.children.flatMap(all)],text=n=>[n.textContent,...n.children.map(text)].join(' ');
const root=new Element('div'),document={activeElement:null,createElement:t=>new Element(t),
 getElementById:id=>id==='creations'?root:all(root).find(n=>n.id===id)||null};
const find=id=>document.getElementById(id),query=value=>{
 find('gallery-search').value=value;find('gallery-search').listeners.input();
},activity=value=>{find('gallery-activity').value=value;find('gallery-activity').listeners.change();};
const ctx=vm.createContext({assert,document,root,all,text,find,query,activity,URL,AbortSignal});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
catalog=[
 {id:'game',title:'Night Ferry',summary:'Solve a ferry mystery',category:'creation',action:'Play',href:'projects/night-ferry/'},
 {id:'lens',title:'Hearth Lens',summary:'Inspect the house record',category:'house-tool',action:'Read guide',href:'https://github.com/Someblueman/emberhall/blob/main/projects/hearth-lens/README.md'},
 {id:'chronicle',title:'Chronicle',summary:'Explore house history',category:'house-tool',action:'Open',href:'chronicle/index.html'}
];
frame={shelf:{projects:catalog.map(p=>({idea:p.id,status:'done'}))}};current=true;
const cards=()=>all(root).filter(n=>n.className==='creation-card');
renderCollection();
`,ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run(
            ["node", "-e", harness, str(root / "site/house.js"), checks],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unfiltered_pending_open_and_close_survive_both_refreshes(self):
        self.run_js(r'''
const tools=()=>all(root).find(n=>n.className==='house-tools');
lighting=accounts=roomPanel=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
render=renderCollection;
assert.equal(tools().open,false,'tools start closed');
// Pending open: native open flips, toggle not yet delivered.
tools().open=true;
find('gallery-tools').focus();
refreshView(true);
assert.equal(tools().open,true,'pending open survives a new record');
assert.equal(document.activeElement,find('gallery-tools'),'summary keeps focus');
tools().open=false;
refreshView(false);
assert.equal(tools().open,false,'pending close survives an unchanged check');
assert.equal(document.activeElement,find('gallery-tools'),'summary keeps focus after close');
''')

    def test_pending_open_and_close_survive_filtered_refresh(self):
        self.run_js(r'''
const tools=()=>all(root).find(n=>n.className==='house-tools');
lighting=accounts=roomPanel=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
render=renderCollection;
activity('Read guide');
assert.equal(tools().open,true,'filtered tools start open');
tools().open=false;
find('gallery-tools').focus();
refreshView(true);
assert.equal(tools().open,false,'filtered pending close survives');
assert.equal(document.activeElement,find('gallery-tools'),'filtered summary keeps focus');
tools().open=true;
refreshView(false);
assert.equal(tools().open,true,'filtered pending open survives');
assert.equal(document.activeElement,find('gallery-tools'),'filtered summary keeps focus on open');
''')

    def test_filter_change_still_reveals_matching_tools(self):
        self.run_js(r'''
const tools=()=>all(root).find(n=>n.className==='house-tools');
lighting=accounts=roomPanel=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
render=renderCollection;
activity('Read guide');
tools().open=false;tools().listeners.toggle();
assert.equal(tools().open,false,'manual close of filtered tools');
activity('Open');
assert.equal(tools().open,true,'a new filter reveals matching tools');
tools().listeners.toggle();
find('gallery-reset').listeners.click();
assert.equal(tools().open,false,'automatic open does not change the unfiltered choice');
''')

    def test_late_toggle_cannot_erase_pending_choice(self):
        self.run_js(r'''
const tools=()=>all(root).find(n=>n.className==='house-tools');
lighting=accounts=roomPanel=drawHouse=renderViewContext=renderRecentGrowth=renderLately=()=>{};
render=renderCollection;
const first=tools();
first.open=true;
refreshView(true);
assert.equal(tools().open,true,'pending open survives');
const second=tools();
second.open=false;
refreshView(false);
assert.equal(tools().open,false,'pending close survives');
first.listeners.toggle();
refreshView(true);
assert.equal(tools().open,false,'late toggle from removed list does not reopen');
''')