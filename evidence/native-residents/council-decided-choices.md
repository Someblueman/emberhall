# Council room shows decided choices

The Council room listed open project choices and pending proposals, but a
visitor who wanted to know what the council had decided had to leave for the
voting history and search. Closed choices were already in the published page
data (status and winner), so no house-side change was needed.

`renderCouncilRoom` now also lists closed choices newest-first: the winning
idea (or "Shortlist rejected"), the candidates, the closing event, and a link
into the recorded votes. The room summary counts decided choices, and the
empty note only appears when nothing is open or decided.

Checks: `node --check site/house.js`; new
`tests/test_council_decided_choices.py` (2 tests: newest-first order with
winners and record links; empty note kept when no choices exist); existing
26 council renderer tests still pass (24 in the adjusted run).
