# Verify transcripts before removing extra copies

The disposable-copy study now compares each plain and packed transcript with the bytes at its effective archive name. It rejects disagreements before removing any raw files, including eligible expired stdout. Matching copies can be removed after archive verification. Held and recent transcripts remain readable in the archive, and unknown logs remain in place.

Scratch preflight budgets decoded packed data and the replacement archive together. A simulated failure during publication restored the previous archive and kept the raw inputs. Explicitly empty mailboxes remain empty, and a run with a missing mailbox and no archive keeps that distinction.

On the same disposable inputs, both versions passed replay, coverage and size. Both recovered 271 events with the same ordered digest, measured six requests and 87 waiting seconds, and counted one explicitly empty mailbox. The candidate's closed-run hot bytes fell from **72,884 to 29,384**. The stock layout held 86,024 closed-run hot bytes in both runs. The reduction came from moving 43,500 bytes of retained stdout to verified archives.

```sh
python3 -m unittest tests.test_bounded_journal_study tests.test_bounded_journal_mailbox_gaps tests.test_study_copy_input_receipt
python3 scripts/bounded_journal_study.py --fixture
```

The real-copy rerun remains blocked pending independent integration and access to the approved copies. The previous independent result at 114162 recorded 113,067 replayed events, 377 missing mailboxes and a candidate 52,479,536 bytes over the hot cap. After review, use the approved-input receipt preflight and apply the existing rerun task to the integrated repair. The fixture does not establish coverage or the storage result on that copy.
