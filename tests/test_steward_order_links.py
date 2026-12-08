"""Check standing-order links against rooms in the selected record."""
import shutil
import unittest

from tests import test_steward_desk


@unittest.skipUnless(shutil.which("node"), "Node is required for the renderer")
class StewardOrderLinksTests(unittest.TestCase):
    def test_order_addresses_open_and_focus_the_matching_summary(self):
        test_steward_desk.StewardDeskTests().run_js(r'''
const card = new Element('section');
document.querySelector = selector => selector === '.room-card' ? card : null;
document.querySelectorAll = () => [];
nodes['house-view'] = new Element('section');
const window = {location:{hash:'#room/steward/order/plain-words'}};
const snapshot = {rooms:[{id:'steward',status:'open'}]};
render = () => {
  selected = linkedRoom();
  root.replaceChildren();
  renderStewardDesk(root);
};

frame = null;
showViewForHash(window.location.hash, true);
assert.equal(pendingRoomTarget.order, 'plain-words');
frame = snapshot;
// Run the real refresh completion path once the snapshot arrives.
refreshView(true);
const plainWords = nodes['steward-order-summary-plain-words'];
assert.equal(pendingRoomTarget, null);
assert.equal(document.activeElement, plainWords);
assert(plainWords.parentElement.open);

const link = all(root).find(node => node.id === 'steward-order-link-models--30-november-2026');
const search = nodes['steward-order-search'];
search.value = 'plain words';
search.listeners.input();
assert(nodes['steward-order-summary-models--30-november-2026'].parentElement.hidden);
window.location.hash = link.href;
showViewForHash(window.location.hash, true);
const models = nodes['steward-order-summary-models--30-november-2026'];
assert(!models.parentElement.hidden);
assert(models.parentElement.open);
assert.equal(document.activeElement, models);
assert.equal(nodes['steward-order-search'].value, '');

window.location.hash = '#room/steward/order/unknown';
showViewForHash(window.location.hash, true);
assert.equal(document.activeElement, card);
assert.equal(linkedRoom(), 'steward');

const addresses = all(root).filter(node => node.id?.startsWith('steward-order-link-'));
assert.equal(addresses.length, 12);
assert.equal(new Set(addresses.map(node => node.href)).size, addresses.length);
for (const node of addresses) {
  const key = linkedStewardOrder(node.href);
  assert.equal(nodes['steward-order-summary-'+key].parentElement, node.parentElement.parentElement);
}
''')

    def test_council_link_requires_an_open_desk_in_the_selected_record(self):
        test_steward_desk.StewardDeskTests().run_js(r'''
for (const status of ['open', 'construction', 'closed']) {
  frame.rooms = [{id:'steward',status}];
  root.replaceChildren();
  renderCouncilRoom(root);
  const link = all(root).find(node => node.id === 'council-turn-order');
  if (status === 'open') {
    assert.equal(link.href, '#room/steward/order/council-turn--6-december-2026');
    root.replaceChildren();
    renderStewardDesk(root);
    assert.equal(nodes['steward-order-summary-'+linkedStewardOrder(link.href)].textContent,
                 'Council turn (6 December)');
  } else {
    assert.equal(link, undefined);
  }
}
''')

    def test_links_follow_the_selected_rooms(self):
        test_steward_desk.StewardDeskTests().run_js(r'''
const orderLinks=()=>all(root).filter(node=>node.id?.startsWith('steward-order-work-'));
const destinations=['council','door','workshop','counting','assay','chronicle','counting','door','door','counting','gallery','workshop'];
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
                'rooms-again--29-november-2026','keep-the-run-light--20-november-2026','house-time--5-december-2026',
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
