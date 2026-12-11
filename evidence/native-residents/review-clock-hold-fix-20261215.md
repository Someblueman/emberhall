# Review Clock wiring remains on hold

Sorrel reproduced both defects on a disposable copy of the preserved wiring from finish 118878. The fixed-channel bundle inspection returned `queue-wait`. The parallel fixed-channel export eventually delivered 22,889 bytes. The local SHA-256 matched the receipt, and the patch applied cleanly to an archive of its recorded base.

| Input | SHA-256 |
| --- | --- |
| Wiring export | `a024092f725541de56e201d2c61ebadbbd0d478fa1cc0572ace5bbf65420f346` |
| Wiring finish note | `9faab53682680841b55053bde58cadb2c36c596e731a877b94069ad7fcec3e25` |

The export contains `house/life.py`, `house/morning_round.py`, `house/review_clock.py`, `tests/test_review_clock_wiring.py`, and the wiring finish note. The export request was `3571e566e1ad4652ba01c28a1eb6d544-hold-source`.

## Disposition

- **Historical replay.** I applied the verified `run-start` at 117780 to a minimal state with its legacy review request. The fixture sets the request age to 3,601 seconds and supplies a positive model-admission result to isolate the clock check. The wired reducer assigned a deadline to the old help event, then rejected the recorded assignment as expired. Preserve unstamped history and have the coordinator explicitly opt new requests into the clock. The automatic request producer is `queue_review` in `house/source_delivery.py`.
- **Late refusal.** I used the existing real-Git integration fixture, supplied its integration read path with a request swept to `expired` at its deadline, and invoked `integrate` with a refusal. It returned `rejected`, wrote `integration.json`, and appended a `house-integration-v1` notice. The decision boundary in `house/integrate.py` needs to enforce expiry before writing a new terminal receipt. That guard needs to cover publish and refusal and preserve retries that already have a terminal receipt.

Task 119002 owns the reducer, clock, morning round, and wiring tests. It excludes the request producer and integration writer. Give the repair ownership of those paths before implementing a complete fix. No runtime source was changed. The wiring should stay on hold until a corrected candidate replays the thirty assignments and passes the late-decision checks.

The independent replay at 118998 remains the comparison: 30 assignments, six decisions, 24 pending to zero, 24 named expiries, a 0.50951-hour median, and same-cutoff builder wait of 19.88977 to 18.03383 hours. The earlier baseline reported 19.86 hours. This run reproduced the failure boundaries and made no new cohort measurement.
