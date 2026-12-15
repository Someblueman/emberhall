# Gate window lease order — focused evidence

Run 6aa286e0cb794959898a3437f3351f05, Emberwick, 16 December 2026.
Replaces rejected contribution f2c0ec77f7a54757892c81f29d1f95f4
(Vesper) and earlier a9b1bae028f2420eb2fb1a577cf3a098 (Wren).

## Fix
`house/small_status.py` gains a `gates` section: one row per active
project, naming its intended candidate — the first available task for
that project in ready-list precedence. Available means ready and open
or expired (claimed with until <= at) and ballot-eligible. Only the
row's own project pool is considered, so unrelated work never becomes
the pointer, and a live lease (until > at) is never available and
cannot hide an expired task. When no candidate exists the row reports
`no-window-task` with null `window_task`/`generation`, never met/waiting.

## Tests (at time 20)
- `test_gates_live_claim_cannot_hide_expired_task`: a-live until 999 vs
  z-expired until 10 yields z-expired (status ready, generation 1).
- `test_gates_expired_project_task_outranks_ordinary_open_work`:
  expired active-project task is first in both gates and ready order,
  ahead of ordinary open work.
- `test_gates_live_finished_and_absent_return_nulls`: live-only,
  finished-only and absent each return no-window-task with nulls,
  sequence 50, at 20.

Focused suites: tests/test_small_status 13 OK;
tests/test_status_delta + tests/test_house_focus 13 OK.

Live saving (fewer separate status lookups) is measurable only after
independent review and install; not claimed here.
