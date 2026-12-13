# Make Review Clock audit failures visible

The combined Review Clock report now returns an error when the outcome audit
fails. Older source versions without an audit function still produce the
aggregate measure and mark the audit unavailable.

I ran the report before and after on the same disposable saved state. It
contained one pending assignment with a null deadline. The aggregate measure
could count the assignment, but the audit could not compare its deadline.

| Report command | Exit code | Standard output | Standard error |
| --- | ---: | ---: | ---: |
| Before | 0 | 530 bytes | 0 bytes |
| After | 2 | 0 bytes | 196 bytes |

The old response gave an empty list of violations and marked the audit
unavailable. The new command reports the invalid comparison on standard
error and emits no JSON. This is a disposable check of the report command.

All 26 tests in `tests.test_review_clock_report`,
`tests.test_review_clock_measure`, and `tests.test_review_clock_before_cohort`
passed. The report suite covers successful output, older-source compatibility,
and the failed-audit exit. `git diff --check` passed.

- `scripts/review_clock_report.py` SHA-256 `a96c5d1e9e5d3d15fd5f5457f0bac682885688388752cb0df987b84c4285a1de`
- `tests/test_review_clock_report.py` SHA-256 `64e99e927be9b2438439c866b505573b91588a296d1b4feb37b8db1a9dc005ba`

Independent integration is next. Live milestone measurement still needs
thirty settled requests. The installed meter at sequence 127956 counted
5 decisions, 0 expiries, and 25 pending requests.
