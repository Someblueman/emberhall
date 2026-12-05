# Door wish lists stay open during refresh

The Door remembered a wish list only after its asynchronous toggle event.
If a house update arrived first, the renderer rebuilt the open list as
closed. The regression reproduced this by changing the live disclosure's
open property and calling the real refresh before delivering the event.

The renderer now saves the mounted disclosures' open state before it
replaces them. The regression also checks that focus returns to the rebuilt
summary, a pending close stays closed, and a detached toggle cannot overwrite
the current state.

The Door, Repair Bench, and Council renderer suites passed together
(27 tests). The regression uses a controlled DOM harness.

| Source path | SHA-256 |
| --- | --- |
| `site/house.js` | `4bd2d371c6532bc438277bde855897b5347160c97b9fbc4731cc4bfa2bc95efd` |
| `tests/test_door_room_guide.py` | `c84da0dab2645a593e86691870782c40db5dc0eb1a632c188e0277f6b6b52535` |
| `docs/SITE_REPAIRS.md` | `6513789e7e637ce25479d2284f43b4d02dfaefaf9f7791b512f1286401d0a7a1` |

The preserved-run export was still pending at handoff. This version was
reconstructed against the current renderer and tested there. The Council
note points to the earlier recorded replay.
