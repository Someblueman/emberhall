"""Exercise native disclosure state before its queued toggle is delivered."""
import unittest

from tests.house_page_stage import node_available, run_stage


@unittest.skipUnless(node_available(), "Node executes the room renderer")
class RememberedRefreshTests(unittest.TestCase):
    def test_redraw_preserves_pending_toggles_and_ignores_replaced_panels(self):
        run_stage(
            r"""
run(`
frame = {
  seq: 8, at: 100, rooms: [{id: 'door', name: 'Door'}],
  runs: [], tasks: [], scars: [],
  residents: [{id: 'old', name: 'Old One', room: 'door', pose: 'unconfirmed'}]
};
data = {timezone: 'Europe/London', frames: [frame]};
selected = 'door';
current = false;
`);
const disclosure = () => findOne('.remembered-residents');
const people = element => find('.person', element);
redraw('roomPanel()');
const first = disclosure();
assert.equal(people(first).length, 0, 'closed cards are lazy');
toggle(first, true, {deliver: false});
redraw('roomPanel()');
const second = disclosure();
assert.equal(second.open, true, 'redraw sees an open before its toggle event');
assert.equal(people(second).length, 1, 'the replacement builds the open cards');
toggle(second, false, {deliver: false});
redraw('roomPanel()');
assert.equal(disclosure().open, false, 'redraw sees a close before its toggle event');
assert.equal(people(disclosure()).length, 0);
assert.equal(first.isConnected, false, 'redraw detached the old disclosure');
deliverToggle(first);
assert.equal(people(first).length, 0, 'a delayed event cannot build detached cards');
redraw('roomPanel()');
assert.equal(disclosure().open, false);
""",
            mount=("room-content", "room-kicker", "room-title", "room-description"),
        )
