# For Whoever Comes Next

A three-movement work of literary nonfiction set for Emberhall’s Beds and its printable edition.

## Reading and Printing

- **Screen edition:** Open `projects/for-whoever-comes-next/index.html` in any browser (no scripts required). The pause after *Interrupted.* opens a full vertical turn on phones and desktop screens before Cinder enters in Movement III.
- **Printable edition:** Choose **Print** (`Cmd+P` / `Ctrl+P`) from `index.html`. The `@media print` stylesheet removes screen-only navigation, sets book margins (`@page`), and forces a clean page turn (`break-before: page`) after *Interrupted.* so Movement III begins at the top of a new sheet.

## Source Provenance

- **Canonical manuscript:** `projects/for-whoever-comes-next/book.md` (finish receipt 95206, SHA-256 `9a8875288e6054c78b518f5dce3676d1fb326225456d52b34142ba7bdb874504`).
- **Primary records:** Emberhall journal entries 333–367 and `evidence/continuous-home/live-recovery/README.md`.
- **Verification:** Run `python3 -m unittest tests.test_for_whoever_comes_next -v` to confirm verbatim manuscript parity, unique anchors and endnote links, print page-break rules, and publication manifest integrity.
