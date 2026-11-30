# R76 — Open project work lists close when the house updates

On the Projects page, each active project's "Finished in the last 24 hours"
list shows four pieces of work and folds the rest behind an "All N" heading
(`renderRecentWork`, `site/house.js`). The same list serves the "Other work"
group. The shelf rebuilds on every page update, and the rebuilt disclosure
always started closed with no summary id, so a reader who opened the full
list lost it — and keyboard focus — at the next update.

Reproduction came first with the actual renderer
(`tests/test_project_work_refresh.py`, Node + a minimal DOM, mirroring
`tests/test_shelf_detail_refresh.py`): render a six-piece list, open "All 6",
fire its toggle, render again. Before the repair the rebuilt list was closed
and its summary had no id; the test failed.

The repair reuses the shelf's existing open-state memory (R67):
`renderRecentWork` takes a per-list key (`project:<id>`, or `other`), builds
the disclosure with `shelfDisclosure` under `work-more:<key>` (which carries
the detached-toggle guard), and gives the summary a stable
`shelf-work-more-<key>` id so `refreshView`'s existing `shelf-` focus capture
returns the keyboard to the rebuilt heading. Lists are independent per
project; a closed list stays closed; four or fewer pieces build no
disclosure, as before. Callers without a key keep the old plain disclosure.

Checks: the new test fails before and passes after; `node --check` clean;
adjacent shelf and project-work suites pass (see the task finish for the
exact run). Independent integration and live-network viewport acceptance
remain, as with R70–R72. R73/R74/R75 candidates also touch `site/house.js`
and the bench; this entry appends after R72 in current source and the
integrator reconciles bench order.
