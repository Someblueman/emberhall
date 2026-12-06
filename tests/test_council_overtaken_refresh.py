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
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage


@unittest.skipUnless(node_available(), 'Node executes the actual renderer')
class CouncilOvertakenRefreshTests(unittest.TestCase):
    def run_renderer(self, checks, *, source=DEFAULT_HOUSE_JS):
        run_stage(
            """
const root = document.getElementById('room-content');
ctx.root = root;
run(`
const person = {name:'Mallow', agent:'codex', id:'mallow'};
const proposal = (id, title, stale = false) => ({
  id, title, stale, author:person, mode:'rule', status:'pending',
  reason:'A reason to read', text:'The proposed words', endorsements:[], notice:null
});
frame = {
  seq:2, at:1000, rooms:[{id:'council', name:'The Council', status:'open'}],
  residents:[], tasks:[], scars:[], runs:[],
  voting:{choices:[], proposals:[proposal('live-one', 'Waiting proposal')]}
};
data = {timezone:'UTC', frames:[frame]};
index = 0;
current = true;
selected = 'council';
const draw = () => {
  root.replaceChildren();
  renderCouncilRoom(root);
};
roomPanel = render = draw;
lighting = drawHouse = renderViewContext = renderRecentGrowth = renderLately = () => {};
`);
const folded = () => root.querySelector('details.council-overtaken');
const summaryOf = details => details.querySelector('summary');
const link = id => document.getElementById(id);
const refresh = changed => {
  const previous = folded();
  redraw(`frame = {...frame, seq:frame.seq+1}; refreshView(${changed});`,
         {label:`Council refresh (changed=${changed})`});
  assert.equal(previous.isConnected, false, 'refresh detaches the old disclosure');
  assert(folded()?.isConnected, 'replacement disclosure is attached');
};
""" + checks,
            source=source,
            mount=["room-content"],
        )

    def test_open_group_and_summary_focus_survive_both_refresh_paths(self):
        self.run_renderer(r"""
run(`frame.voting.proposals.push(
  proposal('old-one', 'Overtaken proposal', true),
  proposal('old-two', 'Second overtaken proposal', true)
);`);
redraw('draw()');
assert(folded(),'overtaken group renders');
assert.equal(folded().open,false,'overtaken group starts closed');
assert(summaryOf(folded()).id?.startsWith('council-'),'summary carries a council- id for focus restore');
toggle(folded(), true);
focus(summaryOf(folded()));
refresh(true);
assert.equal(folded().open,true,'opened group stays open after a new record');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after a new record');
refresh(false);
assert.equal(folded().open,true,'opened group stays open after an unchanged check');
assert.equal(document.activeElement,summaryOf(folded()),'summary keeps focus after an unchanged check');
// The browser changes .open immediately and dispatches toggle later.
for (const changed of [true,false]) {
  toggle(folded(), false, {deliver:false});
  refresh(changed);
  assert.equal(folded().open,false,'a pending close survives refresh');
  assert.equal(document.activeElement,summaryOf(folded()),'the closed summary keeps focus');
  toggle(folded(), true, {deliver:false});
  refresh(changed);
  assert.equal(folded().open,true,'a pending open survives refresh');
  assert.equal(document.activeElement,summaryOf(folded()),'the open summary keeps focus');
}
// A proposal link inside the opened group also keeps its focus.
focus(link('council-proposal-old-two'));
refresh(true);
assert.equal(folded().open,true,'group stays open while a link inside it is focused');
assert.equal(document.activeElement,link('council-proposal-old-two'),'overtaken proposal link keeps focus');
toggle(folded(), false);
refresh(true);
assert.equal(folded().open,false,'closed group stays closed');
// Deliberate history visits start closed, like the proposal pages (R68).
toggle(folded(), true);
refresh(true);
assert.equal(folded().open,true,'reopened group stays open while live');
redraw('current=false; draw()');
assert.equal(folded().open,false,'history visit starts with the group closed');
""")

    def test_group_without_overtaken_proposals_is_absent(self):
        self.run_renderer(r"""
redraw('draw()');
assert(!folded(),
  'no overtaken group when nothing is overtaken');
""")


class CouncilOvertakenSourceTests(unittest.TestCase):
    def test_state_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('overtakenOpen', 'council-overtaken-toggle', '{id:"R72"'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
