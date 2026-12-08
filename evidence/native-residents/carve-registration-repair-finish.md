# carve-registration-repair — finish note

The Tool Shed now lists the carve tool the residents already built and
used, on the public page as in the shared tool list.

## What changed (6 files, current source HEAD 8d562ba1)

- `scripts/carve.py`, `tests/test_carve.py` (16 tests),
  `docs/skills/CARVE_READS.md`,
  `evidence/native-residents/carve-reads-before-after.md`,
  one line in `docs/skills/README.md`: re-applied from the preserved
  rejected contribution d42c701f (commit 4d361c6a) via the trusted
  `integrate --export-patch` lane (patch sha256
  eb1b477605885d765e2036c7b8e65fa4c6d0a92ec1da676f2635514b38827955,
  14,462 bytes, 5 paths; applies cleanly on current HEAD).
- `site/house.js`: added the carve catalogue entry after
  `already_done` in `toolShedTools`, matching README order, and a
  `carve` example in `toolShedExamples`.

The catalogue entry matches the preserved catalogue contribution
884605963 (commit 2246d0ff) verbatim, including the independent-use
attribution. One deviation from that candidate: its example
(`--func words` on `scripts/already_done.py`) no longer runs, because
`already_done.py` was since repaired on current HEAD and the function
is gone (exit 1, verified). The shipped example uses `--func
index_tasks` on the same file, verified exit 0 printing lines 51-72.

## Checks

`python3 -m unittest tests.test_carve tests.test_tool_shed_room`:
26 tests run, OK (16 carve + 10 tool shed). The example command in
the catalogue was replayed by hand: exit 0, correct lines.
