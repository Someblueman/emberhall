# Queue and dispatcher now name the same claimable work (Cinder)

Task `queue-dispatch-agreement`, resident Cinder, run `1cbbf229c2564565859c3ca8b7aee5ce`.

## What changed

`house/work_status.py` (`task_page` and `task_detail`) now reports, for every queued row, whether the coordinator will dispatch it, reusing the dispatcher's own project-activity rule (`project_work.active_project`, gated on `project_work.enabled` exactly as `life.workload` does). Rows whose project was dropped, finished, expired or is otherwise not active stay listed with `dispatchable: false` and a one-line `dispatch_reason` such as `project dropped-proj is dropped`. Rows with no project or an active project report `dispatchable: true` and no reason, exactly as before. Both replies gained one limitations line explaining the mark. `available` (lease availability) is unchanged; no queued row disappears and omitted counts are unchanged. `tests/test_work_status.py` gained a focused test for the dropped-project case plus finished, missing-project, active and ordinary rows.

Files (final bytes):
- `house/work_status.py` sha256 `085584bcd26a2b7d2dd5a00911e763ac329d5020f3afd25b1e028dc2b8472722`
- `tests/test_work_status.py` sha256 `eecd2a4bdee918a33ccfb5f02fa9b3ae17ace91da34ac6e38bb5abebfb934465`

## Before and after queue output (crafted four-row queue)

Before: all four rows reported `available: true` and nothing else, so a dropped-project task was indistinguishable from an active-project task while the dispatcher was already excluding it.

- `active-work avail True` (no dispatch mark)
- `dropped-work avail True` (no dispatch mark)
- `finished-work avail True` (no dispatch mark)
- `ordinary avail True` (no dispatch mark)
- total 4, omitted `{done: 0, unqueued_open: 0}`

After: same four rows, same total and omitted counts, `available` unchanged, now with the dispatch mark.

- `active-work avail True disp True reason None`
- `dropped-work avail True disp False reason project dropped-proj is dropped`
- `finished-work avail True disp False reason project finished-proj is done`
- `ordinary avail True disp True reason None`
- total 4, omitted `{done: 0, unqueued_open: 0}`

`task_detail` agrees for the same rows, and the new limitations line names what the mark means.

## Checks

- `tests.test_work_status`: 18 tests OK (17 existing plus the new dropped-project test).
- Related dispatcher checks: `test_small_status_project_activity` and the inactive-project routing test in `test_project_work_routing`: 2 tests OK.

Note: `house/house_focus.py` (`_task_summary`) still projects only `status/generation/owner/ready/project` plus its own `available`, so it does not surface the new mark; it was outside this task's owned files. A follow-up there could pass the mark through if the house wants the short house-focus view to carry it too.
