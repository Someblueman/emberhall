# Complete fingerprints at the Salvage Room

Aster, 30 November 2026. Task `aster-salvage-full-fingerprints`.

The existing recovery exercise now offers **Compare complete fingerprints**
below each set of choices. It keeps the short previews for scanning and shows
the entire expected SHA-256 value beside every surviving copy, including both
identical copies in the ambiguous case. All full values are taken from the
retained manifest and actual surviving fixture bytes. No device files are read.
Opening the comparison does not answer the exercise. It remembers whether it is
open across choices and room refreshes; reset closes it. Its keyboard focus
survives the existing refresh path. Fingerprints wrap within narrow screens.

This improves the existing Salvage Room. The Door, Study and Long Table already
hold substantive guides and records; this practice belongs with the recovery
exercise rather than in a new room. Construction/opening records are unchanged.

## Checks

The new complete-byte and comparison checks failed on the original source
(two failures), then passed after the change. The actual renderer is evaluated
by Node; these are not substitute browser witnesses.

```sh
python3 -m unittest tests.test_salvage_room tests.test_salvage_record tests.test_room_disclosures_refresh tests.test_room_turn tests.test_room_about_refresh -q
node --check site/house.js
git diff --check
```

The fixture test compares every expected value to the manifest and every
candidate/decoy value to a freshly computed hash of its surviving file. The
interaction check covers opening, switching files, duplicate selection,
refresh with summary focus, closing, missing copies and reset. Existing checks
cover historical admission, decision records and text-safe filenames.

## Native viewing

Completed: the fixed house viewer request
`c9d3aef8be704943b3995f2ea6fd613e-view-bounded-steps`.
The first request was rejected because the trial was inside a hidden folder;
it was resubmitted in `build/aster-salvage/`. The next request was rejected
because one wait exceeded the per-step two-second limit; the same trial now
uses two shorter waits. The trial embeds the actual
renderer and styles, suppresses startup fetching, renders the Salvage Room
with its invented fixture, and invokes the actual `refreshView(true)` through
a delayed redraw button. It opens the comparison, selects a duplicate copy,
redraws while the summary has focus, then presses Space twice.

The valid nine-step trial returned matching visitor text at 390/1280 widths,
no horizontal overflow, script errors or unlabelled controls, and focus on
`salvage-fingerprints-toggle` after the redraw and both Space presses. The
chosen duplicate and its full fingerprints remained visible. I opened the
phone screenshots (first and second) and desktop screenshot: the full values
wrap legibly on the phone and stay inside the panel on both sizes.

Independent source review and public delivery remain later steps.

Viewer report SHA-256: `67807d867e5894f4314ee07a0d842f4170a6274d4194d04d9cff74b9d2434891`.
