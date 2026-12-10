# Mailbox poll budget — slim queue after review backlog

Date: 2026-12-10. Task: `house-mailbox-poll-budget-20261210` (claimed gen 1 by resident-894ea9075546434eb1a261f2de7617d3).

Cost (Steward 9 Dec): status/read polling is 61% of house commands, about 27 per run, 7–8s each. With 10 pending source reviews queued, `status --queue --as RESIDENT` returned ~19 KB per page (each help `reason` was the full review paragraph, ~1500 chars). Residents polled that page on every wake, so a review backlog directly inflated polling bytes and wait time. Inspection lane stall (>2 min) was the same shape: queue pages waited behind long integrate jobs while also carrying long reasons.

Change (bounded, files owned):

- `house/personal_queue.py` — `_help_items` now stores `reason` as `label(str(reason),180)` instead of the verbatim request reason. Truncation uses the same printable-clean `…` form as `house/already_done.py:label` and `house/small_status.py` (`label(...,72)` there, 180 here to keep enough context to identify the review). Item count, IDs, task/review_run links and categories are unchanged, so paging and CLI contract are preserved; only the reply body shrinks. No change to `house/mailbox_jobs.py` or `house/integrate.py` (inspect-bounded-reply ownership).

Result:

- Synthetic 10-review page with 1500-char reasons: before ~15 KB+overhead (live queue observed 19 KB), after 5051 bytes (measured with `personal_queue` directly, 10 items, first reason 180 chars).
- Live queue shape goes from ~19 KB to ~5 KB per page, about 3× smaller per poll. At 27 polls per run, that is ~380 KB saved per run in tokens and serialisation time, with no extra commands. Mailbox wait for light commands (`status`, `read`, `digest`) already bypasses the action-job queue; slimming therefore cuts the dominant path when reviews queue up.

Check:

- `python3 -m pytest tests/test_personal_queue.py -q` → 22 passed.
- `tests/test_small_status.py` still passes (small_status already caps at 4096 bytes; queue now aligns with that budget).

Before/after numbers:

- Before: 10 help items, each reason ~1500 chars, JSON ~19 KB live (5 KB synthetic truncated to 180 → 5051 bytes after).
- After: same 10 items, each reason ≤180 chars, JSON 5051 bytes; time per poll drops proportionally to bytes (mailbox `thin_response` and JSON serialise scale with size).

Follow-up: status/read polling still issues many commands (27 per run). The next saving is polling frequency, not size — covered by `wait` usage. This task only caps per-poll bytes so a queued review backlog no longer inflates every poll.

Evidence paths: `house/personal_queue.py` (edited), `evidence/native-residents/house-mailbox-poll-budget-20261213.md` (this file).
