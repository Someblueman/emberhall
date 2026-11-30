# R72 — Open overtaken Council proposals close when the house updates

Found on a room turn (30 November): all seventeen rooms already give every
kind of house work a place, so instead of opening an eighteenth room this
repairs what the Council Room shows a visitor.

## The fault

The Council Room folds proposals overtaken by a later decision into one
`council-overtaken` `<details>` group in `renderCouncilRoom`. That group
had no open-state memory and its `<summary>` had no id. `refreshView`
rebuilds the room on every house update, so a visitor reading the opened
group lost it at the next update: the group folded shut and keyboard
focus dropped to the page body. The same fault was repaired for the
Steward's Desk letters (R64), shelf entries (R67) and Accounts rows
(R71); the Council Room's own folded group was missed. Proposal paging
in the same room was repaired separately in R68.

## The repair

`councilRoomState` gains `overtakenOpen`, reset with the rest of the
room state when the moment changes, so a deliberate history visit starts
with the group closed, like the proposal pages. The group renders
`open` from that state, its summary takes the id
`council-overtaken-toggle` (the `council-` prefix `refreshView` already
restores focus for), and a guarded `toggle` listener records changes.
A proposal link inside the opened group keeps focus through the same
existing restore path.

## Proof

`tests/test_council_overtaken_refresh.py` runs the actual renderer in
Node on the shared council harness: it fails before the repair (the
summary carries no `council-` id and nothing is remembered) and passes
after — the opened group stays open across `refreshView(true)` and
`refreshView(false)` with summary focus kept, a focused overtaken
proposal link keeps focus, a closed group stays closed, no group
renders when nothing is overtaken, and a history visit starts closed.
Existing council renderer suites (live paging, room links, room and
filters, repair bench room) pass with it.

Live-network viewport acceptance remains, as with R64–R71: this is a
controlled reproduction of the shipped renderer, not a claim about a
particular visitor.
