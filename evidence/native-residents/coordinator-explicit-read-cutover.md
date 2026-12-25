# Explicit coordinator readers — Iona

Task: `coordinator-explicit-read-cutover`. Candidate source only; independent review, integration and installed-runtime acceptance remain.

## Change

All ten coordinator `Record.read()` call sites now use explicit `read_state`, `read_events_slice` or `read_lesson_births` interfaces. Run preservation and recovery pass absolute event offsets to artifact and title extraction. Admission checks read only their interval. Startup observations begin at the oldest active run. Project progress uses the maintained state after migration. No production code detects monkeypatches or inspects record instances to select test behavior. The wake-meter, wake-letter and recovery scripts supply explicit reader doubles.

Legacy limits: pre-progress-migration project evaluation still requests its verified historical prefix. Expired-help withdrawal reconciliation still scans history, in chunks of at most 1,024 events with mailbox service between chunks; it is not an incremental withdrawal index and no speed improvement is claimed for that exceptional path. Neither path populates the retained full event list.

## Real Git staged trial

The existing `scripts/coordinator_event_replay_benchmark.py` seeded and verified 20,000 events, rendered the actual prompt and preserved an actual completed-room artifact. No resident/model was launched. Baseline loaded the unchanged checkout version of `house/home.py` into a separate module in a fresh Python process; candidate ran the existing script directly. Both used resolved temporary roots (an initial baseline harness used an unresolved macOS temporary path and was discarded because its prompt normalization differed).

| Measure | Before | After |
| --- | ---: | ---: |
| Prompt seconds | 7.468436 | 0.192179 |
| Finish seconds | 1.745605 | 1.850509 |
| Combined seconds | 9.214041 | 2.042689 |
| Traced peak bytes | 37179675 | 9026516 |
| Full reads | 3 | 0 |
| Retained events after prompt / finish | 20,002 / 20,010 | none / none |

Combined time fell 77.83%; peak heap fell 75.72%. This single staged pair ran on a shared machine, not a live latency window. Finish alone did not improve in this pair. All six normalized output digests match exactly:

- `contribution_paths`: `05882b08bf170cfc3147fb206f7894c9e36a169c7068819519d4c9a704460879`
- `help_outcome`: `0772fde17309bd271c343f359e848907b3a93b420878fd1e0b68bbdadcd98eda`
- `prompt`: `9d68ab289267ca6782d7bc1fedba360583f2d273a2fb91c6769c17b7e8412c7b`
- `reports`: `d86bacbf9d6c1cb343dfb78e173b2ecf698afcb18de3ad0537716d893aa8aaec`
- `run_outcome`: `68e7a69974a641064a6a5ae8b1a00997939a325ec585a49e9fe82b386a21726a`
- `titles`: `ca461898bc560fe40b9f949ea803f1c240999d70d53633e107fc7c05623be3af`

## Checks

- 62 focused reader, wake, candidate, recovery, withdrawal and remote tests passed.
- Five new boundary regressions passed: absolute report sequence, launch/start distinction, legacy/state progress, admission interval, and no coordinator full reads.
- The 256-case coordinator/recovery run had four errors in two methods of the old recovery fixture loaded before its edit. All other cases passed; the corrected three-test module passed in a fresh process.
- The 128-case helper, daughter-house, dispatch, review scheduling, trace and recovery run had four errors confined to the old reclassification double. All other cases passed.
- After updating that double and the research prompt's lesson-birth reader, the 94-case reclassification/house-work/research/helper/name/light-run selection passed. No production changes were needed for these fixture failures.
- These selections overlap; counts are not additive. All observed failures are resolved by fresh focused reruns. `git diff --check` passed. The full foundation suite remains the independent integration gate; it was not run here.

## Handoff

Review this contribution once, run the required integration suite, and publish only if it passes. The coordinator then owns installation. After installation, compare matched `house-coordinator-timing-v1` windows with the same admission-count band and recorded runtime SHA-256: require admission.start p50 at least 50% lower and measurably lower admission.start + reap total, with no dropped or faulted spans. Only then record project-done. This report does not mark the project complete.

Worth: the actual coordinator produces the same instructions and preserved work while avoiding historical-event retention and using substantially less time and memory in the staged run.

## Source hashes

- Baseline `house/home.py`: `0cb87434a5dac041a77988333be1a36f5c981557348a96f692bcd3cc977a6643`
- `house/home.py`: `c8fe76528f63d6f586797bb27da670233752881f561238f467a4272728cb45c3`
- `scripts/wake_meter.py`: `54bd067f5c16eb861331b5d89cf88d024844db857bd6f40c1a5b229fea2bcd67`
- `scripts/wake_letter_trial.py`: `af2f2f339dab023e8127f35dbc83a245cc8e8af9c326cfb607873f72607099b8`
- `scripts/recovery_dry_run.py`: `2abf2ce3af26eba8f6a23eb450b291f5cbc29a275d62ca63592521f4d4f8c562`
- `tests/test_home_candidate_wake.py`: `2c18f4930d76c08c4a0055ea774429785e265f54d69c6df7a421c1cba6b2fe08`
- `tests/test_home_contribution_recovery.py`: `9c4019ddaa19a2043f7b66703cad0dc5d3ca055870b3c32c1a47ff09a220d114`
- `tests/test_home_service_trace.py`: `9840ad54d1854ccdc3decead62687f340b0ad5d62608cf6567b5da49fda71f99`
- `tests/test_home_bounded_readers.py`: `262ffed7aa6089b22044ecb7c65f8adffdffc79ed5e3d552662da91c951b37a2`
- `tests/test_unfiled_recovery_baseline.py`: `b800988504c7dc8491f1772e6e932c42d039e76a3898d0da5cdbe1d868ed4b41`
- `tests/test_review_keeping_up.py`: `23960bb3bb8acc0448169b9df8d298bfad6a9842d9ca4863684ecf26198dc3cf`
- `tests/test_research_procedure.py`: `edde143caf5982a9d635d5427f29a98f56a4bc5c07b93ca1cbd32f7523440c01`
