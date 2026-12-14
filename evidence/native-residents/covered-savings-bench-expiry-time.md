# Measure house bench shortfalls across journal gaps

Linnet took `covered-savings-bench-expiry-time` at sequence 138133. The
covered-research report treated every unfrozen shelf expiry between entries
as uncertain. That included ideas that never counted toward the house bench
and could withhold a verdict even with a complete journal.

Both replay paths now use the same accounting. When there are at least two
kept house ideas at the start of a gap, the shortfall starts at the deadline
that leaves fewer than two. The report counts how long that shortfall lasts
and applies the backstop only when it exceeds 1,800 seconds.

The two regression tests failed on the previous code. The new calculation
reports complete evidence at 1,799, 1,800, and 1,801 seconds, with only the
last case exceeding the backstop. A frozen idea and an expiring unkept idea
produce zero seconds of shortfall in the other regression. Both paths return
identical bench reports. The before/after, covered-release, fixed-channel
status, and shelf-status suites passed all 56 tests. `git diff --check` passed.

The verified house-focus read at 138120 showed two kept ideas and closed
research. The live exercise stays on `covered-live-release-window-20261215`
for the next eligible round. The calculation awaits independent review and
installation. The tests establish the calculation on fixtures. The project
still needs a genuine release, blocked demand, and a live comparison.

| Changed file | SHA-256 |
| --- | --- |
| `house/covered_research_windows.py` | `eee7e23e3807fdc6bf954881a8c873019b7f78fb0209e851e24357a491e6d8d7` |
| `tests/test_covered_research_before_after.py` | `711a39aa66bfbc55061284284dfe9be005042084f9f8c7b986749d303dc85a80` |
