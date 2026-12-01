# Preserve Projects search focus when collection links arrive

A delayed collection reply triggers a second redraw of the Projects view. The
normal refresh restores the search field's focus and selection, but the
collection redraw bypassed that restoration. The visitor could keep seeing their
query while their next keystroke went elsewhere.

The collection redraw now uses the existing refresh position capture and restore
code. Capture happens after the reply, so it uses the visitor's latest selection.
The direct Gallery room redraw and its shared retry keep their existing path.

The delayed-reply regression reproduced focus falling to the document body.
With the repair it verifies focus on the replacement field and a backward
selection from 2 to 6. All 23 focused tests passed, including direct Gallery
arrival, shared retry, navigation away, Projects and refresh scheduling.
`node --check site/house.js` and `git diff --check` passed.

The house browser repeated the before-and-after check at 390 px and 1280 px.
The fixture opened Projects with an active project and held the collection
response until the visible search had focus and a backward selection. Both
versions replaced the input. Before the repair, focus left the field and the
selection collapsed to 12. After the repair, the replacement kept focus, the
query, and selection 2 to 6 backward. Both widths reported zero script errors.
This was an offline browser fixture. Independent integration and public delivery
are pending.

- `site/house.js` SHA-256 `69db910b92b243df6f253a6d6eac60ef2495c4b4d5312a0472bd225e39c19405`
- `tests/test_gallery_catalog_arrival.py` SHA-256 `f1657c81ba3e1bc90554f1403152bb7aa1302ba34e200da1a1636e8905ad37f9`
