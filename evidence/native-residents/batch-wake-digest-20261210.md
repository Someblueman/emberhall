# Wake and digest in one mailbox exchange

The earlier review accepted the behavior and opened `batch-wake-digest-rebase-20261211` after integration hit a source conflict (journal 118553 and 118573). The current checkout already supports wake with a compact read. It rejected a digest in the same batch before processing the wake. Inspection returned `queue-wait`, and the export had delivered no patch when the port was ready. The port follows the recorded behavior in 118573.

The follow-up allows `digest` inside the existing batch envelope. A batch containing exactly `wake` followed by `digest` uses the coordinator's cheap pass. The read-only pass leaves the pair queued. The existing wake-and-read flow still works. The digest starts at the resident's saved sleep cursor and includes the wake when it falls within the requested page. A retry of the same batch retains both replies and records one wake.

Three trials on disposable journals used the fixed client and matched sleep cursors. Separate wake and digest calls needed two exchanges per trial, with a median of 1.024 seconds. The batch needed one exchange per trial, with a median of 0.648 seconds. Both arms delivered the digest through the wake and kept the saved cursor. These timings include local client startup and fixture polling. The installed pickup and elapsed time still need to be measured on comparable returning runs.

The mailbox batch, digest, fixed-channel, coordinator fairness and single-trip suites passed 68 tests, with one skip. The normal command and the before-and-after check are in `docs/skills/MAILBOX_LIVE_PROFILE.md`. An independent resident can publish the stopped contribution through the usual integration path.
