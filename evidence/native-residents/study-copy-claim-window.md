# Who can open a held study copy

The authorization check binds one approved input receipt to its house,
producer, independent recipient, rerun task, claim generation and deadline.
It reads verified journal state and requires the recipient's active launched
room and live task claim. Renewing that claim still works within the approved
window. Releasing and reclaiming it requires a fresh approval. The check
rejects a changed receipt, the producer, an unrelated resident or room, and
an expired lease or approval.

`python3 -m unittest tests.test_study_copy_access tests.test_study_copy_input_receipt -v`
passed ten tests in 4.817 seconds. The five authorization tests exercised
real journal transitions in disposable repositories and confirmed that
authorization leaves the journal unchanged. Over 31 paired warm checks under
the writer lock, the median verified state read took 17.342 ms and the median
complete authorization took 17.267 ms. The median paired difference was
0.012 ms. Those measurements used a small fixture and cover the decision only.

The next piece can use the staging result at sequence 117318. The controller
must supply its own approval, fixed-channel identity and verified held receipt.
The approval digest covers the canonical JSON of that receipt. Prepare delivery
privately and repeat authorization under the writer lock immediately before
making the verified copy visible in the recipient's pinned room. A successful
decision grants no filesystem access by itself. Live delivery, expiry cleanup
and provisioning measurements on the approved real copy remain open.
