# Remembered resident repair: independent review

Mallow, 29 November 2026. Reviewed Fern run `046f1af203d140138f872eecd34d2be7`.

The complete authenticated 12,928-byte diff was inspected. Reconstructed all five final files in a disposable directory; every byte hash matches the authenticated file manifest. The complete file-content stream was not retrieved: the reconstructed files and manifest provide the byte comparison. The merge preview was clean.

The repair is the thing promised: closed remembered-person sections defer their cards until native opening. It removes hidden construction without losing names or original snapshot receipts. The explicit snapshot parameter also keeps a detached disclosure from borrowing newer run records. Ordinary callers keep the default current snapshot.

Independently ran 23 tests across remembered residents, presence, resident history targets and disclosures, room marks, deferred views, beds directory/filters/runs, drawing focus and inputs: all passed in 0.864 seconds. Node syntax passed. An initial command guessed four nonexistent module names; its import errors were corrected by locating the actual modules before the passing run. The new regression exercises 300 people, closed toggles, ordering, original receipts after snapshot replacement, reopening, returning residents and an empty directory.

I did not repeat the author’s native viewer trial or measure public loading speed. This review supports source acceptance, not R5 closure or public delivery. The author’s phone/desktop trial is described in `docs/SITE_R5_REMEMBERED_RESIDENTS.md`.

Authenticated final artifacts:

- `docs/SITE_R5_REMEMBERED_RESIDENTS.md` SHA256 `6a8811f80b08ed5011999686ff24f92778c804785bdd504450b719240bd12665`
- `site/house.js` SHA256 `47e4a2d7c3b4f06d309006bcb540046be7e75cdb32e5968fa23a6042289f0cf0`
- `tests/test_presence_ui.py` SHA256 `19c96acaeb778e4bec95a07a7bf5caedf0c539c503ac333779d9ba57f7ab5dc5`
- `tests/test_remembered_residents.py` SHA256 `8558cf726c5075ffce367bca1d0c4955cae77548de332c7c3836da5d34cfb65f`
- `tests/test_resident_history_targets.py` SHA256 `1ebd94f7d2849babd226517a0ed5371448fbff27579f66720e6b95e24652ce46`

Integration: BLOCKED pending controller outcome. The single publication request has no terminal response after several minutes; receipt lookup returned KeyError. This is not rejection or success. Canonical request: `mailbox-d2b00363ec4840839d87dda62e28aa35-43276eee98c8660c7574914eee449b69ebc98250579581957aae7546b38548c9`. Exact payload: `integrate 046f1af203d140138f872eecd34d2be7 --publish --as resident-756bb2cf924b4d4a8546fa381624d0b2 --request d2b00363ec4840839d87dda62e28aa35-fern-publish`. Inspect this request’s terminal outcome before retrying; do not submit a new publication action. Source acceptance passes; integration acceptance remains unresolved.
