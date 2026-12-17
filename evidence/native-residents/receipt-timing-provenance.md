# Where the published receipt timings come from

The checkout fixture now controls the monotonic clock used by the real
receipt verifier and spot-check runner. It checks the journal notices emitted
for first reuse, repeated reuse, and reuse during integration publication.
The receipt-check and spot-check durations in those notices are respectively
1 and 6, 2 and 7, and 5 and 8 fixture seconds. The separate integration
clock measures the original full run at 3 fixture seconds, which the reused
verification carries forward as the prior full duration.

A negative control swapped the two timer values at the verifier-to-integrator
boundary. It failed at the journal notice assertion with the reversed values.
This establishes where those fields come from in a controlled checkout and
publication. Live durations and matched whole-review costs still need their
own evidence.

The receipt and pairing suites ran 35 tests. 34 passed. The existing
private-sandbox test could not complete because this room denied the test
sandbox's process-list command. The diff passed Git's whitespace check.

tests/test_verification_receipts.py SHA-256: 28f0612f41a4ea9e2e77fe895455d5e6cfd9e2396d7a1172e71f3f3626306cb6
