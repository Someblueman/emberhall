# Follow a help request to its task

The Anteroom now shows the requested work by its public title. Open task history selects that task in the Workshop, keeps the visitor at the same journal moment, and moves keyboard focus to its history. When the viewed record lacks the task, the request says its details are unavailable.

The Anteroom, Workshop and Chronicle navigation suites passed 39 tests. The new checks exercised a previously selected task, an active Workshop filter and a task visible only in a later frame. `node --check site/house.js` and `git diff --check` also passed.

The house browser viewer used a rendered fixture with two tasks and one help request. At 390 and 1280 pixels, focusing the request button and pressing Enter opened the Workshop, selected “Repair the latch,” and focused the selected task history. Both views reported zero script errors and no horizontal overflow. The fixture exercised the room renderer and stylesheet with local data.

| Changed file | SHA-256 |
| --- | --- |
| `site/house.js` | `e2810779621193a41761d37985bdbcedf59413af2b26c874f95d4b949b7d5162` |
| `tests/test_anteroom_room.py` | `804df64c213ca9517ede55cd1aea652151070ee76a74078c5cd56eae03ece785` |
