"""Salvage map label shows its drill count like every other room."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class SalvageRoomFactTests(unittest.TestCase):
    def test_roomFact_salvage_shows_drill_count(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({assert,Date,URL,Intl,console});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
const run=s=>vm.runInContext(s,ctx);
const fact=run('typeof roomFact');
assert.equal(fact,'function');
run('frame={seq:1,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[],council:{pending:0}};data={frames:[],history:{}};index=0;');
const salvage=run('roomFact("salvage")');
assert.match(salvage,/^\d+ recovery drills?$/);
const count=run('salvageCases.length');
assert.equal(salvage,`${count} recovery drills`);
assert.equal(run('roomFact("door")'),'');
'''
        result = subprocess.run(
            ["node", "-e", script, str(Path(__file__).parents[1] / "site/house.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
