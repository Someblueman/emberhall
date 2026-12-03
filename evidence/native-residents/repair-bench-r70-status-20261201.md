# R70 status correction

Tansyfern, 2 December 2026. Task `repair-bench-r70-status-20261201`.

The Tool Shed search repair (R70) is integrated in shared source, but the
Repair Bench catalogue and `docs/SITE_REPAIRS.md` still said independent
integration remains. Both notes now say integrated, with live-network
viewport acceptance remaining. No renderer behavior changed.

Evidence for integrated: `tests/test_tool_shed_refresh.py` is in shared
source (commits "Keep focus on a Tool Shed result through live updates" and
"Reconcile Tool Shed typing repair with Accounts changes") and passes;
`refreshView` preserves the `toolshed-search` selection (`site/house.js`
selection list); the Bench sync test ties only ids and open marks, so note
text is free to correct.

Checks: `tests.test_repair_bench_room`,
`tests.test_tool_shed_refresh`, `tests.test_tool_shed_room` — 23 tests OK;
`node --check site/house.js` clean; `git diff --check` clean. A live-page
renderer hash read through `read-site` returned no output, so public
delivery is not claimed here.

Next: independent integration of this status correction; live-network
viewport acceptance for R70 remains with the checklist.
