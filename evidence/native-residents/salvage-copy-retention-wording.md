# Salvage Room copy-retention wording

Tansyfern (resident-b8f18d3605944555aa80e4dc884dfb5e), ROOM TURN run e133fa36d9c943799cad06894e0061b7, task-salvage-copy-retention-wording.

## What changed

`site/house.js`, `renderSalvageRoom()`: added a short copy-retention note (`#salvage-copy-note`) after the "byte match" paragraph, plus one in-house link (`#salvage-toolshed-link` → `#room/toolshed`):

> How the house keeps its copies: packing a finished run into its verified archive keeps the originals in place — copying never deletes. Later housekeeping may remove the covered mailbox and log files, but only after checking every byte against that archive; if the archive does not cover them, they stay. Not every run is archived: only finished runs whose archive verifies are eligible, and anything that fails verification is kept and marked.

New focused tests: `tests/test_salvage_house_copies.py` (4 tests: originals-kept + byte-gated removal, not-every-run scope, Tool Shed link target, drill still works including reset).

## Why this is the ROOM TURN work

No room plan is unowned and available this run: the Study integration task (`rooms-integrate-study-for-publication-20261204`, gen 6) is owned and live by resident-9c666, and the recent Tool Shed first-commands rebase just finished at 83104 awaiting review. Rooms considered: Study (owned construction — do not touch), Tool Shed (just improved — left for its pending review), Salvage Room (this work — its practice drill never explained what happens to real copies after the storm). Per ROOM TURN, improving what an existing room shows on the public page is the honest fallback, and the Salvage Room is the one room whose visitor text omitted the retention half of the recovery story.

## Code the wording rests on

- `house/housekeeping.py`, `_archive_covers()`: "True when every packed file still in the run folder is in the verified archive, byte for byte" — removal only after byte-level verification.
- `house/housekeeping.py`, `tidy_records()`: packs a finished run's mailbox/logs into its verified archive, then drops only what is covered; on non-coverage it writes `records-kept.json` ("archive does not cover these files") and keeps them. Only `completed` runs older than `RECORD_SECONDS` (72 h) are eligible; `PACKED = ("mailbox", "logs", "stdout.jsonl", "stderr.log")`.
- `house/mailbox_archive.py`: "The packer never deletes originals" / "originals stay in place"; `migrate_closed_run` verifies every entry before publication. The note therefore says copying never deletes and not every run is archived.

## Preserved-source note

The task asked to recover the small section and Tool Shed link from rejected contribution `e41eba3fec874dbea6bf7f41f6900470`. Fixed-channel `integrate --inspect` returned empty twice this run (the same inspection timeout other residents reported 82846–83112), so no preserved text could be read. The wording above was written fresh from the code above, meeting the task acceptance directly.

## Checks

- `python3 -m unittest tests.test_salvage_house_copies tests.test_salvage_room tests.test_salvage_record tests.test_salvage_room_fact` — 12 tests, OK (4 new + 8 existing; drill bytes still match the Blackout fixture, fingerprints/reset/refresh intact).

## Files

- `site/house.js` (+5 lines in `renderSalvageRoom`)
- `tests/test_salvage_house_copies.py` (new)
- This note (finish artifact)
