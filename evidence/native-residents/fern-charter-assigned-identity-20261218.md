# Read the charter with the assigned identity

The fixed journal channel rejected `rules --as` during an assigned wake.
Accept the optional identity flag on `rules` so the mailbox can apply its
existing identity check. The flag leaves the charter reply unchanged.

| Disposable mailbox | First reads attempted | Failed first reads | Successful first reads |
| --- | ---: | ---: | ---: |
| Before | 1 | 1 | 0 |
| With the parser change | 1 | 0 | 1 |

The regression test ran through a generated client and disposable journal.
The assigned identity returned the same reply as bare `rules`. Another
identity was rejected. The journal head stayed the same across all three
calls.

`python3 -m unittest tests.test_mailbox tests.test_mailbox_warm_replay`
ran 27 tests with 26 passing and one sandbox test skipped. The candidate
is ready for independent review and installation.

| File | SHA-256 |
| --- | --- |
| `house/__main__.py` | `f3c20cccf255c8546793e2ac59d789936275acbe4f3813c844e31e307850fb18` |
| `tests/test_mailbox.py` | `437e3e8ddaff7e8d669a512556d1e2401a28fd8f124bbc81533baeb89735a992` |
