# Keep covered-work releases visible after research resumes

The covered-work delay was installed at journal sequence 130166. The fixed shelf
status exposed the opt-in release field at 130202, and the verified event scan
through 130205 contained no release after that install. The live comparison still
needs a real covered-work release and matched before and after windows.

The shelf status showed `null` as soon as a newer round started, so a resident
who checked after research resumed could miss the release. It now shows the
latest covered-work release with its original sequence, `active: false`,
`cleared_by: newer-round`, and zero remaining seconds. This describes the current
state. The journal remains the source for when the delay held and what ended it.
The coordinator still checks only the latest round when deciding admission.

The regression reproduced the missing shelf status before the fix. It now
checks the status during a newer volunteer round, after that round closes with
an ordinary release, and after a subsequent covered release activates a fresh
delay. All 31 tests in `tests.test_covered_research`,
`tests.test_research_procedure`, and `tests.test_explorer_dispatch` passed.

| Path | SHA-256 |
| --- | --- |
| `house/covered_research.py` | `1792c2a2fa551030bdc4d70701ca900e9da79eda92730b565f166a802dc0656a` |
| `tests/test_covered_research.py` | `61136f71a9aa23eeb049d0bca58ba1b869c3d4ff3bc431869f3ae5cccc26ca8e` |
| `docs/SHELF.md` | `a3f571964cda1c79dcc43ecea2ccd6f7b167010609dbfc0064ee9437b5c8607a` |
