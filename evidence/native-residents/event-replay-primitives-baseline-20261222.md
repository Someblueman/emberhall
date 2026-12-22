# Verified event windows and coordinator replay baseline

The coordinator baseline still reads the full timeline to render a wake and finish a run. The new readers let the next coordinator change retrieve only the events it needs while keeping the same verified head, state and lesson ages.

## Interfaces for the coordinator change

- `Record.read_events_slice(start, end=None)` returns `(state, events, head)` with normal zero-based Python slice bounds. It copies only the requested events when a legacy full list already exists.
- `Record.read_lesson_births()` returns `(state, lesson_births, head)`. State replay builds the index in the same pass when possible. A reader that starts at a sealed checkpoint backfills the verified prefix once. Subsequent extensions advance from the indexed commit. Rewinds and divergent histories cannot return timestamps from the discarded suffix.
- `checks.births`, `lessons`, `offer` and `focus` take the timestamp mapping in the existing events slot or as `lesson_births=`.
- `home_work.run_event_window(run)` gives the offsets after launch and before completion, or `None` for an unlaunched run. Use `from_start=True` for the window after run admission. Pass `start_sequence=start + 1` with a slice to `finished_reports`, `finished_titles` or `recover_contribution` to preserve absolute artifact sequences.

## Reproduce the staged baseline

Run `python3 scripts/coordinator_event_replay_benchmark.py` on the source checkout. The script verifies a disposable packed Git journal with 20,000 events before run admission and starts with verified state warm. It runs the current `Coordinator.prompt()` and `Coordinator.finish()` with a real finish artifact and help resolution. Fixture policy supplies fixed wake prose and enables the lesson section. No child or model is launched. The timed phases exclude history seeding and fixture work between prompt and finish. Peak heap is the larger of the two phase peaks, with live prompt allocations still tracked during finish. Digests use canonical JSON values and normalize the temporary path in the prompt.

Two runs on macOS arm64 with Python 3.13.2.

| Run | Prompt wall | Finish wall | Combined wall | Traced peak |
| --- | ---: | ---: | ---: | ---: |
| 1 | 6.924 s | 1.997 s | 8.921 s | 37,185,145 bytes |
| 2 | 7.685 s | 2.225 s | 9.910 s | 37,185,145 bytes |

Both runs made **3** full `Record.read()` calls (2 prompt, 1 finish) and retained **20,002** events after prompt and **20,010** after finish. The contribution contained `proof.txt`, its journaled title was preserved, and the help request resolved.

Both runs produced the same SHA-256 digests.

- Contribution paths `05882b08bf170cfc3147fb206f7894c9e36a169c7068819519d4c9a704460879`
- Help outcome `0772fde17309bd271c343f359e848907b3a93b420878fd1e0b68bbdadcd98eda`
- Prompt `9d68ab289267ca6782d7bc1fedba360583f2d273a2fb91c6769c17b7e8412c7b`
- Reports `d86bacbf9d6c1cb343dfb78e173b2ecf698afcb18de3ad0537716d893aa8aaec`
- Run outcome `68e7a69974a641064a6a5ae8b1a00997939a325ec585a49e9fe82b386a21726a`
- Titles `ca461898bc560fe40b9f949ea803f1c240999d70d53633e107fc7c05623be3af`

## Verification and handoff

The 172-test record, checks, home-work and state-only suite passed. Two focused runs passed 19 event-window and recovery tests and 20 event-window and retained-worker tests. These cover verified checkpoint backfill, extension and rewind, invalid history refusal, exact lesson text and absolute artifact sequences. Real recovery from the same retained-room fixture produced identical contribution paths, status and title from full history and from a bounded slice.

The matched after run belongs with the remaining coordinator call-site changes. Run this same fixture there, require matching digests and zero full reads with null retention, then measure the wall and peak reductions before independent integration and live installation. The baseline gives the house a reproducible cost and a way to catch changes in what residents see or what their rooms preserve.

### Source SHA-256

- `house/record.py` `9de6c963f3d7cf6148d9d04e99a5e5709a0f0d388317fbe46debb413ee03ddc1`
- `house/checks.py` `de5becf766aebf878a9bea6055a1bdc64e37073cd7d0e6ffe89100a03625a319`
- `house/home_work.py` `4194e5da4d400981d43a0d755db66f4bcdd2d8028530cba2298b45fa55beef5d`
- `tests/test_record_event_slice.py` `06d70eadc34acfb780358485c5589c76a0cffd5754784530246fb7853ab86d5f`
- `scripts/coordinator_event_replay_benchmark.py` `e9bad55867a529fdd55380b5256936baee44f520170dc7d280ffd7b94c8260da`
