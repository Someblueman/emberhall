"""Restore Room map label shows live fallback gap like sibling rooms."""
from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("node"), "Node runs the shipped renderer")
class RestoreRoomFactTests(unittest.TestCase):
    def test_roomFact_restore_reports_events_outside_fallback(self):
        script = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const ctx=vm.createContext({assert,Date,URL,Intl,console});
const source=fs.readFileSync(process.argv[1],'utf8'),tail='refresh();\nsetInterval(watch,10000);\n';
assert(source.endsWith(tail));vm.runInContext(source.slice(0,-tail.length),ctx);
const run=s=>vm.runInContext(s,ctx);
assert.equal(run('typeof roomFact'),'function');
run('frame={seq:6997,tasks:[],residents:[],runs:[],ambitions:[],shelf:{ideas:[],projects:[],needs:[]},voting:{choices:[],proposals:[]},lessons:0,rooms:[],council:{pending:0}};data={frames:[],history:{}};index=0;');
assert.equal(run('roomFact("restore")'),'5 events outside the fallback copy');
run('frame.seq=6993;');
assert.equal(run('roomFact("restore")'),'1 event outside the fallback copy');
run('frame.seq=6992;');
assert.equal(run('roomFact("restore")'),'fallback copy up to date');
run('frame.seq=6991;');
assert.equal(run('roomFact("restore")'),'');
run('frame.seq=undefined;');
assert.equal(run('roomFact("restore")'),'');
run('frame.seq="6997";');
assert.equal(run('roomFact("restore")'),'');
run('frame=undefined;');
assert.equal(run('roomFact("restore")'),'');
'''
        result = subprocess.run(
            ["node", "-e", script, str(Path(__file__).parents[1] / "site/house.js")],
            capture_output=True, text=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
