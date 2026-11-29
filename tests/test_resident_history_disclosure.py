"""Closed run histories stay cheap and open against their original snapshot."""
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_gallery_room import HARNESS

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class ResidentHistoryDisclosureTests(unittest.TestCase):
    def test_lazy_history_keeps_receipts_snapshot_and_disclosure_state(self):
        checks = r'''
Element.prototype.style={};
data={timezone:'UTC'};
const resident={id:'person-safe',name:'<img onerror=bad>',agent:'codex',presence:'asleep',
 name_history:[{from:'Before',to:'After',sequence:3}]};
const first={id:'one-aaaa12345678',resident:resident.id,agent:'codex',model:'model',
 start:1000,end:1100,status:'ended',outcome:'success',sequence:4,last_sequence:7};
const second={...first,id:'two-bbbb12345678',start:1200,end:null,status:'launched',outcome:'unknown',sequence:8};
frame={runs:[first,second,{...first,id:'unrelated',resident:'someone-else'}]};
const originalClock=clock;let dateCalls=0;
clock=(...args)=>{dateCalls++;return originalClock(...args);};
personRow(resident,root);
const history=all(root).find(n=>n.className==='resident-history');
assert.equal(text(history).trim(),'2 recorded runs');
assert.equal(dateCalls,0,'closed rows must not format hidden receipts');
assert.equal(all(root).filter(n=>n.className==='resident-run').length,0);
assert(text(root).includes('<img onerror=bad>'));
assert(!all(root).some(n=>n.tag==='img'));
history.listeners.toggle();assert.equal(dateCalls,0,'closed toggle does no work');
// A queued toggle after a redraw must not borrow later runs or ID collisions.
frame={runs:[{...first,id:'future',sequence:900},{...first,id:'future-aaaa12345678'}]};
history.open=true;history.listeners.toggle();
assert.equal(dateCalls,3);
assert.equal(all(history).filter(n=>n.className==='resident-run').length,2);
assert.match(text(history),/person-safe.*Before → After.*event 3/);
assert.match(text(history),/aaaa12345678.*Started.*event 4.*ended · success.*event 7/);
assert.match(text(history),/bbbb12345678.*event 8.*no end receipt/);
assert(!text(history).includes('future'));
const rendered=text(history),count=all(history).length;
history.open=false;history.listeners.toggle();history.open=true;history.listeners.toggle();
assert.equal(all(history).length,count,'reopening never duplicates receipts');
assert.equal(text(history),rendered);assert.equal(dateCalls,3);
// A fresh earlier snapshot is rendered independently, including the empty case.
root.replaceChildren();frame={runs:[]};personRow(resident,root);
const empty=all(root).find(n=>n.className==='resident-history');
assert.equal(text(empty).trim(),'0 recorded runs');
empty.open=true;empty.listeners.toggle();
assert.match(text(empty),/No supervised run receipts at this moment/);
assert(!text(empty).includes('Started'));assert.equal(dateCalls,3);
'''
        result = subprocess.run(
            ['node', '-e', HARNESS + '\nvm.runInContext(' + repr(checks) + ',ctx);',
             str(ROOT / 'site/house.js'), str(ROOT / 'site/projects.json')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
