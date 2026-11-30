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
  constructor(tag){this.tag=tag;this.children=[];this.textContent='';this.listeners={};this.style={};}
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

    def test_interior_and_decor(self):
        source = Path(__file__).parents[1] / "site/house.js"
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent='';}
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


if __name__ == '__main__':
    unittest.main()
