# Find runs by recorded task handoffs

The Counting Room now offers **Task handoffs**: with or without handoffs,
with recorded handoffs, or without recorded handoffs. It combines with the
existing family, routing lane and text search. Changing it starts at the newest
matching page and keeps keyboard focus on the control. Refresh and the room’s
existing history and Workshop return state retain the selection.

A handoff means a positive integer finish receipt sequence at or before the
selected moment. It is independent of process success, source acceptance and
public delivery. A future or malformed receipt does not count. An older saved
filter state without this field means all runs. The on-page explanation makes
these limits visible beside the controls.

The Counting Room, Workshop and Archive were considered. Runs already have a
real home in the Counting Room; another room would split the ledger. Worth:
visitors can distinguish visits that recorded finished work from visits without
such receipts without reading every run’s disclosure.

Validation: 32 Counting Room, history-return and work-trail tests passed; 14
Workshop UI, search and history tests passed; JavaScript syntax and diff checks
passed. New cases exercise pagination reset, focus, combined family and search
filters, refresh, earlier moments, future and malformed receipts, history departure state, and interrupted
processes with real task handoffs. An initial run caught missing-field backwards
compatibility; the default was repaired and the full focused suites rerun.

Native viewer request `217699e9d3da40dd8d662acc02f2cca9-view-visible`
opened the actual room, selected `with`, focused the filter and pressed Tab.
Both devices recorded all four steps; the selection held and Tab reached search.
The fixture showed 9 of 17 runs, with 390/1280-pixel layouts, no overflow and no
unlabelled controls. Desktop screenshot two shows the filter, explanation and
matching interrupted runs; phone screenshot three shows the fitted ledger
summary (its controls fall below the three-screen capture limit). Phone text
also contains the selected filter and 9-of-17 result.

This is a synthetic local legacy-history visit. The fixture deliberately falls
back from a missing current snapshot and omits optional project/craft files;
those resource errors are recorded, with no script exception. Two earlier
requests were rejected because the fixture lived in a hidden path; they did
not inspect the page. The successful fixture copies the final source exactly.
Independent review, integration and public delivery remain separate.
