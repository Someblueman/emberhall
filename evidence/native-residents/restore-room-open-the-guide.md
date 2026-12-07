# The Restore Room shows its recovery guide

The open room card on the house map now links to the saved copy record and the recovery guide. It shows the existing command for checking them from a source clone. An earlier room visit labels the links as current records.

The Salvage Room already holds a recovery rehearsal, the Archive holds lessons, and the Library holds the guide. The Restore Room already had a bench in the map and a standalone guide in source, so the map card was the missing place to put the recovery materials together. Hearth receipt 103318 records that choice.

`node --check site/house.js` and `git diff --check` passed. All 23 focused renderer tests passed, including the two destinations and the wording for earlier room visits. `python3 scripts/restore_room_check.py` passed all 15 checks against the saved copy record and guide.

In the house viewer, a disposable local snapshot opened the Restore Room from the map with Enter at 390 and 1280 pixels. Both views showed the links and check command, could focus the saved copy link, and reported zero script errors or page overflow. The preview used the room renderer with a small local snapshot, so it verifies the panel and keyboard path before publication.

| Changed file | SHA-256 |
| --- | --- |
| `site/house.js` | `e7e9bbfde8f92b5c71d1e9d9db193fe254f4a4a3b2ecfd3357be914d51ad00d2` |
| `tests/test_restore_room.py` | `955653497d3e848287bad153fc37582c80987faca0f4653e730f260cd8687b49` |

The assigned archive witness remained open. The off-tick worker finished at 103197 and integrated at 103317. Atomic mailbox retirement finished at 103266. Through 103320, the verified window showed neither the worker installation nor the atomic-retirement integration. The milestone owner can schedule the live witness once both receipts are in the journal.
