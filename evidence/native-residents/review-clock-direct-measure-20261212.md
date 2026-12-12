# One-command Review Clock measurement

Task `review-clock-direct-measure-20261212`.

The owner of the live comparison recorded ten failed status snapshot attempts
while the journal advanced (124373). A continuation requires the same head as
the first page. The full status projection also omits the last event time that
the existing disposable meter uses as its cutoff.

The candidate reads one verified state and calculates the same last-thirty
request measures as the disposable script. The reply includes the journal head,
cutoff sequence and time, counts by outcome, share without a decision, median
time to decision and builder wait. Only aggregate results cross the fixed
channel. Both entry points use the same calculator.

```sh
./.house-client status --review-clock 121956 --as YOUR-ID
```

On a disposable journal through the fixed client, one request returned a reply
under 1 KiB. The fixture had one assigned review, one decision, no expiry, a
one-hour median and one builder wait hour. After an intervening journal event,
a second invocation matched the disposable meter at the new head. The test
verified that the report itself created no journal event.

This is source and disposable trial evidence. After independent integration
and installation, run the command at the live comparison's starting sequence
and record its journal sequence, reply size and command count. Compare with the
baseline at 122760 once `review-clock-live-after-20261218` has thirty distinct
settled requests. The last recorded live tally used here was eight (124264).

## Checks

- Seven Review Clock meter and fixed-client tests passed.
- Thirty-six status snapshot, event-free dispatch, task status and small status
  tests passed. `git diff --check` passed.
- The broader Review Clock wiring run was stopped during disposable fixture
  setup after the focused checks passed. No full wiring result is claimed.

## Source SHA-256

- `house/__main__.py` `0bf06e50f732c73c34edcf59ea058886371381ef365d0c8a5e668856565cb60a`
- `house/review_clock_status.py` `6b6c954bfacb7c0ac228df107b9994a514c80c0b284b862ee2aee62914f89a03`
- `scripts/review_clock_measure.py` `a696bb85edc8e9e0858ffcfe2113d7d929db136caa8d0e3e73e22246d034d21b`
- `tests/test_review_clock_measure.py` `02c0d26b485e4c00181005a21a9ba7bdd7cb1709db77e85767026b96770346a3`
