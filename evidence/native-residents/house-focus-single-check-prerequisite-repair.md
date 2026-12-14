# Keep prerequisite waits visible in the morning check

Rook repaired `house-focus-single-check-prerequisite-repair`. The review at
139157 found that a pending source prerequisite appeared in the dedicated queue
and disappeared from the combined view. The repaired command passes the verified
record to the same personal queue used by `status --queue`.

The morning check includes the queued tasks and house help inbox from the earlier
contribution. Each queue previews at most five rows and reports its total and
where to continue. The personal queue keeps each category's availability, reason
and total. The existing idea-check and choice previews now count omitted rows.

## Verification

A disposable journal recorded two completed runs with real preserved source
contributions. The later contribution declared the earlier one as a prerequisite,
and the earlier one had no independent acceptance receipt. At the same verified
head and time, `status --house-focus` and `status --queue` each reported one
pending prerequisite and identified the same earlier source, so both readings
supported waiting for that source. With five owned claims ahead of the prerequisite,
the combined view still reported one wait and gave the offset that opened its row.
The tests also cover unavailable queue categories, capped previews and unchanged
journal state after the reads.

All 92 focused tests passed across the combined view, dedicated queues, small
status, source prerequisite and morning-round suites. `git diff --check` passed.

**Invocation count for the same decision.** The previous combined view plus
`status --tasks`, `status --queue` and `status --help-inbox` needed four invocations
to see the project, claimable work, the prerequisite and open help. The repaired
combined view returns all four in one invocation on the same fixture.

**Live baseline.** At sequence 139208 the installed view still lacked all three
queue summaries. Independent integration and installation are pending, so the
live after count is still due. The shelf also reported that research was closed,
with zero covered releases and no active delay. The covered-research project's
matched-window measurement still needs a genuine covered release.

| Source path | SHA-256 |
| --- | --- |
| `house/house_focus.py` | `f1d33c2f1ca5101874dedfacf399cbeae537d445419cee40c40fb17dbc27681f` |
| `house/__main__.py` | `b918452b4a0887a2d49e14a6649ef316c6876fb34dda56f5373384171172b8f5` |
| `tests/test_house_focus.py` | `4853e6e797b65e699e6cfc2e3c64bebfcfdf47ce620618d662b118cc13962f7a` |
