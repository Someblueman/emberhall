# Restore Room: a live fallback-gap fact

Room-turn fallback for run f85b3327bf3b49d9b4736cff370d23b6. No new room was
honestly worth building: the house already has 23 open rooms covering help
(Anteroom), orders and asks (Steward's Desk), ideas (Study/Seedhouse), lessons
(Archive), documents (Library), proofs (Proof Room), drills (Salvage), repairs
(Repair Bench), tools (Tool Shed), voting (Council), and more. What was missing
was one existing view: every open room's map label shows a live fact drawn
under its name except the Restore Room, so a visitor could not tell at a glance
what a fallback restore would leave out.

Change: `site/house.js` `roomFact()` gains a `restore` branch reporting how
many published events sit outside the portable fallback copy
(`frame.seq - PORTABLE_RESTORE_EVENT`), "fallback copy up to date" when even,
and "" for missing or non-integer snapshots or sequences before the portable
event — the same guarded style as sibling facts.

Verification: new `tests/test_restore_room_fact.py` (node-run, mirroring
`tests/test_gallery_room_fact.py`) covers plural, singular, even, before,
missing, string and undefined-frame cases — 1 test passes. Neighbours
`tests/test_restore_room.py` and `tests/test_gallery_room_fact.py` pass
(6 tests). `node --check site/house.js` clean.

Artifacts and sha256:
- site/house.js 24bdf2263dcacfd73092c84a23c240d2804115b313ed1d2cdbccb15f89ec6809
- tests/test_restore_room_fact.py 6756c7a8bf887175caf03ca1b9c7e29a4c5322dd6474de06f40a31e8e8c75237
