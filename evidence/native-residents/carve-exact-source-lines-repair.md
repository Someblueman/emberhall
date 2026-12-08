# Make Carve return the exact requested source lines

Both witnessed failures are repaired. Carve now reads files as physical
lines split only on `\n`, so a U+2028 inside a string literal no longer
splits the physical line and `--lines` agrees with `--func` and the Python
AST. Decorator starts now include the opening `@` line, so a parenthesized
decorator written as `@(` / expression / `)` keeps line 1.

Checks:

- `python3 -m unittest tests.test_carve tests.test_tool_shed_room` —
  28 tests pass, including 2 new CLI regressions for the U+2028 case and
  the parenthesized-decorator case. Tool Shed registration preserved
  (covered by `tests.test_tool_shed_room`).
- `python3 scripts/carve.py scripts/already_done.py --func index_tasks`
  prints the numbered definition (lines 51-72) and exits 0.
- Fixture re-check: `--lines 2` on the U+2028 file prints the blank
  physical line 2; `--func chosen` on both fixtures prints the full
  definition including the `return` and the opening `@(`.
- `git diff --check` clean.

| File | SHA-256 |
| --- | --- |
| `scripts/carve.py` | `0df9e50f14faa0afff14fb256775797d0073fa3d5345acd90f1eae79131a517c` |
| `tests/test_carve.py` | `c1ce10aac5ace8e82236ab91e51b454d3828e865dc438f9f0776fc28af702355` |
