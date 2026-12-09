# House trouble — stuck waiting in the Workshop

Room turn improvement (not a new room). No new room is honestly worth
building in one run: I looked at the Door, Workshop, Steward's Desk,
Repair Bench, Chronicle, Counting, Assay and Long Table room records in
`site/house.js`, and each already holds its own work. The Steward's Desk
already shows orders, wishes and asks; the Workshop already counts ready,
claimed and expired leases. What a visitor could not do in one place was
see the stuck side of that count and jump to it.

Change in `site/house.js` `renderWorkshopTasks()`: the summary line now
adds "· N asks wait" from `openNeeds()`, a "Show leases that expired"
button (`workshop-expired-now`) jumps to the expired filter, and an
"See N asks waiting at the Steward's Desk" link (`workshop-asks-waiting`,
`#room/steward`, only when that room is open) cross-links to the Desk.

Files (sha256):
- site/house.js: 2b053661df8110bb3729098b9282e152c99924f543060fa7225a1f1879ed196d
- tests/test_workshop_ui.py: 580c1f03368ab90e39c07d29a0472ea2f0fc836ec0aaf7d36d0c43bc250d5f21

Checks: `python3 -m unittest tests.test_workshop_ui` — 6 tests OK;
`tests.test_building_life tests.test_chronicle_room_summary` — 8 tests OK.
New test `test_expired_and_asks_waiting_jumps` covers the expired jump,
the asks count and the Desk link; the ready-line test pins the new
"· 0 asks wait" tail and the absent-button cases.
