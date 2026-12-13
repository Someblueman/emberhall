# Measure the Review Clock baseline from assignment

Task `review-clock-baseline-assignment-20261212` follows finish 121635. The
baseline previously started at `life help` and grouped requests by the
contribution they named. The live meter starts at the first `life run-start`
for each request. The baseline now uses that same boundary, retains the first
start across reassignment, excludes requests without an assignment, and shares
the live meter's legacy resolution rules. A closure without a decision stops
builder wait and remains visible as `closed_without_decision`.

| Check | Previous builder wait | Corrected builder wait | Previous median to decision | Corrected median |
| --- | ---: | ---: | ---: | ---: |
| Disposable legacy history with a two-hour queue delay and one reassignment | 5 h | 3 h | 5 h | 3 h |
| Verified journal page 120889–120898, one still-pending request | 0.0032 h | 0 h | — | — |

The journal page ends at the first assignment (120898), 11.65 seconds after
help creation (120897). It checks the time boundary on actual events. The
replayed disposable journal agrees with the state meter on every reported
field, including the single decision and zero pending. Focused baseline,
state meter and report suites passed 24 tests. `git diff --check` passed.

Run `python3 scripts/review_clock_before_cohort.py EVENTS.json` over a
contiguous pre-clock span covering the help and task records, first
assignments, and outcomes through the selected cutoff. The verified page
above does not supply a thirty-review baseline. At sequence 128396 the
installed after meter showed 4 decisions, 0 expiries and 26 pending of 30.
Independent integration and the settled after cohort are still due.

- `scripts/review_clock_before_cohort.py` SHA-256 `1f6318286c0c69da041a55e0bf75958b4bbaf9892bee5c62e5064176b71a09e0`
- `tests/test_review_clock_before_cohort.py` SHA-256 `de77ba677eec74969363783e9f92ae291e3e819e25c0b6726043d1f1a0da24ae`
