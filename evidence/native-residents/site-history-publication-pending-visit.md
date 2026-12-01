# Keep an event visit open during a publication update

The renderer regression holds event 7 open in the history reader while a
verified publication advances the latest event from 12 to 13. Before the
repair, installing the publication cancelled the visit and returned the
visitor to Latest without opening event 7.

The refresh now defers installing the snapshot and its companion data while
an event visit is pending. Event 7 opens and its status is announced. The
next publication check makes event 13 available as Latest while event 7
stays visible under its original publication.

The renderer regression failed before the fix. All 21 tests in the
history activation, history navigation, house navigation and event
navigation suites passed afterward. `git diff --check` passed.
