"""Open recent run endings survive the actual refresh rebuild (R75).

The front page's "Who is home" panel folds its recent run endings into a
disclosure with no open-state memory and a summary with no id, so every
changed house update folded it shut under its reader and dropped keyboard
focus. The same fault was repaired for the Steward's Desk (R64), shelf
entries (R67), Accounts (R71) and overtaken Council proposals (R72); the
presence panel was missed. Found by auditing every details creation in
the renderer after R72, as Tansyfern's disclosure-audit lesson advises.
"""
from pathlib import Path
import shutil
import unittest

from tests import test_council_room_and_filters as council


SETUP = r"""
data={timezone:'Europe/London',observed_at:4000,frames:[{seq:1,at:1000}]};current=true;
frame={seq:30,at:4000,rooms:[],scars:[],residents:[
 {id:'r2',name:'Oriel',agent:'opencode',room:'hearth',pose:'standing'}],
 tasks:[],
 runs:[{id:'run-end',resident:'r2',agent:'opencode',start:3700,sequence:2,
   status:'ended',end:3800,outcome:'success',last_sequence:4},
  {id:'run-end-2',resident:'r2',agent:'opencode',start:3850,sequence:3,
   status:'ended',end:3950,outcome:'success',last_sequence:6}]};
const pulse=()=>nodes['resident-pulse'];
const folded=()=>all(pulse()).find(n=>n.tag==='details');
const summaryOf=d=>d.children.find(n=>n.tag==='summary');
render=()=>renderResidentPulse();
lighting=drawHouse=roomPanel=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
"""


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class PresenceEndingsRefreshTests(unittest.TestCase):
    run_renderer = council.CouncilRoomAndFiltersTests.run_renderer

    def test_open_endings_and_summary_focus_survive_refresh(self):
        self.run_renderer(SETUP + r"""
renderResidentPulse();
assert(folded(),'recent run endings disclosure renders');
assert.equal(folded().open,false,'endings start closed');
assert(summaryOf(folded()).id?.startsWith('presence-'),'summary carries a presence- id for focus restore');
folded().open=true;folded().dispatch('toggle');
summaryOf(folded()).focus();
frame={...frame,seq:31};refreshView(true);
assert.equal(folded().open,true,'opened endings stay open after a new record');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after a new record');
const before=folded();
frame={...frame,seq:32};refreshView(false);
assert.equal(folded(),before,'unchanged check does not rebuild the presence panel');
assert.equal(folded().open,true,'opened endings stay open after an unchanged check');
folded().open=false;folded().dispatch('toggle');
frame={...frame,seq:33};refreshView(true);
assert.equal(folded().open,false,'closed endings stay closed');
// A toggle queued from a detached disclosure must not rewrite the memory.
const stale=folded();stale.isConnected=false;
stale.open=true;stale.dispatch('toggle');
frame={...frame,seq:34};refreshView(true);
assert.equal(folded().open,false,'detached toggle does not reopen the endings');
""")

    def test_refresh_reads_native_state_before_toggle_event(self):
        self.run_renderer(SETUP + r"""
renderResidentPulse();
const first=folded();
first.open=true;
summaryOf(first).focus();
frame={...frame,seq:31};refreshView(true);
assert.equal(folded().open,true,'pending open survives redraw');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus');
const second=folded();
second.open=false;
frame={...frame,seq:32};refreshView(true);
assert.equal(folded().open,false,'pending close survives redraw');
first.dispatch('toggle');
frame={...frame,seq:33};refreshView(true);
assert.equal(folded().open,false,'late toggle cannot overwrite the current choice');
""")

    def test_no_endings_no_disclosure(self):
        self.run_renderer(SETUP + r"""
frame={...frame,runs:[{id:'run-open',resident:'r2',agent:'opencode',start:3900,sequence:3,status:'launched'}]};
renderResidentPulse();
assert(!folded(),'no endings disclosure when nothing has ended recently');
""")


class PresenceEndingsSourceTests(unittest.TestCase):
    def test_state_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('presenceEndingsOpen', 'presence-endings-toggle', '{id:"R75"'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
