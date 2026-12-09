"""The Restore Room shows its bench: the checkpoint and the saved guide together."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from scripts import restore_room_check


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
    assert.equal(links.length,4);
    assert.equal(links.find(link=>link.id==='restore-room-record').href,'restore-room.html');
    assert.equal(links.find(link=>link.id==='restore-checkpoint-record').href,repo+'evidence/checkpoint.json');
    assert.equal(links.find(link=>link.id==='restore-recovery-guide').href,repo+'docs/RESUME.md');
    assert.equal(links.find(link=>link.id==='restore-portable-copy').href,repo+'docs/RESUME.md#portable-fallback-from-a-source-clone');
    const headings=all(view).filter(node=>node.tag==='h4').map(node=>node.textContent);
    assert.equal(headings.join(' / '),'If you have the current private copy / If you only have a source clone');
    assert.equal(all(view).find(node=>node.tag==='code').textContent,'python3 scripts/restore_room_check.py');
    assert.match(text(view),/fresh recovery clone with an absent journal/);
    assert.match(text(view),/Never restore over a live house or in a room assigned by the controller/);
    assert.match(text(view),/restore_room_check: all checks passed/);
}
assert.doesNotMatch(text(latest),/current recovery records/);
assert.match(text(earlier),/current recovery records/);
''')

    def test_practice_link_requires_the_salvage_room_to_be_open(self):
        self.render_check(r'''
for(const status of ['open','closed','construction',null]) {
    frame={rooms:status?[{id:'salvage',status}]:[]};
    const host=new Element('div');
    renderRestoreRoom(host,false);
    const link=all(host).find(node=>node.id==='restore-salvage-practice');
    if(status==='open') {
        assert.equal(link.href,'#room/salvage');
        assert.match(text(host),/invented files/);
    } else {
        assert.equal(link,undefined);
        assert.doesNotMatch(text(host),/Practice before a recovery/);
    }
    assert(all(host).some(node=>node.id==='restore-recovery-guide'));
}
''')


class RestoreRoomCheckTests(unittest.TestCase):
    def test_new_checkpoint_only_requires_updating_the_record_and_current_guide(self):
        source = restore_room_check.ROOT
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("site", "docs", "evidence"):
                (root / name).mkdir()
            shutil.copyfile(source / "site/restore-room.html", root / "site/restore-room.html")
            checkpoint = json.loads((source / "evidence/checkpoint.json").read_text())
            checkpoint["events"] += 1
            checkpoint["restore_receipt"]["events"] = checkpoint["events"]
            checkpoint["bundle"] = "/tmp/newer-checkpoint.bundle"
            (root / "evidence/checkpoint.json").write_text(json.dumps(checkpoint))
            command = f"python3 -m house restore {checkpoint['bundle']} --expect-anchor {checkpoint['anchor']}"
            fallback = f"python3 -m house restore evidence/older.bundle --expect-anchor {checkpoint['anchor']}"
            guide = (
                f"# Wake in Emberhall\n\n## Recovery checkpoint (trial, journal {checkpoint['events']})\n\n"
                f"```sh\n{command}\n```\n\n## Recover an actually absent journal\n\n{command}\n"
            )
            guide += f"\n### Portable fallback from a source clone\n\n{fallback}\n"
            resume = root / "docs/RESUME.md"
            resume.write_text(guide)
            with patch.object(restore_room_check, "ROOT", root), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(restore_room_check.main(), 0, output.getvalue())
                resume.write_text(guide.replace(command, "python3 -m house restore old.bundle", 1))
                self.assertEqual(restore_room_check.main(), 1)
                self.assertIn("FAIL: current guide command matches the saved bundle and anchor", output.getvalue())
                resume.write_text(guide.replace(fallback, command))
                self.assertEqual(restore_room_check.main(), 1)
                self.assertIn("FAIL: page links directly to the source-clone fallback command", output.getvalue())
