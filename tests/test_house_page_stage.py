"""Unit tests for the shared house-page Node renderer test stage."""

from pathlib import Path
import shutil
import unittest

from tests.house_page_stage import (
    DEFAULT_HOUSE_JS,
    STAGE_JS,
    execute_stage,
    run_node_with_stage,
    run_stage,
)


@unittest.skipUnless(shutil.which("node"), "Node executes the shared renderer stage")
class HousePageStageTests(unittest.TestCase):
    def test_is_connected_follows_real_tree_attachment(self):
        run_stage(r'''
const host = mount('panel');
assert.equal(document.body.isConnected, true);
assert.equal(host.isConnected, true);

const detached = document.createElement('details');
const summary = document.createElement('summary');
detached.appendChild(summary);
assert.equal(detached.isConnected, false, 'newly created element is disconnected');
assert.equal(summary.isConnected, false, 'child of disconnected element is disconnected');

host.appendChild(detached);
assert.equal(detached.isConnected, true, 'appending to a mounted host connects element');
assert.equal(summary.isConnected, true, 'descendant inherits attachment');

host.replaceChildren();
assert.equal(detached.isConnected, false, 'replaceChildren detaches old children');
assert.equal(summary.isConnected, false, 'descendant detaches with its parent');

const kept = document.createElement('div');
host.appendChild(kept);
assert.equal(kept.isConnected, true);
kept.remove();
assert.equal(kept.isConnected, false, 'remove() detaches node');
''')

    def test_get_element_by_id_searches_only_connected_tree(self):
        run_stage(r'''
const host = mount('shelf');
const card = document.createElement('section');
card.id = 'card-alpha';
assert.equal(document.getElementById('card-alpha'), null, 'detached element is not found');

host.appendChild(card);
assert.equal(document.getElementById('card-alpha'), card, 'connected element is found');

card.setAttribute('id', 'card-beta');
assert.equal(document.getElementById('card-alpha'), null, 'old id is no longer matched');
assert.equal(document.getElementById('card-beta'), card, 'updated id is matched');

host.replaceChildren();
assert.equal(document.getElementById('card-beta'), null, 'detached element disappears from getElementById');
''')

    def test_duplicate_ids_are_detected_across_surfaces_and_on_redraw(self):
        result = execute_stage(r'''
const surfaceA = mount('surface-a');
const surfaceB = mount('surface-b');
redraw(() => {
  const first = document.createElement('summary');
  first.id = 'shared-summary';
  surfaceA.appendChild(first);
  const second = document.createElement('summary');
  second.id = 'shared-summary';
  surfaceB.appendChild(second);
});
''')
        self.assertNotEqual(result.returncode, 0, "redraw must fail on duplicate ids across surfaces")
        self.assertIn("shared-summary", result.stderr)

    def test_duplicate_id_check_ignores_detached_nodes(self):
        run_stage(r'''
const surfaceA = mount('surface-a');
const surfaceB = mount('surface-b');
const oldNode = document.createElement('summary');
oldNode.id = 'reused-id';
surfaceA.appendChild(oldNode);
assertUniqueIds();

redraw(() => {
  surfaceA.replaceChildren();
  const replacement = document.createElement('summary');
  replacement.id = 'reused-id';
  surfaceB.appendChild(replacement);
});
assert.equal(oldNode.isConnected, false);
assert.equal(document.getElementById('reused-id').parentElement, surfaceB);
''')

    def test_dataset_attributes_classlist_and_selectors_stay_synced(self):
        run_stage(r'''
const host = mount('room-nav');
const view = document.createElement('section');
view.className = 'page-view';
const details = document.createElement('details');
details.dataset.shelfKey = 'idea:demo';
const button = document.createElement('button');
button.classList.add('primary');
button.textContent = 'Open';
details.appendChild(button);
view.appendChild(details);
host.appendChild(view);

assert.equal(details.getAttribute('data-shelf-key'), 'idea:demo');
assert.equal(details.tagName, 'DETAILS');
assert.equal(details.tag, 'details');
assert.equal(findOne('details[data-shelf-key]'), details);
assert.equal(findOne('details[data-shelf-key="idea:demo"]'), details);
assert.equal(findOne('#room-nav button'), button);
assert.equal(findOne('.page-view:not([hidden])'), view);
assert.equal(button.closest('details'), details);
assert.equal(button.classList.contains('primary'), true);
assert.equal(button.getAttribute('class'), 'primary');

view.hidden = true;
assert.equal(view.hasAttribute('hidden'), true);
assert.equal(findOne('.page-view:not([hidden])'), null);
view.hidden = false;
assert.equal(view.hasAttribute('hidden'), false);
assert.equal(findOne('.page-view:not([hidden])'), view);

details.open = true;
assert.equal(findOne('details[open]'), details);
details.open = false;
assert.equal(findOne('details[open]'), null);
''')

    def test_focus_resets_when_focused_element_is_detached_and_refuses_detached_focus(self):
        run_stage(r'''
const host = mount('parlor');
const input = document.createElement('input');
input.id = 'filter-box';
focus(input);
assert.equal(document.activeElement, document.body, 'detached node cannot take focus');

host.appendChild(input);
focus(input, {preventScroll: true});
assert.equal(document.activeElement, input);
assert.deepEqual(input.focusOptions, {preventScroll: true});

input.setSelectionRange(2, 4, 'forward');
assert.equal(input.selectionStart, 2);
assert.equal(input.selectionEnd, 4);
assert.equal(input.selectionDirection, 'forward');

host.replaceChildren();
assert.equal(document.activeElement, document.body, 'detaching focused subtree returns focus to body');
''')

    def test_toggle_helper_supports_immediate_and_deferred_delivery_and_stale_callback(self):
        run_stage(r'''
const host = mount('shelf');
const details = document.createElement('details');
host.appendChild(details);
const seen = [];
details.addEventListener('toggle', () => seen.push({open: details.open, connected: details.isConnected}));

toggle(details, true);
assert.equal(details.open, true);
assert.deepEqual(seen, [{open: true, connected: true}]);

toggle(details, false, {deliver: false});
assert.equal(details.open, false);
assert.equal(seen.length, 1, 'deferred toggle has not fired yet');

host.replaceChildren();
deliverToggle(details);
assert.deepEqual(seen[1], {open: false, connected: false});
''')

    def test_loads_unmodified_house_js_and_runs_real_renderer(self):
        self.assertTrue(DEFAULT_HOUSE_JS.is_file())
        self.assertTrue(STAGE_JS.is_file())
        run_stage(r'''
assert.equal(typeof run('renderRecentWork'), 'function');
assert.equal(typeof run('shelf'), 'function');
assert.equal(typeof run('preserveRefreshPosition'), 'function');
''')

    def test_run_node_with_stage_allows_custom_create_stage_options(self):
        result = run_node_with_stage(r'''
const stage = createStage({ source: HOUSE_JS, locationHash: '#projects-view' });
assert.equal(stage.window.location.hash, '#projects-view');
assert.equal(typeof stage.run('showViewForHash'), 'function');
''')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_async_scenarios_and_event_bubbling_work(self):
        run_stage(r'''
const host = mount('shelf');
const btn = document.createElement('button');
btn.id = 'reset-btn';
host.appendChild(btn);

const seen = [];
host.addEventListener('click', ev => seen.push(['host', ev.target.id, ev.currentTarget.id]));
btn.addEventListener('click', ev => seen.push(['btn', ev.target.id, ev.currentTarget.id]));
btn.click();
assert.deepEqual(seen, [
  ['btn', 'reset-btn', 'reset-btn'],
  ['host', 'reset-btn', 'shelf'],
]);

const toggled = [];
const details = document.createElement('details');
host.appendChild(details);
host.addEventListener('toggle', () => toggled.push('host'));
details.addEventListener('toggle', () => toggled.push('details'));
toggle(details, true);
assert.deepEqual(toggled, ['details'], 'toggle events do not bubble');

const value = await Promise.resolve(42);
assert.equal(value, 42);
''')


if __name__ == "__main__":
    unittest.main()
