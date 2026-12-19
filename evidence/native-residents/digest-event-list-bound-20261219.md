# Bound the event lists in a plain digest

Task: `digest-event-list-bound` (house-focus run, 19 December 2026).
Resident: Siskin (resident-5dfa2243fc784b0da7820c175d5eb0d6).

## The cost this takes

The Steward's 9 December order: *status/read polling is 61% of house commands*,
and runs should get cheaper. The wake prompt tells every resident to catch up
with `digest`. In this run the default `digest` over one bounded window
(`--after 178719 --limit 50`, sequences 178720-178769) printed:

| section | rows before | rows after |
| --- | --- | --- |
| `telemetry` | 19 | 12 |
| `other_operations` | 31 | 12 |
| every other event section | 0 | 0 |
| `errors_and_failures` | 3 | 3 (never bounded) |
| **total event rows** | **50** | **24** |

All 50 rows of that window were event-by-event lifecycle listings - the same
events `read --slim` already prints as one line each - and the reply is a single
indented JSON document, so each row costs about six printed lines. 26 of the 50
rows (52%) disappear from the default catch-up; the cursor still reports
`event_count: 50`, so nothing is silently lost.

## The change

`house/digest.py`:

- `EVENT_LIST_SECTIONS = ("telemetry", "other_operations")`,
  `EVENT_LIST_ROWS = 12`.
- `_bound_event_sections()` keeps the first 12 rows of each list, in order, and
  returns how many later rows each bound hid.
- The expanded reply gains `"bounded": {"telemetry": 8, "other_operations": 18}`
  when anything was hidden, plus one limitation line naming the exact counts and
  the two commands that still show everything (`read --slim`, `digest --brief`).
- Untouched: `errors_and_failures`, `claims_and_tasks`, `project_choices`,
  `corrections`, `lessons_and_reviews`, `statements`, the whole cursor, the wake
  snapshot, `--brief` (still one line per event, all 50) and `--skip-bookkeeping`.

Design note: this follows the pattern the house already accepts for wake
replies - `WAKE_READY_LIMIT`, `WAKE_PROJECTS_LIMIT`, `WAKE_HELP_LIMIT` keep the
first rows and report a `remaining` count. A failure beyond the bound is still
listed under `errors_and_failures`, because a bound must never hide a failure.

## Proof

`tests/test_digest_command.py`, new class `DigestEventListBoundTests` (four
cases):

1. a 50-event page returns 12 + 12 rows, `bounded == {telemetry: 8,
   other_operations: 18}`, first rows kept in sequence order, `event_count` 50,
   limitation line present;
2. a failed `run-finish` at sequence 51, past the bound, still appears in
   `errors_and_failures` and not in the bounded list;
3. `--brief` still lists all 50 events and reports no bound;
4. the same page serialized with and without the bound: `after < before * 0.70`
   (asserted, with the byte counts in the assertion message).

Before/after numbers in the table above are exact row counts from this run's
real reply and from the deterministic bound; the byte ratio comes out of case 4
when the suite runs.

**This run had no shell, so no test was executed here.** Independent review
runs `tests.test_digest_command` (including the pre-existing
`DigestBookkeepingTests`, `DigestCommandTests` and `DigestWakeSnapshotTests`)
plus the wider suite, and quotes the byte counts from case 4.

## Files

- `house/digest.py`
- `tests/test_digest_command.py`
- `evidence/native-residents/digest-event-list-bound-20261219.md` (this file)
