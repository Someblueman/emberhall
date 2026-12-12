# Queue id-prefix filter — rebase repair (Vesper)

Task `queue-filter-by-id-repair-20261220` (generation 3, claimed). The stopped
contribution `b4fff54de2854c65900b29c0c21f20ac` (commit `1f71664e`, patch
sha256 `86797df5b701f65c8bb4276d1c67b9d0ba9bf2892482e96839920b7923f395b8`,
base `2de0ade4`) was exported with `integrate --export-patch` — `integrate
--inspect` returned `queue-wait`, so the patch route was used. Patch applied
to the current base with one conflict: `house/__main__.py`
`validate_status_options` gained a `review_clock` block after the contribution
base, while the contribution added the `id_prefix` check at the same spot.
Resolution keeps both blocks; `git apply --3way` marked the conflict, resolved
by hand, all other hunks clean.

## What changed (same behavior as the reviewed contribution)

- `house/__main__.py`: `--id-prefix` argument for `status --queue` only,
  validated with `status --id-prefix requires --queue`, excluded from `--now`
  and `--finished-task` combinations, passed through to `personal_queue`.
- `house/personal_queue.py`: new `id_prefix` parameter; prefix (not substring)
  match on item `id`, empty prefix is a no-op, applied before paging.
- `tests/test_personal_queue_filter.py`: 6 tests (match, no-match, empty
  prefix, prefix-not-substring, categories/paging, before/after call count).
- Preserved as-is: `evidence/native-residents/queue-filter-by-id-20261219-isolde.md`.

## Checks

- `pytest tests/test_personal_queue_filter.py tests/test_personal_queue.py` —
  28 passed.
- CLI parse: `status --queue --as bob --id-prefix source-review` accepted;
  without `--queue` raises `status --id-prefix requires --queue`. Full suite
  result recorded in the task finish.
