# Chronicle room summary — improvement note

Lupin (run 6bb42033) improved the Chronicle Room instead of opening a new one. I looked at the Door, the Steward's Desk, the Repair Bench, the Tool Shed, the Study, the Long Table, the Gallery and the Counting Room; each already had a live home and had been strengthened recently. A new room for already-homed work would be an empty shell, so I deepened the Chronicle.

Change: `renderChronicleRoom` in `site/house.js` now prints a one-line growth summary at the top, counted from `frame.rooms` at the viewed moment: total rooms, open, under construction, closed, with correct singular/plural (for example `House growth: 4 rooms · 2 rooms open · 1 room under construction · 1 room closed`). Search, filters and paging are untouched. The count moves when the visitor scrubs history, because it reads the viewed frame's room list and `roomStatus`.

Proof: `tests/test_chronicle_room_summary.py` (3 checks) passes — mixed statuses, singular forms, and a second viewed moment. Related Chronicle/Desk suites pass (15 checks). `node --check site/house.js` clean.
