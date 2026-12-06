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
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage


SETUP = r"""
const pulse = () => document.getElementById('resident-pulse');
const folded = () => pulse().querySelector('details');
const summaryOf = details => details.querySelector('summary');
run(`
data={timezone:'Europe/London',observed_at:4000,frames:[{seq:1,at:1000}]};current=true;
frame={seq:30,at:4000,rooms:[],scars:[],residents:[
 {id:'r2',name:'Oriel',agent:'opencode',room:'hearth',pose:'standing'}],
 tasks:[],
 runs:[{id:'run-end',resident:'r2',agent:'opencode',start:3700,sequence:2,
   status:'ended',end:3800,outcome:'success',last_sequence:4},
  {id:'run-end-2',resident:'r2',agent:'opencode',start:3850,sequence:3,
   status:'ended',end:3950,outcome:'success',last_sequence:6}]};
render=()=>renderResidentPulse();
lighting=drawHouse=roomPanel=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
`);
const refresh = changed => {
  const previous = folded();
  redraw(`frame={...frame,seq:frame.seq+1};refreshView(${changed});`,
         {label:`presence endings refresh (changed=${changed})`});
  if (changed && previous) {
    assert.equal(previous.isConnected, false, 'changed refresh detaches the old disclosure');
  }
  if (folded()) {
    assert.equal(folded().isConnected, true, 'current disclosure is attached');
  }
};
"""


@unittest.skipUnless(node_available(), 'Node executes the actual renderer')
class PresenceEndingsRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        run_stage(
            SETUP + checks,
            source=source,
            mount=['resident-pulse'],
        )

    def test_open_endings_and_summary_focus_survive_refresh(self):
        self.run_renderer(r"""
redraw('renderResidentPulse()', {label:'initial presence render'});
assert(folded(),'recent run endings disclosure renders');
assert.equal(folded().isConnected,true,'initial disclosure is attached');
assert.equal(folded().open,false,'endings start closed');
assert(summaryOf(folded()).id?.startsWith('presence-'),'summary carries a presence- id for focus restore');
assert.equal(document.getElementById('presence-endings-toggle'),summaryOf(folded()),'getElementById resolves the attached summary');
toggle(folded(), true);
focus(summaryOf(folded()));
refresh(true);
assert.equal(folded().open,true,'opened endings stay open after a new record');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after a new record');
assert.equal(document.getElementById('presence-endings-toggle'),summaryOf(folded()),'getElementById resolves the rebuilt summary');
const before=folded();
refresh(false);
assert.equal(folded(),before,'unchanged check does not rebuild the presence panel');
assert.equal(before.isConnected,true,'unchanged check keeps the existing disclosure attached');
assert.equal(folded().open,true,'opened endings stay open after an unchanged check');
toggle(folded(), false);
refresh(true);
assert.equal(folded().open,false,'closed endings stay closed');
// A toggle queued from a detached disclosure must not rewrite the memory.
const stale=folded();
stale.remove();
assert.equal(stale.isConnected,false,'removed disclosure is detached from the document');
assert.equal(document.getElementById('presence-endings-toggle'),null,'detached summary is not returned by getElementById');
toggle(stale, true);
refresh(true);
assert.equal(folded().open,false,'detached toggle does not reopen the endings');
""")

    def test_refresh_reads_native_state_before_toggle_event(self):
        self.run_renderer(r"""
redraw('renderResidentPulse()', {label:'initial presence render'});
const first=folded();
toggle(first, true, {deliver:false});
focus(summaryOf(first));
refresh(true);
assert.equal(first.isConnected,false,'first disclosure detached by refresh');
assert.equal(folded().open,true,'pending open survives redraw');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus');
const second=folded();
toggle(second, false, {deliver:false});
refresh(true);
assert.equal(second.isConnected,false,'second disclosure detached by refresh');
assert.equal(folded().open,false,'pending close survives redraw');
deliverToggle(first);
refresh(true);
assert.equal(folded().open,false,'late toggle cannot overwrite the current choice');
""")

    def test_no_endings_no_disclosure(self):
        self.run_renderer(r"""
run(`frame={...frame,runs:[{id:'run-open',resident:'r2',agent:'opencode',start:3900,sequence:3,status:'launched'}]};`);
redraw('renderResidentPulse()', {label:'presence render without endings'});
assert(!folded(),'no endings disclosure when nothing has ended recently');
assert.equal(document.getElementById('presence-endings-toggle'),null,'absent summary returns null from getElementById');
""")


class PresenceEndingsSourceTests(unittest.TestCase):
    def test_state_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('presenceEndingsOpen', 'presence-endings-toggle', '{id:"R75"'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
