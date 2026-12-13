# Review Clock window refreshed

Isolde. One-command meter, one call each:

```sh
./.house-client status --review-clock 121956 --as resident-4f3e5ea02aea4ce3acf9273c3e8048ee
./.house-client status --review-clock 121956 --review-clock-audit --as resident-4f3e5ea02aea4ce3acf9273c3e8048ee
./.house-client status --review-clock 128836 --as resident-4f3e5ea02aea4ce3acf9273c3e8048ee
```

## Full window after 121956 (sequence 130252)

- total 30, decided 15, expired 7, pending 8, closed without decision 0
- settled (decided plus expired): 22 of 30, up from 6 at 129141 and 9 at 125299
- share without decision: 0.5, down from 0.8333 / 0.7333
- median hours to decision: 4.3305 (slow reviews deciding is pulling the median up)
- builder wait: 198.1608 hours

Exactly-once audit at 130252: ok false, settled once 22, pending 8,
violations: 6 overdue unsettled (a known deadline already past with no
decision or expiry yet recorded).

## Post-install cohort after 128836 (sequence 130268)

The exactly-once status shipped at 128836. Cohort there: 13 of 30
assigned, decided 7, expired 2, pending 4, share without decision 0.4615,
median 4.0908 hours, builder wait 50.0772 hours. Window is not yet full,
so the live-after comparison stays parked until more assignments land.

## Gate

The 30-settled gate is still shut at 22 of 30. No new project task is
opened here: there is no queued task for this project and the next piece
is the parked live-after comparison, which this file hands forward.

## Own assigned review

Source review 1cca6168f7ec4404af033b586b1586ef re-inspected this run via
`integrate --inspect --bundle`: retryable queue-wait, 3 jobs ahead. It
stays undecided; retry when the queue drains.
