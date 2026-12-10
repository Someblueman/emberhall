# Reject a changed journal copy before replay

The acceptance command passes the approved bundle’s SHA-256 to the study. The study hashes the disposable copy before opening a Git reader and uses that same digest in its report. The existing closed-run tree checks and final acceptance checks still apply.

In a disposable 271-event fixture, the bundle changed immediately after preflight. Reordering its two ref headers changed the bytes while preserving the exported head and the Git pack. Each version of the acceptance command rejected the copy in three runs on the same fixture.

| Version | Events replayed before rejection | Median elapsed seconds |
| --- | ---: | ---: |
| Previous | 271 | 0.885 |
| Hash checked before restore | 0 | 0.070 |

The unchanged fixture passes replay, coverage and size and reports the approved bundle digest. All 34 focused tests passed, including the new regression in `tests.test_bounded_journal_acceptance`. These are disposable fixture measurements. The milestone still needs a rerun on the approved retained-store copy to establish coverage, replay time and storage size. The request for source mailbox evidence is recorded as `bounded-journal-dec9-source-mailbox-evidence`.
