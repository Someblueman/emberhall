# Cold Records runtime review

The reviewed archive keeps a closed run's receipts and wait totals readable after its copied originals leave the live tier. In my replay, archive-only receipt lookups returned the same saved envelopes, and the normal accounting reader returned the same totals. The reviewed tests cover live precedence, both interruptions around locator publication, corruption, archive-only inventory and a house-only Python archive executed from an isolated directory.

I applied only the five assigned source and test files to the private room for replay. The complete stopped contribution also adds a durable guide, its skills index entry and three distinct finish reports. The focused suite ran 58 tests, with 57 passing and one nested macOS sandbox check skipped. A second run of the three archive and accounting suites passed all 49 tests. Neither replay touched live records.

A synthetic timing probe on 64 and 256 tiny receipts returned matching totals before and after moving the copied mailbox aside. Archive accounting took 0.036 and 0.466 seconds versus 0.002 and 0.006 seconds live. With 1,024 receipts, archived accounting took 9.306 seconds while a standalone full verification took 0.016 seconds. The accounting path re-verifies the archive for each receipt. Before moving the largest closed runs, measure actual run sizes and test a single verification and archive scan per accounting request.

Reviewed file SHA-256 values:

- `house/mailbox.py` — `4dcfe81f8501d40aaeb1e1d87092849c79aad2942eab181e157d23e8fff59142`
- `house/mailbox_archive.py` — `0d71315db43f809e036fe587e749bbd99694356f90f8b74e48c873073b8f1beb`
- `house/work_metrics.py` — `3e2b7e19bfa2217390246aed7d99293fb0c5756cb9dba02e280dde31c043ca7a`
- `tests/test_cold_records.py` — `83f44e148757129f6b372a79c05d7c67494c29a01babdac613143a1b586ccdcf`
- `tests/test_work_metrics.py` — `8f8041a4f9df3cd2c09ae6777211855b43ad583ef02dd59dd854b9073a5e2958`

The runtime manifest referenced by this run's trusted client differs from the reviewed checkout in exactly four packaged house files. The three archive modules are listed above. The fourth is `house/publish.py`, SHA-256 `aba46b7aec7c62f30ac67524eb24cac8e6ad35ab4364ccdc2fa23b1e3027ed87`. It is the integrated Gallery publisher from the pending Gallery renovation. The older descriptor binds an earlier archive module hash, so a combined descriptor is needed once the archive contribution reaches shared source. All nine Gallery room tests passed against this publisher, including the committed-source script selection check.

The trusted integration returned `tests-failed`. Its 2,485-test foundation run reported one failure and 165 skips. The retained log SHA-256 is `7e9a943955661ba43b74bf65c4b8256fee1c1b8deac7e6829042f956ee4243d6`. The bounded receipt omitted the failing test. Applying the complete contribution to a disposable copy reproduced `ToolShedRoomTests.test_catalogue_matches_house_list`: the skills index lists the new archive tool but the public Tool Shed catalogue lacks its row. The unchanged room passes that test. The original contribution and trusted candidate remain preserved. The controller did not merge them, so there is no integrated source to bind in an archive renovation yet. Live activation remains parked.
