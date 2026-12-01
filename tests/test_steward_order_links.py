"""Check standing-order links against rooms in the selected record."""
import shutil
import unittest

from tests import test_steward_desk


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardOrderLinksTests(unittest.TestCase):
    def test_links_follow_the_selected_rooms(self):
        test_steward_desk.StewardDeskTests().run_js(r'''
const orderLinks=()=>all(root).filter(node=>node.id?.startsWith('steward-order-work-'));
const destinations=['chronicle','bench','door','counting','gallery','workshop'];
frame.rooms=destinations.map(id=>({id,status:'open'}));
renderStewardDesk(root);
assert.equal(orderLinks().map(link=>link.href).join(),
             destinations.map(id=>'#room/'+id).join());

root.replaceChildren();
// Simulate an earlier record with a repair bench and other rooms unavailable.
frame.rooms=[{id:'bench'},{id:'chronicle',status:'construction'},{id:'gallery',status:'closed'}];
renderStewardDesk(root);
assert.equal(orderLinks().length,1);
assert.equal(orderLinks()[0].href,'#room/bench');
assert.equal(orderLinks()[0].textContent,'See the public repair list');
''')
