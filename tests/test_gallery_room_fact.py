"""Gallery map label names finished work as well as building work."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class GalleryRoomFactTests(unittest.TestCase):
    def test_roomFact_gallery_names_completed_and_building(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({assert,Date,URL,Intl,console});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
const run=s=>vm.runInContext(s,ctx);
const fact=run('typeof roomFact');
assert.equal(fact,'function');
run('frame={seq:1,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[{status:"done"},{status:"done"},{status:"active"}],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[],council:{pending:0}};data={frames:[],history:{}};index=0;');
assert.equal(run('roomFact("gallery")'),'2 completed projects · 1 project being built');
run('frame.shelf.projects=[{status:"done"}];');
assert.equal(run('roomFact("gallery")'),'1 completed project');
run('frame.shelf.projects=[{status:"active"},{status:"active"}];');
assert.equal(run('roomFact("gallery")'),'2 projects being built');
run('frame.shelf.projects=[];');
assert.equal(run('roomFact("gallery")'),'');
run('frame.shelf=undefined;');
assert.equal(run('roomFact("gallery")'),'');
run('frame.shelf={ideas:[],projects:[],needs:[]};');
assert.equal(run('roomFact("door")'),'');
'''
        result = subprocess.run(
            ["node", "-e", script, str(Path(__file__).parents[1] / "site/house.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
