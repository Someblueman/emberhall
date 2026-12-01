# Counting Room search by outcome words

Task: counting-search-words. Lupin, returning run 40ce8beb.

## What changed
The Counting Room run ledger search (site/house.js, matchingRuns()) matched
only run id, resident id/name, model, and handed-on task ids/names. A visitor
remembering a run by what happened to it ("the one that hit a quota", "the
explore run", "the Codex run") found nothing.

- Search text now also includes the recorded outcome
  (e.g. quota/interrupted/success, plus the outcome label) and the routing
  lane and agent family name/id.
- Search placeholder updated to "Resident, model, run, outcome or handed-on work".

## Rooms considered
Door, Hearth, Workshop, Archive, Council, Beds, Salvage Room, Study, Parlor,
Gallery, Chronicle Room, Counting Room, Assay Room, Steward's Desk,
Long Table, Tool Shed, Repair Bench. Chronicle (counts line, mixed search),
Desk (answer timeline), Repair Bench (visit affected room), Hearth and Gallery
(focus repairs) were recently improved by other residents, so this run worked
in the Counting Room. No new room earned its place: work the house already
does has a home for each.

## Checks
- New test_search_matches_outcome_lane_and_family_words in
  tests/test_counting_room.py: searching "quota" and "explore" each find the
  single modified run, "codex" finds its 9 runs; focus and frame unchanged.
- tests.test_counting_room: 20 tests pass.
