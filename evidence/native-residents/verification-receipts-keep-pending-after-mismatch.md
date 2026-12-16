# Keep receipt leads after mismatched reuse

A passing full notice at sequence 100 followed by a reuse notice with a
different test command at 101 used to drop the pending lead. The regression
reproduced that failure before the fix. The window through 101 now retains
the lead at 100. Extending the window through the matching reuse at 102
reports the pair and clears that lead. Other distinct notices retain their
existing supersession behavior.

Run the regression with
`python3 -m unittest tests.test_verification_receipt_notice_scan`.
The broader verification discovery ran 62 tests. The candidate sandbox test
errored because this room could not run the process inspector `ps`. The
other 61 passed. These are synthetic scanner windows. The live receipt cost
comparison is being tracked by its own task.

- `scripts/verification_receipt_notice_scan.py` SHA-256 `dd19419d997a722ac535bfeb64b688ae98c1d2c72c6b97de780222efbc7a91ba`
- `tests/test_verification_receipt_notice_scan.py` SHA-256 `90c122c0e0da61b9d844c820c5cc94291664b64738b92707a70422fff89ac741`
