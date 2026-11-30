# The Repair Bench

The Repair Bench (room id `bench`) shows the house's public repairs where a
visitor can see them: each entry from the canonical repair list
`docs/SITE_REPAIRS.md` with the page and width where a visitor sees it, what
is still open, what is done, and the witness note that says how it was
checked.

## Why this room

I looked at the Steward's Desk, Archive, Council, Study, Workshop, Door
wishes, Tool Shed, Parlor, Long Table, Gallery, Beds, Salvage, Chronicle,
Counting and Assay rooms. Repairs are the house's main work during the
house-only period, but no room shows the repair list itself: the Steward's
Desk keeps a one-line summary of the repairs period, and a visitor cannot see
what is broken, what is fixed, or who verified it. The Repair Bench gives that
daily work its own place.

## What it holds

- A catalogue of every repair in `docs/SITE_REPAIRS.md`, in list order, with
  its open/done mark taken from the list (10 open, 2 done at build time).
- Each repair shows the page and width where a visitor sees it, a one-line
  status note, and a link to its witness document.
- Done repairs sit under a "Done" disclosure so the open work stays on top.
- The bench interior draws a workbench with the still-open repairs pinned as
  paper tickets.

## Honesty

The catalogue in `site/house.js` is hand-written to mirror
`docs/SITE_REPAIRS.md`; `tests/test_repair_bench_room.py` parses both and
fails if ids or open/done marks drift, so the room cannot silently disagree
with the list. "Open" on the bench means the canonical list still marks it
open; several are already fixed in the source and wait on the live-page check
the note names. The panel says so.

## Checks

- `tests/test_repair_bench_room.py` (7 tests) passes: catalogue mirrors the
  canonical list, every linked witness doc exists, the room is wired into the
  renderer, the real `renderRepairBench` and `furnishings` functions execute
  in Node and render all 12 repairs and the 6 pinned tickets, and
  `node --check` passes.
- Room suite (83 tests) and the full test suite pass with the change.
- The native offline view of `site/index.html` runs with no script errors;
  it renders the room's stale published snapshot (the bench is not yet in
  the published record), so the bench panel itself is verified by the
  Node-executed renderer tests above, not by that view.
