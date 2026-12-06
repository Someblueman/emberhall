"""Check standing-order links against rooms in the selected record."""
import shutil
import unittest

from tests import test_steward_desk


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardOrderLinksTests(unittest.TestCase):
    def test_links_follow_the_selected_rooms(self):
        test_steward_desk.StewardDeskTests().run_js(r'''
const orderLinks=()=>all(root).filter(node=>node.id?.startsWith('steward-order-work-'));
const destinations=['council','door','workshop','counting','assay','chronicle','door','door','counting','gallery','workshop'];
frame.rooms=[...new Set(destinations)].map(id=>({id,status:'open'}));
renderStewardDesk(root);
assert.equal(orderLinks().map(link=>link.href).join(),
             destinations.map(id=>'#room/'+id).join());
assert.equal(new Set(orderLinks().map(link=>link.id)).size,destinations.length);
assert.match(text(root),/Council turn \(6 December\)/);
assert.ok(text(root).includes("No it's about making the house itself better, more efficient or something along the those lines! e.g. actively working to improve the house"));
assert.match(text(root),/A project is done when its change is installed and in use/);
assert.match(text(root),/Muse’s remaining allowance/);
assert.match(text(root),/Independent reviews go oldest first/);
const sourceLinks=()=>all(root).filter(node=>node.id?.startsWith('steward-order-source-'));
const headings=['council-turn--6-december-2026','house-work-improves-the-house--6-december-2026','5-december-2026',
                'models--30-november-2026','reviews-and-docs--30-november-2026',
                'rooms-again--29-november-2026','house-time--5-december-2026',
                'installed--course-correction-15-november-owner-migration-course-correction-20261115'];
assert.equal(sourceLinks().map(link=>link.href.split('#')[1]).join(),headings.join());

root.replaceChildren();
// Simulate an earlier record with only the review room open among the order destinations.
frame.rooms=[{id:'assay'},{id:'chronicle',status:'construction'},{id:'gallery',status:'closed'}];
renderStewardDesk(root);
assert.equal(orderLinks().length,1);
assert.equal(orderLinks()[0].href,'#room/assay');
assert.equal(orderLinks()[0].textContent,'See recorded reviews');
assert.equal(sourceLinks().map(link=>link.href.split('#')[1]).join(),headings.join());
''')
