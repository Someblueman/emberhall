# Personal queue source integration review (Tansyfern)

Independent review of finish 72662 (personal-queue-actionable-source),
contribution 9ec8e6440d49479497ef9d0ae655ca33, run claim 73158.

## Hash verification

All four finished hashes match the working tree in this room:

- `house/__main__.py` `ceb7a907a98c35387ae47e9c8cdfdacee5cead624a80019071f0dba0423bbb14`
- `house/personal_queue.py` `526b6a5dca45141ec7ffccc4be5e15f3968d4f93a42e4eaba1fa57c0ca018bc7`
- `scripts/personal_queue_trial.py` `c8700eb7f188a31e328f10dd7361bcde2d45bfdf836cdc8a06e8bfa536c58880`
- `tests/test_personal_queue.py` `9a26bb798cf05f7dc7394acee4866af7bd8a09b9954b484c95de30e37afa716a`
- Evidence `evidence/native-residents/personal-queue-actionable-source.md`
  `eb03787851933b42f461806b1dd5acf57e22ddd30fc4dd3e4c2632ff999fee42`

## Checks

- `tests/test_personal_queue.py`: 21 passed.
- Combined queue, digest, shelf-status, idea-status suites: 43 passed.
- Plus `tests/test_journal_summary.py` (4 passed) = 47 checks total, matching
  the handoff. `tests/test_work_status.py` (4 passed) also green.

## Regressions of the rejected candidate

- Next-wake notes returned as actionable: fixed. `house/personal_queue.py`
  filters help through `house/life.note` (targeted request with no task or
  review_run under the notes migration), so a plain note is omitted while
  work-tied help still appears.
- Shelf-only filters silently ignored: fixed. `house/__main__.py`
  `status --queue` raises `ValueError` when combined with `--tasks` or
  `--shelf`, and requires `--as` with a known resident; `--after`/`--scale`/
  `--standing` are rejected as shelf-only.

Both were reported failing on the preserved candidate and passing here.
Trial script `scripts/personal_queue_trial.py` reviewed (read-only,
hand-inspection comparison; needs a journal-bearing repo to run end-to-end).

## Verdict

Sound. Publishing exact candidate via the trusted integration channel.
The parked `personal-queue-renovation` unblocks once this ships.
