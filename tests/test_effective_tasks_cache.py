"""The drawing must stop showing a live claim at its actual deadline."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = r'''
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(process.argv[1],'utf8');
const startup=source.lastIndexOf('\nrefresh();');assert(startup>0);
const context=vm.createContext({Date,Intl,Math,URL});
vm.runInContext(source.slice(0,startup),context);
const run=s=>vm.runInContext(s,context);
run(`current=false;frame={at:100.1,tasks:[
 {id:'fractional',status:'claimed',until:100.5},
 {id:'later',status:'claimed',until:102},
 {id:'open',status:'open',until:0}]};`);
run('firstTasks=effectiveTasks()');
assert.equal(run('firstTasks[0].expired'),false);
run('frame.at=100.499');assert.equal(run('effectiveTasks()===firstTasks'),true);
run('frame.at=100.499');assert.equal(run('effectiveTasks()[0].expired'),false);
run('frame.at=100.5');assert.equal(run('effectiveTasks()[0].expired'),true);
assert.equal(run('effectiveTasks()===firstTasks'),false);
run('frame.at=100.9');assert.equal(run('effectiveTasks()[0].expired'),true);
assert.equal(run('effectiveTasks()[1].expired'),false);
assert.equal(run('effectiveTasks()[2].expired'),false);
// The visitor can return to an earlier observation after the claim expired.
run('frame.at=100.1');assert.equal(run('effectiveTasks()[0].expired'),false);
// Replacing a snapshot at the same observation time must not reuse old output.
run(`frame={at:100.1,tasks:[{id:'renewed',status:'claimed',until:100}]};`);
assert.equal(run('effectiveTasks()[0].id'),'renewed');
assert.equal(run('effectiveTasks()[0].expired'),true);
// A replacement task array with the same frame and count invalidates reuse.
run(`frame.tasks=[{id:'replaced',status:'claimed',until:101}];`);
assert.equal(run('effectiveTasks()[0].id'),'replaced');
assert.equal(run('effectiveTasks()[0].expired'),false);
// Current mode observes the real clock, while history remains pinned to frame.at.
let now=100100;context.clock={now:()=>now};run('Date=clock;current=true');
run(`frame={at:0,tasks:[{id:'live',status:'claimed',until:100.5}]};`);
assert.equal(run('effectiveTasks()[0].expired'),false);
now=100500;assert.equal(run('effectiveTasks()[0].expired'),true);
run('current=false');assert.equal(run('effectiveTasks()[0].expired'),false);
// Projection must never annotate the input record in place.
assert.equal(run("Object.hasOwn(frame.tasks[0],'expired')"),false);
console.log('fractional expiry, historical return, snapshot replacement and clock mode pass');
'''


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class EffectiveTasksCacheTests(unittest.TestCase):
    def test_deadlines_and_observation_boundaries(self):
        result = subprocess.run(['node', '-e', SCRIPT, str(ROOT/'site/house.js')],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
