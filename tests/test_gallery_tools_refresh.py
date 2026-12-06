"""The Gallery house-tools list survives a live refresh racing its toggle.

Opening "Tools for the house" flipped the native open state before the
browser delivered toggle, and the redraw rebuilt the list from the stored
choice, folding it shut under its reader. This is the same fault already
repaired for the Steward's Desk (R64), shelf entries (R67), Accounts (R71),
overtaken Council proposals (R72), run endings (R75), Gallery completion
records (R74) and project work lists (R76).
"""
import unittest

from tests.house_page_stage import DEFAULT_HOUSE_JS, node_available, run_stage


SETUP = r'''
const root = document.getElementById('creations');
const get = id => document.getElementById(id);
const tools = () => findOne('details.house-tools', root);
const query = value => {
  const input = get('gallery-search');
  input.value = value;
  input.dispatchEvent('input');
  assertUniqueIds(document.body, 'gallery query');
};
const activity = value => {
  const select = get('gallery-activity');
  select.value = value;
  select.dispatchEvent('change');
  assertUniqueIds(document.body, 'gallery activity');
};
run(`
catalog = [
  {id:'game',title:'Night Ferry',summary:'Solve a ferry mystery',category:'creation',action:'Play',href:'projects/night-ferry/'},
  {id:'lens',title:'Hearth Lens',summary:'Inspect the house record',category:'house-tool',action:'Read guide',href:'https://github.com/Someblueman/emberhall/blob/main/projects/hearth-lens/README.md'},
  {id:'chronicle',title:'Chronicle',summary:'Explore house history',category:'house-tool',action:'Open',href:'chronicle/index.html'}
];
frame = {shelf:{projects:catalog.map(p=>({idea:p.id,status:'done'}))}};
current = true;
lighting = accounts = roomPanel = drawHouse = renderViewContext = renderRecentGrowth = renderLately = () => {};
render = renderCollection;
`);
redraw('renderCollection()', { label: 'initial gallery render' });
'''


@unittest.skipUnless(node_available(), "Node executes the Gallery renderer")
class GalleryToolsRefreshTests(unittest.TestCase):
    def run_js(self, checks, *, source=DEFAULT_HOUSE_JS):
        run_stage(SETUP + "\n" + checks, source=source, mount=["creations"], timeout=15)

    def test_unfiltered_pending_open_and_close_survive_both_refreshes(self):
        self.run_js(r'''
assert.equal(tools().open, false, 'tools start closed');
// Pending open: native open flips, toggle not yet delivered.
toggle(tools(), true, { deliver: false });
focus(get('gallery-tools'));
redraw('refreshView(true)', { label: 'unfiltered pending open refresh' });
assert.equal(tools().open, true, 'pending open survives a new record');
assert.equal(document.activeElement, get('gallery-tools'), 'summary keeps focus');
toggle(tools(), false, { deliver: false });
redraw('refreshView(false)', { label: 'unfiltered pending close refresh' });
assert.equal(tools().open, false, 'pending close survives an unchanged check');
assert.equal(document.activeElement, get('gallery-tools'), 'summary keeps focus after close');
''')

    def test_pending_open_and_close_survive_filtered_refresh(self):
        self.run_js(r'''
activity('Read guide');
assert.equal(tools().open, true, 'filtered tools start open');
toggle(tools(), false, { deliver: false });
focus(get('gallery-tools'));
redraw('refreshView(true)', { label: 'filtered pending close refresh' });
assert.equal(tools().open, false, 'filtered pending close survives');
assert.equal(document.activeElement, get('gallery-tools'), 'filtered summary keeps focus');
toggle(tools(), true, { deliver: false });
redraw('refreshView(false)', { label: 'filtered pending open refresh' });
assert.equal(tools().open, true, 'filtered pending open survives');
assert.equal(document.activeElement, get('gallery-tools'), 'filtered summary keeps focus on open');
''')

    def test_filter_change_still_reveals_matching_tools(self):
        self.run_js(r'''
activity('Read guide');
toggle(tools(), false);
assert.equal(tools().open, false, 'manual close of filtered tools');
activity('Open');
assert.equal(tools().open, true, 'a new filter reveals matching tools');
deliverToggle(tools());
get('gallery-reset').click();
assertUniqueIds(document.body, 'gallery reset');
assert.equal(tools().open, false, 'automatic open does not change the unfiltered choice');
''')

    def test_late_toggle_cannot_erase_pending_choice(self):
        self.run_js(r'''
const first = tools();
toggle(first, true, { deliver: false });
redraw('refreshView(true)', { label: 'late toggle pending open' });
assert.equal(first.isConnected, false, 'replaced tools element is detached');
assert.equal(tools().open, true, 'pending open survives');
const second = tools();
toggle(second, false, { deliver: false });
redraw('refreshView(false)', { label: 'late toggle pending close' });
assert.equal(second.isConnected, false, 'second tools element is detached');
assert.equal(tools().open, false, 'pending close survives');
deliverToggle(first);
redraw('refreshView(true)', { label: 'after late toggle' });
assert.equal(tools().open, false, 'late toggle from removed list does not reopen');
''')
