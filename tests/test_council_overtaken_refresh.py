"""Open overtaken Council proposals survive the actual refresh rebuild (R72).

The Council Room's folded group of overtaken proposals had no open-state
memory and its summary had no id, so every house update folded it shut
under its reader and dropped keyboard focus. The same fault was repaired
for the Steward's Desk (R64), shelf entries (R67) and Accounts (R71);
the Council Room's own group was missed. Found on a room turn: all
seventeen rooms already give each kind of house work a place, so this
repairs what the Council Room shows a visitor instead of opening an
eighteenth room.
"""
from pathlib import Path
import shutil
import unittest

from tests import test_council_room_and_filters as council
from tests import test_council_room_links as links


@unittest.skipUnless(shutil.which('node'), 'Node executes the actual renderer')
class CouncilOvertakenRefreshTests(unittest.TestCase):
    run_renderer = council.CouncilRoomAndFiltersTests.run_renderer

    def test_open_group_and_summary_focus_survive_both_refresh_paths(self):
        self.run_renderer(links.SETUP + r"""
current=true;
frame.voting.proposals=[
  proposal('live-one','Waiting proposal'),
  {...proposal('old-one','Overtaken proposal'),stale:true},
  {...proposal('old-two','Second overtaken proposal'),stale:true}];
draw();
roomPanel=draw;render=draw;
lighting=drawHouse=renderViewContext=renderAuxiliaryViews=renderRecentGrowth=renderLately=()=>{};
const folded=()=>all(nodes['room-content']).find(n=>n.tag==='details'&&n.className==='council-overtaken');
const summaryOf=d=>d.children.find(n=>n.tag==='summary');
assert(folded(),'overtaken group renders');
assert.equal(folded().open,false,'overtaken group starts closed');
assert(summaryOf(folded()).id?.startsWith('council-'),'summary carries a council- id for focus restore');
folded().open=true;folded().dispatch('toggle');
summaryOf(folded()).focus();
frame={...frame,seq:3};refreshView(true);
assert.equal(folded().open,true,'opened group stays open after a new record');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after a new record');
frame={...frame,seq:4};refreshView(false);
assert.equal(folded().open,true,'opened group stays open after an unchanged check');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after an unchanged check');
// The browser changes .open immediately and dispatches toggle later.
for (const changed of [true,false]) {
  folded().open=false;
  frame={...frame,seq:frame.seq+1};refreshView(changed);
  assert.equal(folded().open,false,'a pending close survives refresh');
  assert.equal(document.activeElement,summaryOf(folded()),'the closed summary keeps focus');
  folded().open=true;
  frame={...frame,seq:frame.seq+1};refreshView(changed);
  assert.equal(folded().open,true,'a pending open survives refresh');
  assert.equal(document.activeElement,summaryOf(folded()),'the open summary keeps focus');
}
// A proposal link inside the opened group also keeps its focus.
link('council-proposal-old-two').focus();
frame={...frame,seq:frame.seq+1};refreshView(true);
assert.equal(folded().open,true,'group stays open while a link inside it is focused');
assert.equal(document.activeElement,link('council-proposal-old-two'),'overtaken proposal link keeps focus');
folded().open=false;folded().dispatch('toggle');
frame={...frame,seq:frame.seq+1};refreshView(true);
assert.equal(folded().open,false,'closed group stays closed');
// Deliberate history visits start closed, like the proposal pages (R68).
folded().open=true;folded().dispatch('toggle');
refreshView(true);
assert.equal(folded().open,true,'reopened group stays open while live');
current=false;draw();
assert.equal(folded().open,false,'history visit starts with the group closed');
""")

    def test_group_without_overtaken_proposals_is_absent(self):
        self.run_renderer(links.SETUP + r"""
current=true;draw();
assert(!all(nodes['room-content']).some(n=>n.tag==='details'&&n.className==='council-overtaken'),
  'no overtaken group when nothing is overtaken');
""")


class CouncilOvertakenSourceTests(unittest.TestCase):
    def test_state_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('overtakenOpen', 'council-overtaken-toggle', '{id:"R72"'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
