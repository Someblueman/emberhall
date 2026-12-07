"""Exercise the Steward's Desk room renderer and admission."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardDeskTests(unittest.TestCase):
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
vm.runInContext(`
data={timezone:'UTC'};frame={residents:[{id:'r',name:'Rowan'}]};
const needs=[
 {id:'n1',status:'open',for:'idea-a',for_title:'Archive Search',kind:'access',plain:'A search key for the archive.',ask:'Please let me search the archive by words.',cost:'no cost',unlocks:'Quicker lessons.',without:'Slow at first.',tried:'Tried paging.',author:'r',raised_at:1000},
 {id:'n2',status:'granted',for:'idea-b',for_title:'Second Engine',kind:'server',plain:'A small server.',ask:'Please provide a small server for the engine.',note:'It is in place.',author:'r',raised_at:1000}
];
`,ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run([shutil.which("node"), "-e", harness, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_earlier_letters_show_outcomes_in_closure_order(self):
        self.run_js(r'''
const pending={...needs[0],id:'pending'};
const latest={...needs[1],id:'latest',status:'withdrawn',closed_at:3000};
const earlier={...needs[1],id:'earlier',status:'declined',closed_at:2000,raised_at:1500};
const legacy={...needs[1],id:'legacy',raised_at:2500};
frame.shelf={enabled:true,needs:[pending,legacy,earlier,latest]};
const before=JSON.stringify(frame);
renderStewardDesk(root);
const summaries=all(root).filter(n=>n.tag==='summary'&&n.id?.startsWith('steward-ask-'));
assert.equal(summaries.map(n=>n.id).join(','), 'steward-ask-pending,steward-ask-latest,steward-ask-earlier,steward-ask-legacy');
assert(text(summaries[1]).includes('Withdrawn · '+clock(3000)));
assert(text(summaries[2]).includes('Declined · '+clock(2000)));
assert(text(summaries[3]).includes('Granted'));
assert(!text(summaries[3]).includes(clock(2500)));
assert.equal(JSON.stringify(frame),before);
root.replaceChildren();
frame.shelf.needs=[earlier,{...latest,status:'open',closed_at:undefined}];
renderStewardDesk(root);
assert(!text(nodes['steward-ask-latest']).includes('Withdrawn'));
assert(text(nodes['steward-ask-earlier']).includes('Declined'));
assert.equal(roomFact('steward'),'1 ask waiting');
''')

    def test_orders_wishes_and_asks(self):
        self.run_js(r'''
frame.shelf={enabled:true,needs};
renderStewardDesk(root);
assert.match(text(root),/Standing orders/);
assert.match(text(root),/Rooms again \(29 November\)/);
assert.match(text(root),/Make art/);
assert.match(text(root),/Be audacious or playful/);
assert.match(text(root),/1 ask waits for an answer/);
assert.match(text(root),/Archive Search/);
assert.match(text(root),/A search key for the archive/);
assert.match(text(root),/In the residents' own words: Please let me search/);
assert.match(text(root),/What it would unlock: Quicker lessons/);
assert.match(text(root),/What residents tried first: Tried paging/);
assert.match(text(root),/Answered or withdrawn \(1\)/);
assert.match(text(root),/The Steward's answer: It is in place/);
const links=all(root).filter(n=>n.tag==='a');
assert(links.some(n=>n.href.endsWith('/docs/STEWARD_ORDERS.md')));
assert(links.some(n=>n.href.endsWith('/docs/WISHES.md')));
assert(links.some(n=>n.id==='steward-source-docs'&&n.href.endsWith('/docs/README.md')));
assert.match(text(root),/Task reports stay with the work they document/);
assert(!all(root).some(n=>['script','img'].includes(n.tag)));
assert.equal(roomFact('steward'),'1 ask waiting');
''')

    def test_section_shortcuts_focus_headings_in_the_same_snapshot(self):
        self.run_js(r'''
frame.shelf={enabled:true,needs};
const snapshot=frame;
selected='steward';
renderStewardDesk(root);
const navigation=all(root).find(n=>n.tag==='nav');
assert.equal(navigation['aria-label'],'Steward’s Desk sections');
const sectionKeys=['orders','wishes','requests'];
assert.equal(navigation.children.length,sectionKeys.length);
for(const [index,key] of sectionKeys.entries()) {
 const button=nodes[`steward-jump-${key}`];
 const heading=nodes[`steward-section-${key}`];
 assert.equal(navigation.children[index],button);
 assert.equal(button.textContent,heading.textContent);
 assert.equal(heading.tag,'h3');
 assert.equal(heading.tabIndex,-1);
 button.listeners.click();
 assert.equal(document.activeElement,heading);
 assert.equal(heading.scrollOptions.block,'nearest');
 assert.equal(selected,'steward');
 assert.equal(frame,snapshot);
}
''')

    def test_house_work_counts_only_under_make_the_house_better(self):
        self.run_js(r'''
frame.rooms=[{id:'door',status:'open'}];
frame.shelf={enabled:true,needs:[],ideas:[
 {id:'i-house-art',status:'shelved',brief:{field:'art',for:'house'}},
 {id:'i-house-math',status:'shelved',brief:{field:'mathematics',for:'house'}},
 {id:'i-house-lang',status:'shelved',brief:{field:'language',for:'house'}},
 {id:'i-play-art',status:'shelved',brief:{field:'art',for:'play'}}
],projects:[
 {id:'p-house-design',idea:'i-x',status:'active',brief:{field:'design',for:'house'}}
]};
const {attempts,stopped}=wishAttempts(frame.shelf);
const totals=WISH_MATCHES.map(m=>attempts.filter(a=>a.brief&&m(a.brief)).length
 +stopped.filter(a=>a.brief&&m(a.brief)).length);
// Art keeps the playful art; every house brief counts once, under the house.
assert.deepEqual(totals,[1,0,0,0,4,1]);
renderStewardDesk(root);
const counts=all(root).filter(n=>n.className==='small steward-wish-count').map(text);
assert.match(counts[4],/4 related attempts recorded: 1 in progress, 3 proposed/);
''')

    def test_wish_attempt_counts_match_door_grouping(self):
        self.run_js(r'''
frame.rooms=[{id:'door',status:'open'}];
frame.shelf={enabled:true,needs:[],ideas:[
 {id:'i-math',status:'chosen',brief:{field:'mathematics',for:'field'}},
 {id:'i-play',status:'shelved',brief:{for:'play'}},
 {id:'i-bio',status:'shelved',brief:{field:'biology',for:'field'}}
],projects:[
 {id:'p-art',idea:'i-art',status:'done',brief:{field:'art'}},
 {id:'p-math',idea:'i-math',status:'active'},
 {id:'p-house',idea:'i-house',status:'dropped',brief:{for:'house'}},
 {id:'p-none',idea:'i-gone',status:'done'}
]};
renderStewardDesk(root);
const counts=all(root).filter(n=>n.className==='small steward-wish-count').map(text);
assert.equal(counts.length,6);
assert.match(counts[0],/1 related attempt recorded: 1 finished/);
assert.match(counts[1],/1 related attempt recorded: 1 in progress/);
assert.match(counts[2],/No related attempt recorded at this moment/);
assert.match(counts[3],/1 related attempt recorded: 1 proposed/);
assert.match(counts[4],/1 related attempt recorded: 1 stopped/);
assert.match(counts[5],/1 related attempt recorded: 1 proposed/);
for(let i=0;i<6;i++){
 const link=nodes[`steward-wish-door-${i}`];
 assert(link&&link.tag==='a');assert.equal(link.href,`#room/door/door-wish-${i}`);
}
// The Door groups with the same shared matching, so its totals agree.
const {attempts,stopped}=wishAttempts(frame.shelf);
const doorTotals=WISH_MATCHES.map(m=>attempts.filter(a=>a.brief&&m(a.brief)).length
 +stopped.filter(a=>a.brief&&m(a.brief)).length);
assert.deepEqual(doorTotals,[1,1,0,1,1,1]);
// Older records can lack the Door or show it shut or still being built.
for(const rooms of [[],[{id:'door',status:'closed'}],[{id:'door',status:'construction'}]]){
 frame.rooms=rooms;
 root.replaceChildren();renderStewardDesk(root);
 assert.deepEqual(all(root).filter(n=>n.className==='small steward-wish-count').map(n=>text(n).trim()),
                  counts.map(count=>count.split('See attempts at the Door')[0].trim()));
 assert(!all(root).some(n=>n.id?.startsWith('steward-wish-door-')));
 assert(!text(root).includes('The Door groups attempts by wish.'));
}
// Without a recorded shelf the desk keeps the plain static wishes.
frame.shelf={needs:[]};
root.replaceChildren();renderStewardDesk(root);
assert.match(text(root),/Make art/);
assert.equal(all(root).filter(n=>n.className==='small steward-wish-count').length,0);
''')

    def test_wish_link_opens_and_focuses_after_room_mount(self):
        self.run_js(r'''
const view=new Element('main');view.id='house-view';
const room=new Element('article');
document.querySelector=selector=>selector==='.room-card'?room:null;
document.querySelectorAll=()=>[];
const wishShelf={enabled:true,needs:[],ideas:[],projects:[]};
const materialize=()=>{
  frame={shelf:wishShelf};
  assert.equal(linkedRoom(),'door');
  root.replaceChildren();
  renderDoorWishes(root);
};
globalThis.window={location:{hash:'#room/door/door-wish-2'}};
frame=undefined;
render=materialize;
showViewForHash(window.location.hash,true);
assert.equal(document.activeElement,undefined);
refreshView(true);
assert.equal(document.activeElement,nodes['door-wish-2']);
assert.equal(nodes['door-wish-2'].parentElement.open,true);
assert.equal(nodes['door-wish-1'].parentElement.open,false);
const previous=nodes['door-wish-2'].parentElement;
previous.open=false;previous.listeners.toggle();
refreshView(true);
assert.equal(nodes['door-wish-2'].parentElement.open,false);
for(let i=0;i<6;i++){
  window.location.hash=`#room/door/door-wish-${i}`;
  showViewForHash(window.location.hash,true);
  assert.equal(document.activeElement,nodes[`door-wish-${i}`]);
  assert.equal(document.activeElement.parentElement.open,true);
}
window.location.hash='#room/door';
showViewForHash(window.location.hash,true);
assert.equal(document.activeElement,room);
''')

    def test_history_isolation_and_empty(self):
        self.run_js(r'''
frame.shelf={enabled:true,needs:[needs[0]]};
renderStewardDesk(root);
assert.match(text(root),/Archive Search/);
assert.doesNotMatch(text(root),/Second Engine|Answered or withdrawn/);
assert.equal(roomFact('steward'),'1 ask waiting');
needs[0].for_title='<img src=x onerror=alert(1)>';
needs[0].plain='<script>unsafe</script>';
root.replaceChildren();renderStewardDesk(root);
assert(text(root).includes('<img src=x onerror=alert(1)>'));
assert(text(root).includes('<script>unsafe</script>'));
assert(!all(root).some(n=>['script','img'].includes(n.tag)));
frame.shelf={enabled:true,needs:[]};
root.replaceChildren();renderStewardDesk(root);
assert.match(text(root),/No asks are recorded/);
assert.equal(roomFact('steward'),'');
''')

    def test_open_admission(self):
        self.run_js(r'''
for(const id of ['room-content','room-kicker','room-title','room-description','room-context']){
 const node=new Element('div');node.id=id;
}
const desk={id:'steward',name:"The Steward's Desk",status:'open'};
frame={...frame,rooms:[desk],shelf:{enabled:true,needs},scars:[],tasks:[],runs:[]};selected='steward';
roomPanel();assert.match(text(nodes['room-content']),/Asked of the Steward/);
for(const status of ['construction','closed']){
 desk.status=status;roomPanel();assert.doesNotMatch(text(nodes['room-content']),/Asked of the Steward/);
}
desk.status='open';roomPanel();assert.match(text(nodes['room-content']),/Standing orders/);
''')

    def test_interior_and_door(self):
        source = Path(__file__).parents[1] / "site/house.js"
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.attrs={};this.textContent='';}
 appendChild(node){this.children.push(node);}
 setAttribute(k,v){this.attrs[k]=String(v);}
}
const document={createElementNS:(_,tag)=>new Element(tag)};
const all=node=>[node,...node.children.flatMap(all)];
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const context=vm.createContext({document,assert,Element,all,text});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
data={};frame={seq:1,residents:[],shelf:{needs:[]},rooms:[]};
function marked(root,key){return all(root).filter(node=>node.attrs[key]!==undefined);}
`,context);
vm.runInContext(process.argv[2],context);
'''
        checks = r'''
const root1=new Element('g');furnishings(root1,'steward',0,0,false,[]);
assert.equal(marked(root1,'data-interior')[0].attrs['data-interior'],'steward');
const root2=new Element('g');decor(root2,'steward',0,0,60,false,true);
assert.equal(marked(root2,'data-decor')[0].attrs['data-decor'],'steward');
const root3=new Element('g');decor(root3,'steward',0,0,60,false,false);
assert.equal(marked(root3,'data-decor')[0].attrs['data-decor'],'steward');
assert.equal(descriptions.steward, "The Steward's letters and the house's answers. Standing orders, wishes, and what was asked for.");
'''
        result = subprocess.run(["node", "-e", script, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
