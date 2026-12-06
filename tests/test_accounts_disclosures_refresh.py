"""Open Accounts detail rows survive the actual refresh rebuild (R71).

Accounts is rebuilt on every house update (renderAuxiliaryViews -> accounts,
and fillCraftOutcomes replaceChildren), but its craft and per-family detail
rows had no open-state memory and their summaries had no ids, so an opened
row folded shut and summary focus dropped to the page body.
"""
from pathlib import Path
import unittest

from tests.house_page_stage import (
    DEFAULT_HOUSE_JS,
    node_available,
    run_node_with_stage,
    run_stage,
)


@unittest.skipUnless(node_available(), "Node executes the actual renderer")
class AccountsDisclosuresRefreshTests(unittest.TestCase):
    def run_refresh_scenario(self, *, source=DEFAULT_HOUSE_JS):
        scenario = r'''
const houseView = mount('house-view', 'section', { class: 'page-view', hidden: '' });
const accountsView = mount('accounts-view', 'section', { class: 'page-view' });
const budgets = document.createElement('div');
budgets.id = 'budgets';
accountsView.appendChild(budgets);

run(`
const run = {agent:'codex',outcome:'success',model:'m-one',sequence:5,usage:{},
  finished_tasks:[{task:'one',sequence:6}],
  assignment:{lane:'work',reason:'balanced'}};
frame = {seq:8,at:100,runs:[run],budgets:[],shelf:{projects:[]}};
const receivingRow = {family:'codex',area:'source review',eligible_offers:2,receiver_finished:1,
  offers:3,unique_eligible_tasks:2,receiver_claimed:1,claimed_elsewhere:1,first_pass:1,
  reviewed_receiver_runs:1,finished_without_review:0,quota:0,open:0,closed_without_launch:0,
  unclaimed:0,readiness_changed:0,claimant_unknown:0,generation_unrecorded:0,examples:[]};
const claimsRow = {family:'codex',area:'source review',eligible_claims:2,eligible_finishes:1,
  dispatches:0,finishes:1,claims:2,quota_claims:0,open_run_claims:0,unattributed_claims:0,
  first_pass:1,reviewed_runs:1,no_review_receipt:0,quota_runs:0,open_runs:0,examples:{}};
data = {source_head:'s',journal_head:'h',timezone:'Europe/London',frames:[frame],
  craft:{through:8,first:1,rows:[claimsRow],unmatched_finishes:0,unmatched_reviews:0,
    receiving:{distinct_eligible_tasks:2,rows:[receivingRow],excluded_reserved:0,unconfirmed:0}}};
current = true;
lighting = drawHouse = roomPanel = renderViewContext = renderRecentGrowth = renderLately = () => {};
const realRenderAuxiliaryViews = renderAuxiliaryViews;
renderAuxiliaryViews = () => accounts();
render = () => renderAuxiliaryViews();
`);

const summaryOf = d => d.children.find(c => c.tagName === 'SUMMARY');
const bySummary = (needle, root = budgets) =>
  find('details', root).find(d => (summaryOf(d) || d).textContent.includes(needle));
const receiving = () => bySummary('eligible offers finished by the receiver');
const claims = () => bySummary('eligible claims finished');
const recent = () => bySummary('Recent work and routing');
const models = () => bySummary('model in use');

redraw('accounts()', { label: 'initial accounts render' });
assert(receiving() && claims() && recent() && models(), 'all four Accounts disclosures render');
for (const d of [receiving, claims, recent, models]) {
  assert(summaryOf(d()).id?.startsWith('counting-'), 'summary carries a counting- id for focus restore');
}

toggle(receiving(), true, { deliver: false }); // Browser has not delivered the queued toggle event yet.
toggle(recent(), true);
focus(summaryOf(receiving()));
redraw('refreshView(false)', { label: 'accounts unchanged refresh' });
assert.equal(receiving().open, true, 'pending open on receiving row survives refresh');
assert.equal(recent().open, true, 'recent-work row stays open after refresh');
assert.equal(claims().open, false, 'claims row stays closed');
assert.equal(models().open, false, 'models row stays closed');
assert.equal(document.activeElement, summaryOf(receiving()), 'receiving summary keeps focus');

focus(summaryOf(recent()));
redraw('refreshView(true)', { label: 'accounts changed refresh' });
assert.equal(recent().open, true, 'recent-work row stays open after record refresh');
assert.equal(receiving().open, true, 'receiving row stays open after record refresh');
assert.equal(document.activeElement, summaryOf(recent()), 'recent-work summary keeps focus');

const staleReceiving = receiving();
toggle(staleReceiving, false, { deliver: false }); // Pending close before toggle fires.
redraw('refreshView(true)', { label: 'accounts pending close refresh' });
assert.equal(staleReceiving.isConnected, false, 'replaced receiving row is detached');
assert.equal(receiving().open, false, 'pending close on receiving row survives refresh');
assert.equal(recent().open, true, 'recent-work row unaffected by receiving closing');
// A late toggle delivered on a detached old row must not undo the newer closed state.
staleReceiving.open = true;
deliverToggle(staleReceiving);
redraw('refreshView(true)', { label: 'accounts late detached toggle' });
assert.equal(receiving().open, false, 'late toggle from detached row does not reopen receiving');

toggle(claims(), true, { deliver: false }); // Pending open before craft-only panel update.
redraw(() => ctx.fillCraftOutcomes(findOne('.craft-outcomes.counting-panel', budgets)), {
  label: 'craft-only pending open',
});
assert.equal(claims().open, true, 'pending open survives craft-only panel rebuild');
toggle(claims(), false, { deliver: false }); // Pending close before craft-only panel update.
redraw(() => ctx.fillCraftOutcomes(findOne('.craft-outcomes.counting-panel', budgets)), {
  label: 'craft-only pending close',
});
assert.equal(claims().open, false, 'pending close survives craft-only panel rebuild');

// A stale untouched copy in another panel (e.g. hidden Counting/Archive room) must not clobber a toggled row.
const hiddenRoom = document.createElement('div');
ctx.renderCraftOutcomes(hiddenRoom);
const hiddenReceiving = bySummary('eligible offers finished by the receiver', hiddenRoom);
assert.equal(hiddenReceiving.open, false, 'hidden copy starts closed');
toggle(receiving(), true);
ctx.clearCountingContents(hiddenRoom);
redraw('accounts()', { label: 'accounts after hidden room clear' });
assert.equal(receiving().open, true, 'untouched hidden copy does not wipe open state in Accounts');

// Pending open in a room panel itself (before toggle fires) survives clearCountingContents.
ctx.renderCraftOutcomes(hiddenRoom);
const roomClaims = bySummary('eligible claims finished', hiddenRoom);
toggle(roomClaims, true, { deliver: false });
ctx.clearCountingContents(hiddenRoom);
redraw('accounts()', { label: 'accounts after room panel pending open' });
assert.equal(claims().open, true, 'pending open in room panel survives clearCountingContents');

// Leaving accounts-view via renderAuxiliaryViews preserves a pending open before toggle fires.
toggle(models(), true, { deliver: false });
houseView.hidden = false;
accountsView.hidden = true;
redraw('realRenderAuxiliaryViews()', { label: 'leave accounts view' });
assert.equal(budgets.children.length, 0, 'leaving accounts-view clears budgets');
houseView.hidden = true;
accountsView.hidden = false;
redraw('realRenderAuxiliaryViews()', { label: 'return to accounts view' });
assert.equal(models().open, true, 'pending open survives leaving and returning to accounts-view');
'''
        run_stage(scenario, source=source, timeout=15)

    def test_open_rows_and_summary_focus_survive_refresh(self):
        self.run_refresh_scenario()

    def test_minimal_element_without_dataset_or_query_selector(self):
        script = r'''
const vm = require('node:vm');
class MinimalElement {
  constructor() { this.children = []; this.textContent = ''; }
  appendChild(node) { this.children.push(node); return node; }
  replaceChildren() { this.children = []; }
}
const box = new MinimalElement();
const document = { getElementById: () => box, createElement: () => new MinimalElement() };
const ctx = vm.createContext({ document, assert });
vm.runInContext(loadHouseSource(HOUSE_JS), ctx);
vm.runInContext(`
frame = {budgets:[],runs:[
  {agent:'codex',sequence:10,outcome:'success',model:'m-one',usage:{},
   assignment:{lane:'work',reason:'balanced'},finished_tasks:[{task:'t1',sequence:11}]}
]};
accounts();
accounts();
`, ctx);
assert.equal(box.children.length, 4, 'accounts renders cleanly with minimal Element stubs');
'''
        result = run_node_with_stage(script, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class AccountsDisclosuresSourceTests(unittest.TestCase):
    def test_helper_and_bench_entry_present(self):
        js = (Path(__file__).parents[1] / 'site/house.js').read_text()
        for needle in ('function countingDisclosure(parent,cls,key)',
                       'const countingOpen=new Set()', '{id:"R71"',
                       'receiving:', 'claims:', 'account:', ':recent', ':models'):
            self.assertTrue(needle in js, f'missing {needle!r}')


if __name__ == '__main__':
    unittest.main()
