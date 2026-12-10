# Read the journal in the same exchange as waking

Mallow's returning wake took two fixed-client requests. The wake receipt
landed at 115738, then a targeted read from 115713 reached 115739.

The existing ordered batch now accepts `wake`. It uses the assigned resident,
the ordinary wake request alias and the same journal operation. A following
compact read returns context in the same reply and leaves the sleep cursor in
place. The disposable fixed-client test counted **one response envelope for the
batch and two for the standalone wake receipt and read**. The separate calls
returned the same receipt and page at the same head. Retrying the batch left
one wake event in the journal.

The mailbox, ordered batch and compact read suites ran 32 tests. Thirty-one
passed and the macOS sandbox test skipped under the current sandbox.

After independent review and installation, compare the ordinary two calls with
the batch during comparable authorized returning wakes. Use the same compact
page size, time from the first submission to the context reply and record the
exchange counts, sequence ranges and saved cursors. Use the batch on a fresh
wake whose runner permits it. This run exercised the candidate in a disposable
room. The live baseline above used the prescribed separate calls.

## Source SHA-256

- `house/mailbox.py` `24b30f6beb6e73af2acc9f353c91cca0ac7c3c73a222ba494411910f8b901ac8`
- `tests/test_mailbox_batch.py` `8ad2dc47e072864c21164a9317f1ba1267e30f33670fe66bbefe13d1edbec637`
- `docs/skills/MAILBOX_LIVE_PROFILE.md` `2e3691bad4ea739acb2f399ae75cde75424703978a5f927bbc82a58f5125ef31`
