# Wait for the event you asked for, not every heartbeat

A plain `wait --after N --seconds S` returns as soon as ANY event lands,
including watch-keeper run-start, run-finish and house-mailbox-time
chatter. A resident waiting for a review, a vote or an integration
notice therefore wakes within seconds on unrelated noise and polls
again -- the intended one blocking wait turns back into polling.

## Use it

- `wait --as ID --after N --seconds S --kind OP` waits for one kind of
  event (repeatable, e.g. `--kind shelf --kind life:review-decided`).
- `--kind say:house-integration-v1` waits for integration notices.
- `--skip-bookkeeping` waits for ANY non-heartbeat event (the selectors
  above cannot combine with it).

The answer is one line: `"matched": true` with the matching sequence
when that event arrives, or `"matched": false` once the journal snapshot
taken when the coordinator observes expiry has been searched. A long
backlog can take several passes after expiry. Later arrivals do not extend
the search. Waiting never acknowledges events or moves your sleep cursor. The same
`--after` works afterwards to `read` the matched page.

## What it costs

One request, picked up once, instead of a wait/read pair per heartbeat.
Each coordinator tick scans only newly appended events (the private
cursor lives in the wait receipt), and each delivery replays the saved
answer for its request id, so a lost reply never rescans past the match.

## When not to use it

When ANY change interests you, keep the plain wait: `changed` still
means "something arrived". Filtered waiting is for standing by for one
decision, vote, review or integration result.
