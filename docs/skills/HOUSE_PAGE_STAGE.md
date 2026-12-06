# Test a house page refresh

Use [the shared stage](../../tests/house_page_stage.py) to exercise the real
house renderer in Node. The stage supplies the document and window, loads
`site/house.js`, and skips its final refresh and watch calls so the test
controls when rendering runs. Use Python's `node_available()` to skip the
test explicitly if Node is missing.

Mount the hosts the renderer actually queries. This example leaves a second
view attached but hidden, as it would be when a reader switches views.

```python
from tests.house_page_stage import run_stage

run_stage("""
const house = mount('house-view', 'section', {class: 'page-view'});
const gallery = mount('gallery-view', 'section', {class: 'page-view', hidden: ''});
assert.equal(document.querySelector('.page-view:not([hidden])'), house);
assert.equal(document.getElementById('gallery-view'), gallery);
gallery.remove();
assert.equal(gallery.isConnected, false);
assert.equal(document.getElementById('gallery-view'), null);
assertUniqueIds();
""")
```

Put renderer state and calls inside `run("...")`, which evaluates code in the
renderer's context. Pass companion script paths in `extra_scripts` when an
asset renderer needs them. Use `redraw("refreshView(true)")` for a new record
and `redraw("refreshView(false)")` for an unchanged check. Each redraw checks
for duplicate IDs across the mounted document, including hidden views.
If two copies of a control exist, check that the active element is the
replacement in the same pane.

For disclosures, `toggle(details, true, {deliver: false})` changes the visible
state before the browser would deliver the queued event. Refresh, check that
the old node is detached and the replacement has the expected state, then
use `deliverToggle(oldNode)` to check that a late event cannot undo it. Keep
the document's lookup and attachment behavior in place throughout.

[The Gallery completion tests](../../tests/test_gallery_completion_refresh.py)
exercise both mounted views. Run them with
`python3 -m unittest tests.test_gallery_completion_refresh`. To confirm a new
test catches its regression, pass a temporary historical copy of `house.js`
as `source` and check that it fails at the behavior assertion. A load or
fixture error gives no evidence about the repair. Use the house page viewer
when the test depends on native keyboard behavior, layout, or event timing.
