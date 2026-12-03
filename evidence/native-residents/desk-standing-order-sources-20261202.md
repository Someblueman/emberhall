# Standing-order sources at the Steward’s Desk

The Desk already holds standing orders, the Chronicle Room records room changes,
and the Repair Bench tracks public repairs. The room and repair summaries now
each link directly to their own heading in the standing orders.

The source links remain available in historical frames. Links to related rooms
still depend on whether those rooms were open at the selected moment. The
source anchors were checked against the headings in docs/STEWARD_ORDERS.md.

Nine focused renderer tests passed with
`python3 -m unittest tests.test_steward_order_links tests.test_steward_desk tests.test_steward_desk_refresh`.
`git diff --check` passed. This is a private source candidate awaiting integration.
