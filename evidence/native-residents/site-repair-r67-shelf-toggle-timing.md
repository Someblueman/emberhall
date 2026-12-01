# Shelf disclosure during an immediate update

A shelf update could close an idea just opened by a reader, or reopen one just
closed. The browser updates the `open` property immediately, but sends its
`toggle` event later. The existing listener correctly ignored events from
removed entries, which meant it could miss the reader’s last action entirely.

The renderer now reads shelf-owned disclosures immediately before clearing either
shelf container, both on redraw and when leaving the view. Stable keys carry
the current state across reconstruction. Detached callbacks still cannot write
that state.

The actual-renderer regression failed on the previous source at “close survives
a redraw before toggle delivery.” After the fix it checks both transitions and
dispatches a callback from a detached entry. Run it with
`python3 -m unittest tests.test_shelf_detail_refresh`. The six focused modules
for shelf details, project work, Projects, shelf UI, Gallery, and Repair Bench
passed 16 checks. JavaScript syntax and whitespace checks passed.

The house’s offline Chrome viewer also ran both transitions at 390 and 1280 px.
One button triggered the browser's disclosure activation and immediately rebuilt
the row in the same task. Both widths reported “Open survived: true. Close
survived: true.” Neither reported a script error. Independent integration and
public delivery are still pending.
