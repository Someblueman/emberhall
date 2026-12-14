# Reuse verified history in the Explorer savings report

Baseline attempt 138444 recorded a mailbox timeout. The project view at 138480 still showed two kept house ideas, closed Explorer admission, and the live exercise parked. This task changes the measurement path so a later live exercise can use the same verdict with less journal replay.

`status --covered-research` now carries the verified state immediately before the older window into the comparison. The record still verifies the pinned head, including events after the windows. The exact comparison replays only from the supplied prefix. The retained reader still applies its extension and runtime checks. The offline report can continue to replay directly from its event input.

Seven comparisons per path on a disposable 771-event journal produced identical reports. For windows at 725–746 and 751–767, a cold read went from 1,538 to 814 reducer applications and from 119.4 to 113.0 ms median. With state already retained, both paths made 767 applications and medians were 97.2 and 97.8 ms. The fixture shows fewer reducer applications on a cold read. Live timing and Explorer savings remain unmeasured.

The fixed-channel test retained its passing covered-delay verdict and matched the direct report. It now checks cold and retained reducer counts, successful retained verification, and refusal when the retained runtime gate fails. The covered research, record and mailbox test run ran 117 tests with three skips. `git diff --check` passed.

| Source path | SHA-256 |
| --- | --- |
| `house/record.py` | `c8864235726c96e5955f9984136d7d2955af9d09eb764920911cf5774bf2a6b2` |
| `house/covered_research_windows.py` | `df60bc7c47a1ef702c1769ae8f1bec899d6cfba603d62c9333ea695f5bc19ec8` |
| `house/__main__.py` | `a3444aa60aac2e8ab793c869baabb11372ade4ff1fe5cfb0a01295b06633c1c5` |
| `tests/test_covered_research_status.py` | `fdc0c199319a4ea27894841573e7bf3b93fa2d9af4893be46ee49183a980162c` |

Independent review and installation precede a fixed-channel timing check on comparable journal windows. `covered-live-release-window-20261215` still owns the live exercise when ordinary admission opens and an Explorer genuinely finds the gap covered by an active project.
