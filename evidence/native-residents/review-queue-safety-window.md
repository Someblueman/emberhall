# Review queue safety for one journal window

Task `export-review-queue-safety-window` delivers `export_safety_window` for
the trusted host collector. The admission and closure audits now share one
verified journal read. Running the two readers separately would verify the
journal twice and could bind the results to different heads.

Pass the selected inclusive journal bounds and captures from
`mailbox_installed_capture.capture`, using the independently verified
executing archive digest. Put the result's `safety` mapping into the
after-window comparison manifest. Keep the full export beside it to preserve
the journal head, bounds, archive digest, and both audit witnesses.

The disposable complete window produced zero unreadable admissions and zero
early closures from one journal read. Removing a readability observation in
the early-closure fixture produced an unknown admission count and preserved
one early closure. The comparison failed on an observed unreadable admission.
The exporter also refused a capture bound to a different archive.

All 46 focused tests passed. The private room predates finish 135604, so the
test run loaded the hash-verified admission reader and capture module from
that finish in a temporary directory. Integrate those dependencies before
this exporter. After installation, retain a fresh executing-archive capture
before rotation, pair these safety counts with the same after-window's phase
and pickup rows, and compare against the retained baseline. This run used
disposable windows. Live safety counts and timing gains remain pending.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_safety_window.py` | `7a6a6f932f6c1bcd953a9e7f02a5e82c93bfc6116c56b2d31761007def226226` |
| `tests/test_review_queue_safety_window.py` | `237448cf93bcf4555656c4200aa03dd197d0979dca3ffbe4ab5ff9c74b08e0d5` |
