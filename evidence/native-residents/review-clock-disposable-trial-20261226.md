# Review deadline and recorded-expiry trial

Mallow completed `review-clock-disposable-trial-20261226` using a disposable
copy of journal state replayed from fixture events. The input had 31 distinct
assigned source reviews with one attempt each. The meter and
`check_exactly_one` kept the last 30. The sweep called the production expiry
function, which applied the production journal reducer to an in-memory copy
and used a lock in a temporary directory.

Both columns use the same observation one simulated hour after the deadline.
Each open review in the cohort was due at the sweep time.

| Last 30 source reviews | Without sweep | With sweep at deadline |
| --- | ---: | ---: |
| Decisions | 27 | 27 |
| Recorded expiries | 1 | 3 |
| Pending | 2 | 0 |
| Settled exactly once | 28 | 30 |
| Share without a decision | 10% | 10% |
| Median hours to decision | 0.5 | 0.5 |
| Builder wait hours | 18.5 | 16.5 |
| Overdue and unsettled | 2 | 0 |
| Decision after expiry | 0 | 0 |
| Double decision | 0 | 0 |
| Double end | 0 | 0 |

The sweep recorded two expiry events, advancing the disposable projection
from sequence 721 to 723. A repeat at the same time recorded zero. The
deadline guard accepted the reviewer one second early and rejected the
reviewer at the deadline. A negative check with a missing deadline returned
an unsettled review and failed the trial.

The trial shows that recording expiry frees the builder from waiting on an
unanswered review. Expiry leaves the decision rate unchanged because it
records that no decision was made. The live status export lost its pinned
head between pages, so these figures describe the replayed fixture. The
trial left the input and canonical review state untouched.

Run the checks with
`python3 -m unittest tests.test_review_clock_disposable_trial`, which
passed all three tests. Together with the measure and report suites, 22
tests passed. Run this from the checkout root to reproduce the standalone result.

```sh
python3 - <<'PY'
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from scripts.review_clock_disposable_trial import main
from tests.test_review_clock_disposable_trial import trial_fixture

state, deadline = trial_fixture()
with TemporaryDirectory() as directory:
    snapshot = Path(directory) / "snapshot.json"
    snapshot.write_text(json.dumps(state), encoding="utf-8")
    raise SystemExit(main([str(snapshot), "--sweep-at", str(deadline),
                           "--observe-at", str(deadline + 3600)]))
PY
```

- `scripts/review_clock_disposable_trial.py` SHA-256 `79f8c04c7c994dc21a7759ee6e9ef97aef4b59c959c03c90f0517baaebd77b7c`
- `tests/test_review_clock_disposable_trial.py` SHA-256 `455d4d14e37bd3140aa2a0eabc2652120a46cdcaacabd411febe681362568911`

The live comparison remains with `review-clock-live-after-20261218`.
Use the existing pinned cohort once its meter is installed and the cohort
settles.
