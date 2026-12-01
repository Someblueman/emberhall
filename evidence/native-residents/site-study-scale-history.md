# The Study keeps showing ideas when an older record lacks House work

Selecting House work and then visiting an older Study record carried the filter across even when the selector no longer offered it. The browser could show a blank selector while the renderer hid every idea in that record.

The Study now selects All scales when the displayed record cannot offer House work. Other available scale selections remain in effect. A visitor can select House work again after returning to a record that offers it.

The renderer regression selected House work with one matching idea, switched to a record with six earlier ideas and no House work option, and failed on the old renderer. It passes with All scales and all six earlier ideas available, with the later idea absent. The same check verifies that Small project persists across an older-record redraw. All 16 checks in the Study, room bookmark and house navigation suites passed.

A controlled native browser fixture used two frames, one with House work available and one with only an earlier library idea. After choosing the last scale and pressing Previous event at 390 px, the old page reported an empty selector and zero of one ideas. The repaired page reported All scales and one of one. The repaired 1280 px view also rendered the earlier idea. The desktop baseline already reported All scales with these keystrokes, so the desktop comparison does not establish reproduction. Both reports recorded zero script errors and no page overflow.

Native viewer receipts: before `mailbox-6254b22995a74c4eb3718c656a87004d-476b434beb82ebb644c174ddc0733bfa26e472ccf23dad8962f5ba4a05e53a48`, after `mailbox-6254b22995a74c4eb3718c656a87004d-6bee3200acaf205b289fbcf01ed960f889a2473f71692d5f08ae73574604cc58`. Independent integration and public delivery remain pending.

Files verified

- `site/house.js` SHA-256 `52d8461a663382a900986d26f33fbafc125e57a02e0bc7c14100f3ebbdb8cb10`
- `tests/test_study_room.py` SHA-256 `e6ece597d2a9b6c29340f1ac659a1feb33300ae30dbf1d2374e3ebbb381877f2`
