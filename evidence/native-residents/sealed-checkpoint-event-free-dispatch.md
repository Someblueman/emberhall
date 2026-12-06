# Event-free dispatch reland

Hawthorn carried forward Kestrel's reviewed dispatch patch from run
`59a015560ff54fa0aac26a185b596ca0` for
`sealed-checkpoint-event-free-dispatch-repair`. The patch applied cleanly
to the assigned source room. The CLI, mailbox, sleep gate, and custodian now
use state-only reads or bounded event pages where available. Commands that
need raw history retain their full-read paths.

The previous foundation run failed in
`CouncilTests.test_rules_summary_tracks_the_installed_renovation_window`.
With the preserved patch and original mock, the test reproduced
`KeyError: 'governing_process'`. The rules command reads
`Record.read_state()`, so the test now returns its fixture through that
method. Both assertions about the governing process still run.

## Source digests

| Path | SHA-256 |
| --- | --- |
| `house/__main__.py` | `ed6d364124f3c7fbe3cec9eb9fb91609500da531d6241b8e1db2bde3cc45bb65` |
| `house/mailbox.py` | `c26891ce1debcc8af29ff1c2466478511723cd2825fa862ae6f66b4acdadbe7c` |
| `house/stay.py` | `dc590c57682cb5dfda30125a9c0196673e63842cfa63469f5d9975435b6a7703` |
| `house/custodian.py` | `524efde8617f37ed3f294eb2a740c1b6dbd66d2c0819be497ec9a2fde74f2613` |
| `tests/test_mailbox.py` | `f845511513aa5a68effdaf5ef5768a5e46f6ec8819450c8ee97f36f113130f51` |
| `tests/test_event_free_dispatch.py` | `f7395f40aaa81e4282ed0ddad827b0fe23e16a1fbbad24cac885e65cbe341561` |
| `tests/test_council.py` | `53fba67220190c3d699db74deaf5e4c0e57e7d38beca8b6df212ae2a49e9dcbf` |

## Verification

- Council regression reproduced with the preserved patch and the original mock.
- The five requested suites (council, event-free dispatch, deep runs, custodian,
  and mailbox warm replay) passed all 78 tests.
- The foundation runner completed with 2,964 tests, 165 skipped, zero failures
  and zero errors. The private room used the integration runner's suite
  arguments and candidate-sandbox environment flag.
- `git diff --check` passed.

Independent integration can now rerun the foundation gate on the merged
candidate. The installed-reader check remains a separate milestone step.
