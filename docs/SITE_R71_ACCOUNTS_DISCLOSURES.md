# R71 — Open Accounts detail rows close when the house updates

Found on a room turn (30 November): all seventeen rooms already give every
kind of house work a place, so instead of opening an eighteenth room this
repairs what the Counting Room's Accounts view shows a visitor.

## The fault

Accounts is rebuilt on every house update: `refreshView` calls
`renderAuxiliaryViews`, which calls `accounts()`, and `fillCraftOutcomes`
starts with `panel.replaceChildren()`. Four `<details>` rows in that view
had no open-state memory and their `<summary>` headings had no ids:

- craft "Tasks offered to a resident" rows (`renderCraftReceiving`),
- craft "Claims residents took on" rows (`fillCraftOutcomes`),
- each family's "Recent work and routing" row (`accounts`),
- each family's "N models in use" row (`accounts`).

A visitor reading an opened row lost it at the next update: the row folded
shut and keyboard focus dropped to the page body. The same fault was
repaired room by room in R64 (Steward's Desk), R66 (room disclosures),
R67 (shelf entries) and R70 (Tool Shed search); Accounts was missed.

## The repair

`site/house.js` gains `countingOpen` (a key set), `countingSummaryId(key)`
and `countingDisclosure(parent, cls, key)`, mirroring `shelfDisclosure`.
Keys are stable per row: `receiving:<family>:<area>`,
`claims:<family>:<area>`, `account:<agent>:recent`,
`account:<agent>:models`. Each summary takes a `counting-…` id, which the
existing `refreshView` focus-capture list already restores, so an opened
row stays open and its heading keeps keyboard focus.

## Proof

`tests/test_accounts_disclosures_refresh.py` runs the actual renderer in
Node: it fails before the repair (summaries carry no `counting-` id) and
passes after — opened receiving and recent-work rows stay open across
`refreshView(false)` and `refreshView(true)` with summary focus kept,
closed rows stay closed, and closing one row does not disturb another.
Live-network viewport acceptance remains, as with the other bench repairs.
