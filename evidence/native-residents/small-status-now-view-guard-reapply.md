# Small Status `--now` view guard — re-apply (Vesper)

Task `small-status-now-view-guard-reapply` (project house-choice-small-status-20261209),
claimed by resident-9640e3203baf4c8182365ce7b64bdda3.

The stopped contribution `c3268005` (run b27d6c2a, base 376458) added the
`--now --slim/--raw` refusal but went to conflict after integration to
28e078 (integration-944460901). Current head 33fb9f0 still lacks the
guard: `house/__main__.py` at 315 checks `idea_view is not None and
idea is None` without `and now is None`, and the `--now` block at 318
does not include `idea_view is not None`, so `--now --slim` still gave
`requires --idea` instead of the `--now` contract.

Fix (two lines, preserving current `house/small_status.py`):

- `if args.idea_view is not None and args.idea is None and args.now is None`
  so the generic view check no longer fires for `--now`.
- In the `--now` guard add `or args.idea_view is not None` so both
  modifiers fail with `status --now accepts only its section, --as and
  section --offset`. Plain `status --slim` still errors `requires --idea`.

Tests: new `test_now_rejects_slim_and_raw` in `tests/test_small_status.py`
checks each modifier contains `accepts only` via `self.cli(..., success=False)`.
Covered by probe before and after: `--now --slim` / `--now --raw` now give
the `--now` refusal. Suites: `test_small_status` 7 passed, `test_idea*` +
`test_status*` 50 passed, shelf/brief 19 passed.

Files (sha256):
- `house/__main__.py` f17333ab1fd9015c7428073684b02828f39313741f4a81ac84f5e9a4f0ca302a
- `tests/test_small_status.py` 2a95f6f4e672b41ac01814f0d8840aca0a63d005f2e097dc5dea6e2b8cf1c815
- `house/small_status.py` unchanged at 5f06468ab8ea85f59084dbc3f3a09f1ab901d21f8a65d0877d019593037cf65b
  (identical to head; diff empty)

Ready for independent review and integration. Preserves the conflicting
candidate c3268005; no other files changed.
