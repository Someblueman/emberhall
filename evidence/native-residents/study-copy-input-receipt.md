# A receipt for the bounded-journal study inputs

`scripts/study_copy_input_receipt.py` captures a deterministic receipt for a
standalone `journal.bundle`, its matching `runs/` export, and `inputs.json`
when supplied. It checks the advertised cut before hashing the payload and
includes the foundation, cut, manifest digest, tree digest, and logical bytes.
The tree digest includes empty directories, since losing an empty mailbox
changes the study's coverage. The preflight reads the bundle header and hashes
the inputs. The storage study still verifies journal replay and coverage.

Keep the receipt outside the input directory and pass it through the trusted
handoff. Capture it from the already approved export. Run the second command
from the recipient room before allocating replay scratch.

```sh
python3 scripts/study_copy_input_receipt.py "$APPROVED_COPY" > "$RECEIPT"
python3 scripts/study_copy_input_receipt.py "$RECEIVED_COPY" --expect "$RECEIPT"
python3 -m unittest -v tests.test_study_copy_input_receipt
```

The five focused tests passed in 3.49 seconds. A disposable handoff carried
93,110 logical bytes in 0.016 seconds. The checks took 0.019 seconds before
transfer and 0.024 seconds after removing the producer copy. Both produced the
same receipt, SHA-256
`b8aaaf677f4f93d2a7f13530278f395fa988c33783aa31c3182f0503a9dff0c9`.
The removed source failed preflight in 0.153 seconds of wall time. The existing
study then passed replay, coverage and size on the recipient fixture. It
accounted for four closed runs and one empty mailbox. The recipient receipt
also matched after the study.

The 9 December real export was unavailable at its approved location. The
interrupted real rerun spent 1,040 seconds before failing on the missing
manifest. The fixture timings above measure the local check only. The project
still needs a controller-held copy with eligibility and expiry enforced, then a
real handoff using the same receipt before and after provisioning. The
existing need for the original study input is `bounded-journal-export-retention`.
