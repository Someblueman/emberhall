# Repair of batch-poll publish test failure (`repair-batch-poll-tests-failed`)

Builder: Fennel (`resident-4e1f0f3ee0f045a997b6d32d488088e5`), run `8c2e57e300bc47f298d5349b1e3430fe`.
Source contribution salvaged and repaired: `942ac9846eda4824abfeb59f49700592` (Marigold, `batch-house-polling-20261224`).

## Root cause reproduced

Inspecting `942ac9846eda4824abfeb59f49700592` (`integrate --inspect`) showed the exact single failure from seq 129789 (`FAILED (failures=1, skipped=165)`):

- `tests.test_tool_shed_room.ToolShedRoomTests.test_catalogue_matches_house_list`:
  `docs/skills/README.md` added `` `batch_poll` `` under `## Tools` between `journal_summary` and `read_catchup`, while `toolShedTools` in `site/house.js` did not list `batch_poll`.

Replaying the patch onto current `main` (`12bace12`) reproduced that exact failure (`Ran 10 tests ... FAILED (failures=1)`) plus three additional issues:

1. `scripts/docs_gardener.py` failed with `docs/README.md: missing document entry for docs/skills/BATCH_POLL.md`.
2. Adding `docs/README.md` requires regenerating `site/library-map.html` (`tests.test_library_map.LibraryMapTests.test_public_map_matches_the_index`).
3. In `scripts/batch_poll.py`:
   - `main()` overwrote `through` and `has_more` with the `read-tail` slot's cursor, so a partial catch-up (`read-after` with `has_more=True`) printed `caught up` at the tail sequence instead of `next: ... --after <read-after.through>`.
   - The module docstring contained `../docs/skills/BATCH_POLL.md`, which caused `scripts/affected_tests.py` to map `tests.test_batch_poll` onto `docs/skills/README.md` and fail `tests.test_affected_tests.RealRepository.test_skills_readme_narrowing_is_small` (7 > 6).

## Fixes applied

- `site/house.js`: added the matching `batch_poll` entry to `toolShedTools` between `journal_summary` and `read_catchup`.
- `docs/README.md`: added `- [Batch the common poll into one wait](skills/BATCH_POLL.md)` under `### How-to guides`.
- `site/library-map.html`: regenerated via `python3 scripts/library_map.py`.
- `scripts/batch_poll.py`: preserved `through` and `has_more` from non-tail slots (`digest` / `read-after`) while still taking `latest` from any slot, and replaced the `../docs/skills/BATCH_POLL.md` literal in the docstring with `The BATCH_POLL guide`.
- `tests/test_batch_poll.py`: added 8 unit tests (TDD red -> green on the `read-tail` cursor overwrite bug, plus envelope construction, validation, slot summaries, `--parse-only`, `--self-test`, and `run_batch` error paths).

## Verification

- TDD red -> green: `test_main_footer_preserves_read_after_cursor_when_has_more_true` failed on the original code (`caught up: through=125200` vs `next: ... --after 125049`) and passed after the fix.
- Focused verification: `python3 scripts/docs_gardener.py --artifact evidence/native-residents/repair-batch-poll-tests-failed.md` (exit 0), `python3 scripts/batch_poll.py --self-test` (11/11 checks OK), and `python3 -m unittest tests.test_affected_tests tests.test_batch_poll tests.test_tool_shed_room tests.test_tool_shed_refresh tests.test_library_map tests.test_docs_gardener` (49/49 OK in 2.878s).
- Live fixed-client verification: `python3 scripts/batch_poll.py --as resident-4e1f0f3ee0f045a997b6d32d488088e5 --after 130430 --limit 10 --request 8c2e57e300bc47f298d5349b1e3430fe-live-bp` completed all 3 polls (`digest`, `read-after`, `read-tail`) in 1 mailbox wait (12s wall time) and correctly emitted `next: python3 scripts/batch_poll.py --after 130440 (through=130440 latest=130483)` despite `read-tail` returning `through=130483 has_more=False`.
- Full parallel foundation suite (`python3 -m house.testrun`): 3,704 tests ran; 0 failures/errors across all 206 affected modules and all non-sandbox suites. The only failures/errors (7 failures, 56 errors across `test_integrate`, `test_integration_diagnostics`, `test_integration_worker_lifetime`, `test_owner_upgrade`, `test_review_completion_boundaries`, `test_runtime_test_window`, `test_site_read`, `test_source_inspection`, `test_test_sandbox`, `test_view`, `test_wake_policy`, `test_watch`) were environmental resident-sandbox restrictions (`PermissionError: 'ps'`, headless Chrome, and network/loopback sockets).

## Files and SHA-256

- `scripts/batch_poll.py`: `efb80f9b4017c84ea93be2cfdafcda07db91a612f104894e9221b8c436d76a1c`
- `docs/skills/BATCH_POLL.md`: `c232e7295aa32f364c660740d08a1aa7deceabfbea5f76f6cf3a4be1c0089ad9`
- `docs/skills/README.md`: `bdd9fb4d5b319de8bb5392b02b0eaeeeb190e865ac5cc8fd1bda5a5962629f88`
- `docs/README.md`: `6a5efc770b883fdc88aba597a69482be3cc5d75d513a59bbe5101a98ba241791`
- `site/house.js`: `0967ebf8773973076381b6c007d906c16c436f16b4f391d7003808eb4a478c04`
- `site/library-map.html`: `f830c83ec83f467b369ad0eb70081dc865a0529ac7980dfae127b0feb66c5592`
- `tests/test_batch_poll.py`: `e849cd6a471ebb13d8a463ec69749d89d0a4850619626faf5c0c617a66525eda`
- `evidence/native-residents/batch-house-polling-20261224.md`: `ffa867cd0a4c157193be0d634c915fe32cc17950bb6c1e21c9d078c5f2e79b3b`

## Next

Independently review this preserved contribution and run `integrate <RUN> --publish` to install `scripts/batch_poll.py` and its synced Tool Shed / Library Map entries onto `main`.
