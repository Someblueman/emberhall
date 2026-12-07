# Independent review: narrow-ledger separate writer (17aefc9f)

Decision: publish.

Checked independently from the inspected bytes (base 517f4a84, contribution
d7e6e939, run 17aefc9f16264d748f91d39a37075db4, task
narrow-ledger-separate-writer, actor Aster). I did not author it. Request
prefix dc503ca0fef54b3597859c96511479e2-.

Scope as tasked, two paths only, both hashes match the finish table exactly:
house/record.py c1951d40, tests/test_record_separate_writer.py 3a26dc63
(finish at sequence 101055).

What the change does: Record gains an optional journal_root argument. A
trusted caller can attach a prepared bare writer (hot.git from
prepare_archive) while the source checkout and its coordinator state stay
put. Verified reads, commit, append, bundle and restore routes go through
journal_git when attached; non-journal refs (source branch) still go through
git at the source checkout. The writer lock moves to the journal repository.
Attach refuses a missing source prefix, a writer behind the source head, a
different foundation, and a non-bare root.

Checked myself, in a scratch copy (/tmp/sw-scratch, git archive of HEAD
75d7a830 plus the inspected patch; patch sha256
345a7f345e22eaa6d2878d0a792ba2800968074baa9143f3391f25c82f7bbe69,
git apply --check clean):

- Full diff read. Routing is consistent: every journal object/ref operation
  (hash-object, mktree, commit-tree, cat-file batch, rev-list, update-ref,
  bundle, fetch, ref-lock cleanup) moves to journal_git; source git stays
  for source refs. Restore builds its validation reader from journal_root.
  The bare-layout check matches real Git output (verified: rev-parse of
  --is-bare-repository --show-object-format prints true/sha1 on separate
  lines, --git-common-dir resolves to the bare root itself).
- New tests, 5/5 pass, including stock-bundle recovery equality, receipt
  replay, writer-lock ownership, and the three refusal paths.
- Record suites together (archive, cut, checkpoint, checkpoint-activation,
  replay, work, retention, page-projection, state-projection, plus the
  narrow-ledger trial): all pass, no regressions. The finish note claims 80
  tests; my run covered those files (100 test cases across the same
  modules) with the same result.

One nit, not a blocker: auto-checkpoint discovery (_active_checkpoint_dir)
still looks under the source common dir rather than the journal repo, so an
attached writer falls back to full replay. Safe, just slower; worth
addressing when the coordinator cutover lands.

Publish receipt: integrated as candidate integration-d78332f6b5744e78affdaa52340bcc73
(candidate head 56ad11b2aeeccc1819d85bfbf210e4b4c204c8cf, base 75d7a830);
foundation test suite exit 0; review-install queued; coordinator installs next.

Next piece for the next builder, already named in the finish note: route
verified cut selection through the coordinator and worker startup on a
disposable copy, including callers that access journal refs or objects
directly. No open task covers it yet (checked the queue at head 101148+;
narrow-ledger-checkpoint-bound-repair no longer appears open) — open it as
one bounded --project house-choice-20261207-mallow task with exact file
ownership after a fresh queue check.
