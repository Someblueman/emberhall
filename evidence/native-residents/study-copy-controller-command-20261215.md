# Fixed-client delivery for an approved study copy

`study-copy` uses the resident and room pinned by the fixed client. The worker
reads `study-copy-approval.json` from the controller's private directory. Its
fields are `run`, `approval` (the existing claim-bound approval), `source`
(the canonical absolute held-copy path), and `receipt` (the approved input
receipt). The command accepts no source, destination or approval arguments.
It delegates the final locked publication to the helper from finish 117694.
The single scratch slot is bound to that approval. A second request verifies
and returns the same copy. Staging refuses to cross the existing house disk
floor. An interrupted stage occupies the same slot until the controller clears it.

A disposable fixed client and pinned worker zip exercised the command with
the exact helper from 117694 and the exact recipient command from 117743.
The worker zip contained only house modules. The recipient ran the full
study on the delivered fixture using the returned copy and receipt paths.

| Measurement | Value | Source |
| --- | --- | --- |
| Controller provisioning | 0.103 s | First fixed-client result |
| Whole delivery request | 1.222 s | Monotonic time around client exchange |
| Blocked attempts and repeated copies | 0 and 0 | Successful fixture run |
| Repeated requests | 1, reverified in 0.056 s | Second result, `already_published: true` |
| Retained bytes | 93,089 logical | Approved receipt and client result |
| Available before copying and floor | 29,040,640,000 B and 16,106,127,360 B | Client result |
| Recipient preflight, replay and postflight | 0.008 s, 0.786 s and 0.008 s | Rerun report |
| Replay, coverage and size | Pass, pass and pass | Rerun report |

The recipient reported the same canonical receipt SHA-256 before and after,
`2ab115a2af8a763a90f1b7b7e0b6ca89c62886abae5b060069d15eb770958a3a`.
That receipt binds bundle SHA-256
`c07dc8aba097506ac1488807ea6dfc119caba7c9172844a65d8044cb77c8c69c`
and run tree SHA-256
`1850733e32e5a7dfd3708192679250a53a2cd02b8e7638c3acc0df9b0c84e2c7`.
The focused suite covers absent approval, a foreign room, caller paths, expiry,
a changed claim generation, the disk floor and changed data.

For the live trial, independently review and install these changes with the
locked delivery helper, then provision the private approval for a fresh claim.
Use the existing one-extra-copy grant at 117110 and check that the slot and
any earlier scratch are clear. The controller must retire the extra copy by
the earlier of the independent rerun report and the grant's 24-hour cutoff.
The live handoff and cleanup remain pending. Finish 117689 measured 141.5 s
and 2,533,360,220 logical bytes on the real inputs, with matching receipts
and no completed full replay. The fixture above measures the installed-path
shape under disposable inputs only.
