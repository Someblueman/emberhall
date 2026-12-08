"""The Restore Room shows its bench: the checkpoint and the saved guide together."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node executes the actual SVG renderer")
class RestoreRoomInteriorTests(unittest.TestCase):
    def render_check(self, assertions):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
class Element {
 constructor(tag){this.tag=tag;this.children=[];this.attrs={};this.textContent='';this.dataset={};}
 appendChild(node){this.children.push(node);} setAttribute(k,v){this.attrs[k]=String(v);}
 replaceChildren(){this.children=[];} addEventListener(){}
}
const nodes=new Map();
const document={createElement:tag=>new Element(tag),createElementNS:(_,tag)=>new Element(tag),
 getElementById(id){if(!nodes.has(id))nodes.set(id,new Element('div'));return nodes.get(id);}};
const all=node=>[node,...node.children.flatMap(all)];
const text=node=>[node.textContent,...node.children.map(text)].join(' ');
const context=vm.createContext({document,assert,Element,all,text});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),context);
vm.runInContext(`
function render(room){const root=new Element('g');furnishings(root,room,0,0,false,[]);return root;}
function marked(root,key){return all(root).filter(node=>node.attrs[key]!==undefined);}
`+process.argv[2],context);
'''
        source = Path(__file__).resolve().parents[1] / "site" / "house.js"
        result = subprocess.run(["node", "-e", script, str(source), assertions],
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_restore_uses_its_own_interior_bench(self):
        self.render_check(r'''
frame={seq:1,rooms:[]};
const before=JSON.stringify(frame),restore=render('restore');
assert.equal(marked(restore,'data-interior')[0].attrs['data-interior'],'restore');
assert.equal(marked(restore,'data-checkpoint')[0].attrs['data-checkpoint'],'kept');
assert.equal(marked(restore,'data-guide')[0].attrs['data-guide'],'saved');
assert.match(text(restore),/Restore bench/);
assert.match(text(restore),/checkpoint and the saved guide, side by side/);
// The bench reads as furniture without claiming checkpoint state from the frame.
assert(all(restore).filter(n=>n.tag==='polygon').length>3);
assert.equal(JSON.stringify(frame),before);
// Neighbouring furnished rooms still render without the restore bench marker.
assert.equal(marked(render('seedhouse'),'data-checkpoint').length,0);
assert.equal(marked(render('seedhouse'),'data-interior')[0].attrs['data-interior'],'seedhouse');
assert.equal(marked(render('proof'),'data-checkpoint').length,0);
assert.equal(marked(render('proof'),'data-interior')[0].attrs['data-interior'],'proof');
''')

    def test_restore_panel_links_to_saved_copy_and_guide(self):
        self.render_check(r'''
function panel(current) {
    const host=new Element('div');
    renderRestoreRoom(host,current);
    return host.children[0];
}
const latest=panel(true), earlier=panel(false);
const repo='https://github.com/Someblueman/emberhall/blob/main/';
for(const view of [latest,earlier]) {
    assert.equal(view.attrs['aria-labelledby'],'restore-guide-title');
    const links=all(view).filter(node=>node.tag==='a');
    assert.equal(links.length,3);
    assert.equal(links.find(link=>link.id==='restore-room-record').href,'restore-room.html');
    assert.equal(links.find(link=>link.id==='restore-checkpoint-record').href,repo+'evidence/checkpoint.json');
    assert.equal(links.find(link=>link.id==='restore-recovery-guide').href,repo+'docs/RESUME.md');
    assert.equal(all(view).find(node=>node.tag==='code').textContent,'python3 scripts/restore_room_check.py');
    assert.match(text(view),/Run this from the repository root/);
    assert.match(text(view),/restore_room_check: all checks passed/);
    assert.match(text(view),/PASS when the saved copy and the guide agree/);
}
assert.doesNotMatch(text(latest),/current recovery records/);
assert.match(text(earlier),/current recovery records/);
''')
