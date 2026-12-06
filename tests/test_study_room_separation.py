"""Exercise the separated Study room asset, host isolation, and publisher delivery."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
HARNESS = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.listeners={};this.attrs={};this.textContent='';this.isConnected=true;}
  contains(node){return all(this).includes(node);}
  appendChild(node){this.children.push(node);return node;}
  replaceChildren(...nodes){this.children=[...nodes];}
  setAttribute(k,v){this.attrs[k]=v;}
  addEventListener(k,fn){this.listeners[k]=fn;}
  focus(){document.activeElement=this;}
  scrollIntoView(){this.scrolled=true;}
}
const all=n=>[n,...n.children.flatMap(all)];
const text=n=>[n.textContent,...n.children.map(text)].filter(Boolean).join(' ');
const root=new Element('div'),nodes={};
const document={
  body:new Element('body'),
  activeElement:null,
  createElement:tag=>new Element(tag),
  querySelector:sel=>sel==='.page-view:not([hidden])'?{id:'house-view'}:root,
  getElementById:id=>all(root).find(n=>n.id===id)||nodes[id]||null,
};
const ctx=vm.createContext({assert,document,URL,AbortSignal,console,Intl,Date,Math,root,all,text,nodes,Element});
if(fs.existsSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'study-room.js')))
  vm.runInContext(fs.readFileSync(require('node:path').join(require('node:path').dirname(process.argv[1]),'study-room.js'),'utf8'),ctx);
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));
vm.runInContext(source.slice(0,-tail.length),ctx);
vm.runInContext(`
const get=id=>document.getElementById(id);
const brief={worth:'useful',author:'r',asked:[{who:'Outside reader',said:'Please make a way to do this without a server.',where:'https://example.org/ask'}]};
const ideas=[
 {id:'checked',title:'Checked idea',grounded:true,brief,what:'A portable map'},
 {id:'second',title:'Second reader idea',grounded:false,brief},
 {id:'research',title:'Research idea',grounded:false,brief:{worth:'useful',author:'r'}},
 {id:'legacy',title:'Earlier idea',brief:{benefit:'A historical brief'}},
 {id:'empty',title:'Empty idea'},
 {id:'renew',title:'Renew idea',brief:{benefit:'Old brief'},brief_due:100},
 {id:'selected',title:'Selected project',status:'project'},
 {id:'retired',title:'Retired idea',status:'graveyard'},
].map(i=>({status:'shelved',author:'r',sources:[],...i}));
data={timezone:'UTC',frames:[]};
frame={seq:90,residents:[{id:'r',name:'Rowan'}],tasks:[],scars:[],archive:[],shelf:{enabled:true,policy:'work-selection-004',ideas,projects:[]},rooms:[{id:'study',name:'The Study',status:'open',floor:0},{id:'workshop',name:'The Workshop',status:'open',floor:0}]};
current=true;selected='study';
const show=()=>{const content=new Element('div');nodes['room-content']=content;root.replaceChildren(content);renderStudyDesk(content,{enabled:true,policy:'work-selection-004',ideas,projects:[]});};
`,ctx);
'''


@unittest.skipUnless(shutil.which("node"), "Node executes the renderer")
class StudyRoomSeparationTests(unittest.TestCase):
    def run_renderer(self, checks):
        result = subprocess.run(
            ["node", "-e", HARNESS + "\nvm.runInContext(" + repr(checks) + ",ctx);",
             str(ROOT / "site/house.js")],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_study_asset_mounts_behind_host_and_resets_stale_house_scale(self):
        self.run_renderer(r'''
show();
assert.equal(globalThis.EmberhallStudyRoom.version,1);
assert.match(text(root),/Read the ideas/);
assert.match(text(root),/6 of 6 ideas match.*page 1 of 2/);
assert.equal(all(root).filter(n=>n.className==='study-idea').length,4);
assert.doesNotMatch(text(root),/This room’s display is unavailable/);
assert.equal(mountedRoom.room,'study');
const houseIdea={...ideas[0],id:'house',title:'Later house idea',scale:'house'};
const latest={enabled:true,policy:'work-selection-004',house_work:true,ideas:[...ideas,houseIdea],projects:[]};
show.call(null);
{const content=nodes['room-content'];content.replaceChildren();renderStudyDesk(content,latest);}
{const scale=get('study-scale');scale.value='house';scale.listeners.change();}
assert.match(text(root),/1 of 7 ideas match/);
assert.match(text(root),/Later house idea/);
{const content=nodes['room-content'];content.replaceChildren();renderStudyDesk(content,{enabled:true,policy:'work-selection-004',ideas,projects:[]});}
assert.equal(get('study-scale').value,'all');
assert.match(text(root),/6 of 6 ideas match/);
assert.match(text(root),/Checked idea/);
''')

    def test_promise_filter_combines_with_search_and_keeps_comparison(self):
        self.run_renderer(r'''
ideas.find(idea=>idea.id==='second').brief={...brief,worth:'fun'};
show();
get('study-compare-add-checked').listeners.click();
let worth=get('study-worth');
worth.value='fun';worth.listeners.change();
assert.match(get('study-results').textContent,/1 of 6 ideas match/);
assert.ok(get('study-compare-add-second'));
assert.equal(get('study-compare-add-checked'),null);
assert.match(text(get('study-comparison')),/Checked idea/);
const search=get('study-search');
search.value='no matching proposal';search.listeners.input();
assert.match(get('study-results').textContent,/0 of 6 ideas match/);
show();
worth=get('study-worth');
assert.equal(worth.value,'fun');
get('study-reset').listeners.click();
assert.equal(worth.value,'all');
assert.match(get('study-results').textContent,/6 of 6 ideas match/);
worth.value='unrecorded';worth.listeners.change();
assert.match(get('study-results').textContent,/3 of 6 ideas match/);
assert.ok(get('study-compare-add-legacy'));
''')

    def test_missing_incompatible_and_throwing_study_asset_stays_local_and_leaves_workshop_usable(self):
        self.run_renderer(r'''
const content=new Element('div');
for(const id of ['room-kicker','room-title','room-description','room-context','view-context','view-latest'])nodes[id]=new Element('div');
nodes['room-content']=content;
const asset=globalThis.EmberhallStudyRoom;
const passages=()=>all(content).filter(node=>node.className==='room-passages')
  .flatMap(nav=>all(nav).filter(node=>node.tag==='a').map(node=>node.href)).join(',');
for(const broken of [
  undefined,
  {version:2,render(){assert.fail('Incompatible asset must never run');}},
  {version:1,render(stage,services){services.html('p','','Partial study output',stage);throw Error('Study failed');}},
]){
  globalThis.EmberhallStudyRoom=broken;
  selected='study';roomPanel();
  assert.match(text(content),/This room’s display is unavailable/);
  assert.match(passages(),/#room\/workshop/);
  assert.doesNotMatch(text(content),/Partial study output|Read the ideas/);
  selected='workshop';roomPanel();
  assert.doesNotMatch(text(content),/This room’s display is unavailable/);
  assert.equal(mountedRoom,null);
}
globalThis.EmberhallStudyRoom=asset;
selected='study';roomPanel();
assert.match(text(content),/Read the ideas/);
assert.doesNotMatch(text(content),/This room’s display is unavailable/);
''')


class StudyRoomPublicationTests(unittest.TestCase):
    def test_index_declares_study_room_asset(self):
        index = (ROOT / "site/index.html").read_text(encoding="utf-8")
        self.assertIn('src="study-room.js?v=1"', index)
        self.assertIn('src="gallery-room.js?v=1"', index)
        self.assertIn('src="archive-room.js?v=1"', index)
        self.assertTrue((ROOT / "site/study-room.js").exists())
