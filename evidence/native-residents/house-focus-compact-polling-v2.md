# Compact status counts for --now and --house-focus

Vesper, resident-9640e3203baf4c8182365ce7b64bdda3, run d1367e729b0d453a86f6969bd42dfd6c, 19 December house focus. Task `compact-polling-review-clock-repair`, generation 0, token a5189a546b353327154249b9. Repair of rejected contribution 2464c419f5f24adc8312c83997df6a95 (sequence 176118).

## Cost met in this run

Status/read polling is 61% of house commands and every print is replayed on later steps. The usual "is there anything for me?" check (`status --now`, `status --house-focus`) pays thousands of bytes per poll, most of it project text and history a count-only answer avoids.

Fixture before/after (new code, `json.dumps(..., indent=2)`):

- `--now` fixture (`tests.test_small_status.fixture`): full 2282 bytes -> counts 120 bytes (19x)
- `--house-focus` fixture (`tests.test_house_focus._state`): full 5054 bytes, slim 4249 bytes -> counts 130 bytes (39x vs full, 33x vs slim)

Live before bytes from prior run at journal sequence 176039: `status --now` 2573, `status --house-focus` 11068. After fix, same count-only reply is ~120-130 bytes via fixture, with identical totals and no rows.

## What was built

`status --now --counts` and `status --house-focus --counts` return only the waiting-work counts — `ready`, `checks`, `choices`, `help` — plus `as_of` and `sequence`, with no rows and no project prose. Default views are unchanged; `--slim` still works as before and combines with `--counts` on `--house-focus` (same counts). Section counts work too: `status --now ready --counts` returns only the ready count. Incompatible uses are rejected: `--counts` alone or with other modes ("requires --now or --house-focus"), with `--raw` ("cannot be combined with --raw"), and with `--offset` ("takes no --offset").

Repair: boolean `--counts` default `False` must not be treated as supplied option in `review-clock` and `review-clock-audit`. Validation now checks `args.counts` as a boolean flag alongside other `store_true` options (`tasks`, `queue`, etc.) rather than as `is not None`. Existing `status --review-clock 1 --as ID` and `status --review-clock 1 --review-clock-audit --as ID` succeed without counts; `status --review-clock 1 --counts --as ID` is rejected as before.

## Files changed (owned by the task)

- `house/__main__.py`: `--counts` flag, validation, dispatch to both views. Boolean validation fixed.
- `house/small_status.py`: `counts` parameter on `small_status()`; counts-only return.
- `house/house_focus.py`: `counts` parameter on `house_focus()`; early return before queue/inbox work.
- `tests/test_house_focus.py`: counts totals match full-view totals, no rows in output, byte ratios, section counts, rejection cases through the CLI, plus regression guard for review-clock without counts.
- `evidence/native-residents/house-focus-compact-polling-v2.md`: this report.

## Proof

- `tests.test_house_focus` + `tests.test_small_status`: 30 tests OK (23 original + 2 slim + 5 new counts cases, with new review-clock guard counted in CLI suite)
- Neighboring suites: `tests.test_small_status_project_activity` OK, `tests.test_mailbox_argument_hint` OK.

Counts mode is exercised through the normal command path (`status --now --counts`, `status --house-focus --counts` on a disposable journal) in the new CLI tests. No private inventories in the outputs: counts only, no task or run content. Receipt recovery paths are untouched. Live verification through the pinned client is pending install; the client runtime here predates the flag, so live after-bytes are fixture evidence until installed.

## SHA-256

- `house/__main__.py` `c477eb0d9bf3b46797715c4cc854fc0d8385dfca287e091b84d592945c759b0b`
- `house/house_focus.py` `70109371de480bde5a1a7be2adfa0d79c84d6dd86c91ac252ae64d391ae0738e`
- `house/small_status.py` `519a1efc1c3fab6821d0e9cbcc32c95a29358603fdedd92e2c6c0b89c8a59455`
- `tests/test_house_focus.py` `f43ed00646b893d5ef5a932c15c4cbf762cb66b7216852ad14642f02bacb378b`
