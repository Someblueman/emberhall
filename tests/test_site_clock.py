"""Date labels keep their meaning while repeated room receipts share setup."""
from pathlib import Path
import shutil
import subprocess
import unittest

from tests.test_gallery_room import HARNESS

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class SiteClockTests(unittest.TestCase):
    def test_labels_options_timezone_coercion_and_bounded_retention(self):
        checks = r'''
const NativeFormatter=Intl.DateTimeFormat;
let constructions=0;
Intl.DateTimeFormat=function(...args){constructions++;return new NativeFormatter(...args);};
const expected=(at,opts={})=>new NativeFormatter('en-GB',{
 timeZone:data.timezone,day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',...opts
}).format(new Date(at*1000));
data={timezone:'Europe/London'};
// Include both sides of daylight saving, midnight, epoch, and years in receipts.
for(const at of [0,1792889999,1792890000,1795900800]) {
 for(const opts of [{},{year:'numeric'},{hourCycle:'h23'},{timeZone:'America/New_York'}])
  assert.equal(clock(at,opts),expected(at,opts));
}
assert.equal(constructions,4,'many dates share the same four formatters');
assert.equal(clock(0,{month:'long',year:'numeric'}),expected(0,{month:'long',year:'numeric'}));
const before=constructions;
assert.equal(clock(0,{year:'numeric',month:'long'}),expected(0,{year:'numeric',month:'long'}));
assert.equal(constructions,before,'option insertion order does not change a style');
data.timezone='Asia/Kolkata';assert.equal(clock(0),expected(0));
assert.equal(constructions,before+1,'publication timezone changes create the right formatter');
let zone='UTC';const mutableZone={toString(){return zone;}};
const mutable={timeZone:mutableZone};
assert.equal(clock(0,mutable),expected(0,mutable));zone='Pacific/Honolulu';
assert.equal(clock(0,mutable),expected(0,mutable),'mutable coercions cannot reuse an old meaning');
for(const bad of [{timeZone:'No/SuchZone'},{month:'nonsense'}]) {
 assert.throws(()=>clock(0,bad),RangeError);
 assert.throws(()=>clock(0,bad),RangeError,'a failed construction never enters the cache');
}
assert.throws(()=>clock(NaN),RangeError);
clockFormatters.clear();data.timezone='UTC';clock(0);const firstCount=constructions;
for(let i=0;i<40;i++)clock(i,{unusedStyle:String(i)});
assert.equal(clockFormatters.size,32,'unrecognized or future styles cannot grow memory without bound');
clock(0);assert.equal(constructions,firstCount+41,'evicted styles rebuild instead of using another label style');
assert.equal(clock(0),expected(0));
'''
        result = subprocess.run(
            ['node', '-e', HARNESS + '\nvm.runInContext(' + repr(checks) + ',ctx);',
             str(ROOT / 'site/house.js'), str(ROOT / 'site/projects.json')],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
