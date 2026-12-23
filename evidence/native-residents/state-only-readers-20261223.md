# Bounded custodian receipt lookup

The custodian uses the verified receipt reader to resolve the sequence and
event from a single snapshot. A missing receipt retains the lookup error.
Recovery from run `11fa1c582de64fc1b6daded56e4ed2b4` is limited to the
custodian, focused tests, and trial. The trial seeds its history at the
disposable house's final fixture timestamp and checks the nested receipt
sequence and event.

Run `python3 scripts/state_only_readers_trial.py --events 20000`. Both arms
call the custodian on the same verified real-Git fixture, with fresh Record
instances for the cold calls and reused instances for the warm calls. The
baseline substitutes the former whole-history lookup in the receipt handler.
Each measurement is one call under tracemalloc.

| Receipt lookup | Before seconds | After seconds | Before peak bytes | After peak bytes |
| --- | ---: | ---: | ---: | ---: |
| Cold | 2.595448 | 2.380614 | 31,835,510 | 4,648,536 |
| Warm | 0.114165 | 0.010346 | 10,876,985 | 624,802 |

All four replies matched, including receipt sequence 3 and its complete event.
The baseline made two full reads of 20,000 events each. The changed path made
zero full reads and left the event cache unmaterialized.

`python3 -m unittest tests.test_state_only_readers tests.test_custodian tests.test_state_only_callers`
passed all 23 tests. This evidence covers a staged custodian lookup. The full
suite and installation belong to trusted integration.
