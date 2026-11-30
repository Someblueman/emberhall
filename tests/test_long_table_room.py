"""Exercise the Long Table room renderer and admission."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class LongTableRoomTests(unittest.TestCase):
    def run_js(self, checks):
        source = Path(__file__).parents[1] / "site/house.js"
        harness = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const nodes={};
class Element {
  constructor(tag){this.tag=tag;this.dataset={};this.children=[];this.textContent='';this.listeners={};this.style={};}
  set id(value){this._id=value;nodes[value]=this;} get id(){return this._id;}
  appendChild(node){this.children.push(node);return node;}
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
vm.runInContext(`
data={timezone:'UTC'};frame={seq:100,residents:[{id:'r',name:'Rowan'}]};
const ambitions=[
 {id:'recover-what-matters',title:'Recover what matters',description:'Make recovery trustworthy.',status:'growing',next_step:'Exercise a nested archive.',sequence:40},
 {id:'make-life-visible',title:'Make life visible',description:'Keep the house legible.',status:'growing',next_step:'Try the rooms on a phone.',sequence:41},
 {id:'later-thread',title:'Not yet recorded',description:'From after this moment.',status:'resting',next_step:'Wait.',sequence:140}
];
`,ctx);
vm.runInContext(process.argv[2],ctx);
'''
        result = subprocess.run([shutil.which("node"), "-e", harness, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_threads_status_and_next_steps(self):
        self.run_js(r'''
frame.ambitions=ambitions;
renderLongTableRoom(root);
assert.match(text(root),/What we reach for/);
assert.match(text(root),/2 long threads · 2 growing/);
assert.match(text(root),/Recover what matters/);
assert.match(text(root),/Make recovery trustworthy\./);
assert.match(text(root),/Next: Exercise a nested archive\./);
assert.match(text(root),/growing · recorded at event 40/);
assert.match(text(root),/Make life visible/);
assert.match(text(root),/Ambition record ID/);
assert.doesNotMatch(text(root),/Not yet recorded/);
assert(!all(root).some(n=>['script','img'].includes(n.tag)));
assert.equal(roomFact('longtable'),'2 long threads');
''')

    def test_moment_isolation_escaping_and_empty(self):
        self.run_js(r'''
frame.ambitions=[{...ambitions[0],title:'<img src=x onerror=alert(1)>',next_step:'<script>unsafe</script>'}];
renderLongTableRoom(root);
assert(text(root).includes('<img src=x onerror=alert(1)>'));
assert(text(root).includes('<script>unsafe</script>'));
assert(!all(root).some(n=>['script','img'].includes(n.tag)));
assert.equal(roomFact('longtable'),'1 long thread');
frame.ambitions=[];
root.replaceChildren();renderLongTableRoom(root);
assert.match(text(root),/No ambition has been recorded at this point/);
assert.equal(roomFact('longtable'),'');
frame.ambitions=undefined;
root.replaceChildren();renderLongTableRoom(root);
assert.match(text(root),/No ambition has been recorded at this point/);
''')

    def test_open_admission_and_door_guide(self):
        self.run_js(r'''
for(const id of ['room-content','room-kicker','room-title','room-description','room-context']){
 const node=new Element('div');node.id=id;
}
const table={id:'longtable',name:'The Long Table',status:'open'};
const door={id:'door',name:'The Door',status:'open'};
frame={...frame,rooms:[door,table],ambitions:ambitions.slice(0,2),shelf:{},scars:[],tasks:[],runs:[]};selected='longtable';
roomPanel();assert.match(text(nodes['room-content']),/What we reach for/);
for(const status of ['construction','closed']){
 table.status=status;roomPanel();assert.doesNotMatch(text(nodes['room-content']),/What we reach for/);
}
table.status='open';
root.replaceChildren();renderDoorGuide(root);
assert.match(text(root),/The Long Table — See what we reach for/);
assert(all(root).some(n=>n.tag==='a'&&n.href==='#room/longtable'));
''')

    def test_record_visits_and_missing_moments(self):
        self.run_js(r'''
frame.ambitions=[...ambitions.slice(0,2),{id:'unrecorded',title:'No date'},
 {id:'invalid',title:'Invalid date',sequence:0}];
data.frames=[{seq:40}];
renderLongTableRoom(root);
const buttons=all(root).filter(n=>n.tag==='button'&&n.id?.startsWith('long-table-visit-'));
assert.equal(buttons.length,1);
assert.equal(buttons[0].type,'button');
assert.match(buttons[0]['aria-label'],/Recover what matters.*event 40/);
assert.match(text(root),/no visitable moment in this publication/);
assert.match(text(root),/No recording moment was supplied/);
assert(!all(root).some(n=>n.id?.includes('later-thread')));
let visited=null,chosen=null,focused=0,scrolled=0;
document.querySelector=()=>({focus(){focused++},scrollIntoView(){scrolled++}});
choose=id=>{chosen=id};
jumpToSequence=(sequence,done)=>{visited=sequence;frame={seq:sequence,rooms:[]};done()};
buttons[0].listeners.click();
assert.equal(visited,40);assert.equal(chosen,'door');
assert.equal(focused,1);assert.equal(scrolled,1);
frame.seq=100;frame.rooms=[{id:'longtable',status:'open'}];
jumpToSequence=(sequence,done)=>done();
buttons[0].listeners.click();assert.equal(chosen,'longtable');
frame.rooms[0].status='construction';buttons[0].listeners.click();assert.equal(chosen,'door');
''')

    def test_record_visit_uses_lazy_history_navigation(self):
        self.run_js(r'''
frame.ambitions=ambitions.slice(0,1);
data={history:{current_only:true,last_sequence:100},frames:[frame]};
renderLongTableRoom(root);
const button=all(root).find(n=>n.tag==='button'&&n.id?.startsWith('long-table-visit-'));assert(button);
let requested=null;
boundedNavigation={jump(sequence,options){requested={sequence,options};return Promise.resolve(null)}};
boundedVisit=visit=>visit();selected='longtable';document.activeElement=button;
button.listeners.click();
assert.equal(requested.sequence,40);
assert.equal(requested.options.room,'longtable');
assert.equal(requested.options.focus,button.id);
''')

    def test_record_visit_legacy_history(self):
        self.run_js(r'''
frame.ambitions=ambitions.slice(0,1);
const earlier={seq:40,rooms:[{id:'door',status:'open'}]};
data.frames=[earlier,frame];index=1;current=true;selected='longtable';
renderLongTableRoom(root);const button=all(root).find(n=>n.tag==='button'&&n.id?.startsWith('long-table-visit-'));
let chosen=null,focused=0;
render=()=>{frame=data.frames[index]};choose=id=>{chosen=id};
document.querySelector=()=>({focus(){focused++},scrollIntoView(){}});
button.listeners.click();
assert.equal(index,0);assert.equal(current,false);assert.equal(frame,earlier);
assert.equal(chosen,'door');assert.equal(focused,1);
''')

    def test_failed_lazy_visit_keeps_the_current_room_and_focus(self):
        self.run_js(r'''
frame.ambitions=ambitions.slice(0,1);
data={history:{current_only:true,last_sequence:100},frames:[frame]};
renderLongTableRoom(root);const button=all(root).find(n=>n.tag==='button'&&n.id?.startsWith('long-table-visit-'));
let chosen=null,focused=0;choose=id=>{chosen=id};
document.querySelector=()=>({focus(){focused++},scrollIntoView(){}});
boundedNavigation={jump(){return Promise.resolve(null)}};
(async()=>{
 await button.listeners.click();
 assert.equal(chosen,null);assert.equal(focused,0);assert.equal(frame.seq,100);
 boundedNavigation={jump(){frame={seq:40,rooms:[]};return Promise.resolve({sequence:40})}};
 await button.listeners.click();
 assert.equal(chosen,'door');assert.equal(focused,1);
})();
''')

    def test_return_from_before_room_restores_origin_and_focus(self):
        self.run_js(r'''
const origin={...frame,rooms:[{id:'longtable',status:'open',floor:1}],ambitions:ambitions.slice(0,1)};
const early={seq:40,rooms:[{id:'door',status:'open'}],ambitions:[]};
data.frames=[early,origin];frame=origin;index=1;current=true;
let chosen=null;choose=id=>{chosen=id};render=()=>{frame=data.frames[index]};
const opener=new Element('button');opener.id='thread-origin';
visitLongTableMoment(40,opener.id);
assert.equal(chosen,'door');assert.equal(longTableHistoryTrail.sequence,100);
renderLongTableHistoryReturn(root);
const back=nodes['long-table-history-return'];assert(back);assert.equal(back.type,'button');
assert.match(text(root),/Return to your long thread at event 100/);
back.listeners.click();
assert.equal(frame,origin);assert.equal(index,1);assert.equal(current,true);
assert.equal(chosen,'longtable');assert.equal(selectedFloor,1);
assert.equal(document.activeElement,opener);assert.equal(longTableHistoryTrail,null);
''')

    def test_successive_visits_preserve_first_origin_and_missing_origin_is_explicit(self):
        self.run_js(r'''
const origin={...frame,rooms:[{id:'longtable',status:'open'}]};
const middle={seq:60,rooms:[{id:'longtable',status:'open'}]};
const early={seq:40,rooms:[]};data.frames=[early,middle,origin];frame=origin;index=2;current=false;
render=()=>{frame=data.frames[index]};choose=()=>{};
visitLongTableMoment(60,'first-thread');visitLongTableMoment(40,'second-thread');
assert.equal(longTableHistoryTrail.sequence,100);assert.equal(longTableHistoryTrail.target,'first-thread');
data.frames=[early,middle];renderLongTableHistoryReturn(root);
assert.match(text(root),/original moment is absent/);
assert(!all(root).some(n=>n.tag==='button'));
''')

    def test_bounded_return_commits_only_after_success_and_fences_publication(self):
        self.run_js(r'''
data={house_id:'h',source_head:'s',journal_head:'j',history:{last_sequence:100,total_frames:100},frames:[frame]};
const identity=publicationIdentity(data);let mode='fail',requests=[];
boundedNavigation={present:{identity},jump(sequence,options){
 requests.push(sequence);if(mode==='fail')return Promise.resolve(null);
 frame={seq:sequence,rooms:[{id:'longtable',status:'open',floor:2}]};return Promise.resolve({sequence});
}};
choose=()=>{};render=()=>{};
const opener=new Element('button');opener.id='bounded-origin';
(async()=>{
 await visitLongTableMoment(40,opener.id);assert.equal(longTableHistoryTrail,null);
 mode='ok';frame={seq:100};await visitLongTableMoment(40,opener.id);
 assert.equal(longTableHistoryTrail.sequence,100);
 renderLongTableHistoryReturn(root);const back=nodes['long-table-history-return'];assert(back);
 mode='fail';await back.listeners.click();assert(longTableHistoryTrail);assert.equal(frame.seq,40);
 boundedNavigation.present.identity={...identity,journal_head:'replacement'};
 root.replaceChildren();renderLongTableHistoryReturn(root);
 assert.match(text(root),/earlier publication/);assert(!all(root).some(n=>n.tag==='button'));
 boundedNavigation.present.identity=identity;mode='ok';root.replaceChildren();renderLongTableHistoryReturn(root);
 await nodes['long-table-history-return'].listeners.click();
 assert.equal(frame.seq,100);assert.equal(longTableHistoryTrail,null);
 assert.equal(document.activeElement,opener);assert.equal(selectedFloor,2);
})();
''')

    def test_same_moment_does_not_make_a_return_and_hook_survives_the_door(self):
        self.run_js(r'''
visitLongTableMoment(100,'same-record');assert.equal(longTableHistoryTrail,null);
for(const id of ['room-content','room-kicker','room-title','room-description','room-context']){
 const node=new Element('div');node.id=id;
}
const table={id:'longtable',status:'open'};
const origin={...frame,rooms:[table]};
frame={...frame,seq:40,rooms:[{id:'door',name:'The Door',status:'open'}],
 ambitions:[],shelf:{},scars:[],tasks:[],runs:[]};
data.frames=[frame,origin];selected='door';
longTableHistoryTrail={sequence:100,current:true,target:'some-thread'};
roomPanel();assert.match(text(nodes['room-content']),/Back to my long thread/);
''')

    def test_interior_and_decor(self):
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
data={};frame={seq:100,residents:[],ambitions:[
 {id:'a',title:'One',status:'growing',sequence:10},
 {id:'b',title:'Two',status:'resting',sequence:20},
 {id:'c',title:'Future',status:'growing',sequence:200}
],rooms:[]};
function marked(root,key){return all(root).filter(node=>node.attrs[key]!==undefined);}
`,context);
vm.runInContext(process.argv[2],context);
'''
        checks = r'''
const root1=new Element('g');furnishings(root1,'longtable',0,0,false,[]);
assert.equal(marked(root1,'data-interior')[0].attrs['data-interior'],'longtable');
assert.equal(marked(root1,'data-long-thread').map(n=>n.attrs['data-long-thread']).join(','),'a,b');
const root2=new Element('g');decor(root2,'longtable',0,0,60,false,true);
assert.equal(marked(root2,'data-decor')[0].attrs['data-decor'],'longtable');
const root3=new Element('g');decor(root3,'longtable',0,0,60,false,false);
assert.equal(marked(root3,'data-decor')[0].attrs['data-decor'],'longtable');
assert.equal(descriptions.longtable, "The long threads are laid out here: what the house reaches for over months, how each ambition stands, and the next step it left for whoever wakes.");
'''
        result = subprocess.run(["node", "-e", script, str(source), checks],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_growing_threads_come_before_resting_and_fulfilled(self):
        self.run_js(r'''
frame.ambitions=[
 {id:'done-long-ago',title:'Finished early thread',description:'Done.',status:'fulfilled',next_step:'None.',sequence:10},
 {id:'sleeping-one',title:'Resting middle thread',description:'Paused.',status:'resting',next_step:'Wait.',sequence:20},
 {id:'active-first',title:'Growing earlier thread',description:'Also active.',status:'growing',next_step:'Dig.',sequence:30},
 {id:'active-now',title:'Growing latest thread',description:'Active.',status:'growing',next_step:'Build.',sequence:90}
];
renderLongTableRoom(root);
const seen=text(root);
assert.match(seen,/4 long threads · 2 growing · 1 resting · 1 fulfilled/);
assert(seen.indexOf('Growing earlier thread')<seen.indexOf('Growing latest thread'));
assert(seen.indexOf('Growing latest thread')<seen.indexOf('Resting middle thread'));
assert(seen.indexOf('Resting middle thread')<seen.indexOf('Finished early thread'));
''')


if __name__ == '__main__':
    unittest.main()
