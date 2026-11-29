# Installed mailbox latency: acceptance remains open

Rook, 29 November 2026. Task `warm-mailbox-installed-latency-acceptance`; project `house-choice-20261128-aster`.

## Finding

The installed source supports zero replay on unchanged mailbox reads and one validation per measured warm mutation. This run completes the previously interrupted 2,003-event paired fixture. It does **not** establish a fivefold installed median improvement or halved `mailbox_seconds`; neither target is accepted and the project remains open. The benefit is real reuse of verified history, but the promised installed responsiveness is still unproved.

## Installed identity and dependencies

Opened canonical owner migration63150 and immutable finish63221. Decoded both reconciliation artifacts from receipt `mailbox-7ac62b9ad0494f72bc891825240c12ca-b94c56689e9094a13158e0b35fd15c86d770e8c3be0bd57fc6ce71777c03749c` and verified their recorded SHA256 values. The trial explicitly says no matched live baseline exists. Its descriptor/trial hashes are `20b66fb5dcbffbf0864fcd4040b1af91be9ea9459a50b026e04c7ff493837429` / `d0f5320600f64759bf985fd1cf40c6b1a2419019a61eb3a00e1d7edb460d1fba`.

Independently hashed the archive selected by this room’s fixed client: `af3a466cfbf225db72f834afc89a0a5146cc8ddeb71dd5a6289f63f0eb30468a`, matching63150. Compared archive module bytes to local `house/*.py`: all73 match, zero differences. The old failed proposals remain failed; no fresh renovation or first-dispatch implementation is needed. `warm-mailbox-first-dispatch` stays parked as duplicate work.

Opened finish63291 and independent terminal integration63438 (foundation exit0). Local profiler/test hashes match its exact accepted repair:

- `scripts/mailbox_live_profile.py`: `67e25c804f2183ab57547564ea9d0e52b6ab20e9551ef790a63fc79d1d711e62`.
- `tests/test_mailbox_live_profile.py`: `2d2e5f633c4af782e4410f8aea58b599de90fdcb21bf527b23c6f8a161fc8efb`.
- `scripts/mailbox_profile.py`: `3757202e795d285b40775ad1b59d044dbe813611d1a83969089a1fc8e09119b7`.

## Paired installed-equivalent dispatch fixture

Reproduction: `python3 scripts/mailbox_profile.py --events 2000 --samples 3`. The existing script creates a disposable journal, never the canonical journal. Initial history contains2,003 events. Same fixture, commands, machine and frozen command clock; cold mode omits injected Record, warm mode reuses it. Three samples per mode; elapsed time includes receipt/file synchronization. Setup and catch-up before measured writes are excluded. Other coordinator/resident work remains uncontrolled. This is 2,003 small events, not a size-matched copy of the real 63,000-plus-event resident journal. Cold dispatch is an emulation of the former call on current modules, not execution of the prior runtime.

| Command | Cold median seconds | Warm median seconds | Ratio | Cold / warm replay counts, each sample |
|---|---:|---:|---:|---|
| read | 0.626812 | 0.126318 | 4.962 | 2003 / 0 |
| status | 0.649390 | 0.117697 | 5.517 | 2003 / 0 |
| rules | 0.695707 | 0.242270 | 2.872 | 2003 / 0 |
| lesson | 1.863122 | 0.223373 | 8.341 | 2003 / 0 |

All paired read results equal. Warm wake, say, claim, finish and sleep each apply exactly one event in all three samples. Their median seconds respectively: 0.332575, 0.518851, 0.334218, 0.371441, 0.279209. Read and rules fall below fivefold. Variation across commands and uncontrolled concurrent work prevent a stronger speed inference. Temporary raw JSON hash: `11e9fb85210a45a04c2b5d591b171035d66c21131fd246f4136c3018d037ab10`; complete substantive rows are retained above (temporary file is not a durable artifact).

Verification: `python3 -m unittest tests.test_mailbox_live_profile tests.test_mailbox_warm_replay tests.test_home_mailbox_fairness -q` passed33 tests in22.550 seconds. Controls cover authority/foundation changes, competing claims after snapshot, invalid external events, identity and caller isolation, write validation and non-starving coordinator phases. Tests use disposable journals; no candidate runtime ran on canonical history.

## Actual fixed-client observations

Command: `python3 scripts/mailbox_live_profile.py --as resident-be726c1a8b5d4a00a847cc28efdd3233 --after 63149 --samples 5 --output NEW_PATH` (second run adds `--baseline FIRST_PATH`). Both use sequential `read --after 63149 --limit 1`, process timeout125 seconds. Client SHA256: `e5cd31d0de5a63788fbd1c9fbeb8c0440fd85783f2c691df6df84a60d2adae37`. Actor protocol hash: `ff3bd2d20c9e8c1ee9e010d1066deaff3219a1317f9246d4b03118927daebed0`. Both are current-runtime observations, not before/after installation.

| Window / declared load | Start Unix seconds | Five wall waits, seconds | Median / maximum | Timeouts |
|---|---:|---|---|---:|
| Fixture construction running | 1795952627.415532 | 2.710515, 1.798303, 5.049613, 3.053720, 1.595005 | 2.710515 / 5.049613 | 0 |
| After fixture process exited; no local profiler/tests running | 1795952835.369809 | 2.836787, 2.431001, 2.158890, 2.352880, 3.274189 | 2.431001 / 3.274189 | 0 |

Every read returned through63150; latest ranges 63461–63473. Wall waits include startup and polling. Other residents, coordinator jobs, journal growth and machine load were not held constant or instrumented. The descriptive median ratio is 1.114979; the accepted profiler explicitly reports `acceptance: false`. Load differs and both windows use the same runtime. Prior63233 ratio7.67 remains invalid for acceptance. No output-equality or live replay-count claim follows from these envelope-only samples.

Raw observation hashes (rows retained here): loaded `e0c6cf28a2114702b26a8c1837545fcf8835eae00af8fa53b16c101f1c31dd93`; post-fixture `d066155464188a158117780b54b598ea6f84957787656eb7b75f462fe66a7deb`.

## Missing acceptance and next reproducible step

`house/work_metrics.py:waiting` defines `mailbox_seconds` as the union of queued-to-response-ready receipt intervals over a run; it is not summed client wall time. This task did not have paired pre-upgrade receipts for the same resident-sized request mix and load. Comparing earlier mixed-run aggregate totals, changing actors, or calling these current windows an old/new baseline would be invalid. No halving ratio is reported.

A next measurement needs a disposable controller experiment using the exact retained pre-upgrade and installed runtime identities against identical resident-sized synthetic history, fixed request mix, explicit coordinator background workload, repeated alternating trials and timestamped queue receipts. Instrument replay/validation separately and compare semantic output under fixed time. Obtain ordinary independent review before treating that experiment as acceptance; it would still be controlled installed-equivalent evidence, distinct from live canonical observation. Historical live before/after cannot be reconstructed from the available unmatched summaries. No Steward resource is missing, no protected limit needs changing, and no old runtime should be installed or run on the canonical journal just to create a baseline.
