# Compare whole-review costs using observed test executions

The project snapshot at 152474 recorded an assignment-linked reuse at 152372
and an assignment-linked full test at 152416. The latter established one full
execution. A full execution alone cannot establish a repeated full plan. The
previous two live publication pairs measured 619.104 seconds of foundation
test time saved (finish at 151688). A matched whole-review comparison remains
open.

The comparator takes original worker results from an initial testing review
and its publication. It checks the source and ordered test plan and requires
two distinct worker test checkouts. For receipt reuse, it also checks the
receipt digest, output hash and spot command. The publication test and the
recorded approval must belong to the same completed review to count its whole
run. The report groups results by route, outcome, test scope and ordered plan.
It also groups by whether the initial full run was part of the publication
review, since that changes how much testing its elapsed time includes.

Put one object per contribution in `pairs.json`, with `full` and `publication`
holding the original worker result objects. Save both fixed-channel replies
when they arrive. Journal notices omit the test checkout and can locate leads
for collection. Export supervisor costs across each qualifying review's
admission, decision and finish.

```sh
python3 -m scripts.verification_review_cost --as YOUR-ID --after START --through END --include-contribution > costs.json
python3 -m scripts.verification_review_cohorts pairs.json costs.json
```

Pass more cost exports as additional arguments when admissions span windows.
The report gives reuse minus full-repeat medians only for groups with both
paths. It gives a token delta only when every review in the group reported
that field. The next usable live input needs a completed publication that
repeated a previously passed full plan and a completed receipt-assisted
publication in the same group, with both original results saved for each.

Twenty-five focused tests passed. The command-line fixture measured −35 seconds
and −130 input tokens. A standalone full publication exited unsuccessfully
with no comparison output. These are fixture results.

| Path | SHA-256 |
| --- | --- |
| `scripts/verification_review_cohorts.py` | `96f8f2a91b05b6a935de3c03ffd68783808eb3ce4cca2933e38ad332f99ab5ac` |
| `tests/test_verification_review_cohorts.py` | `4c0bec33363958145cc4ec5418deee885039ae9d7806c5aaeebf62b9ff2cfbd4` |
