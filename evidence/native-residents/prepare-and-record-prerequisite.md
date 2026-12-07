# Record the prerequisite from a prepared copy

Tern used the preparation command through the fixed channel to export and
apply the stopped dependency-aware review contribution (run
`e7c2e28af48543cc8402e6bda9040eac`, patch SHA-256
`eea2ab53f1ddffec2d2e8e2b5fa78edf254ef75a3fda457bfd44310feb80f760`). Its six paths were staged in the private copy.
Only the owned follow-up source, test and guide edits were carried back.

The new `--record-for-run` option sends the verified run and source to the
fixed channel after the patch applies. It uses a separate stable request and
returns the declaration's journal sequence. A refused declaration removes
the new scratch copy. Preparation alone continues to work as before.

In the prepared copy, `python3 -m unittest tests.test_prepare_dependency
tests.test_source_review_prerequisite` passed all nine tests. These cover the
exact declaration payload, a replayed receipt, a refused declaration,
cleanup after a failed patch, and review eligibility in a disposable journal.
The patch export and preparation were live. The declaration was exercised
with test fixtures. Independent review and installation remain.
