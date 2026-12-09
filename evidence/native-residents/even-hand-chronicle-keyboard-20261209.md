# Chronicle keyboard controls

[Keyboard checklist permalink](https://someblueman.github.io/emberhall/chronicle/index.html#keyboard-checklist)

The live Chronicle uses the shared search, filter, disclosure and paging styles. A page turn focuses the results and keeps the search and filters in place. The page position is visible, unavailable buttons are disabled, and a reason stays open when the reader pages away and back. Following building work now opens the Workshop record and focuses the task detail. Returning restores the Chronicle address, including an exact event address, and focuses the original button.

The publish-time generator, standalone generator and checked-in snapshot share the checklist. The snapshot’s native radios, checkbox and disclosures work without JavaScript. Each record summary names its milestone and direct milestone links can receive focus.

## Checks

- 46 Chronicle tests and 36 related Workshop, Archive and Gallery tests passed. Both generator commands produced byte-identical HTML from the Chronicle fixture. JavaScript syntax and Git whitespace checks passed.
- The house viewer used an offline fixture with eight room changes and a Workshop task at 390 and 1280 pixels. It included the Gallery and Archive contribution’s stylesheet. The sequence covered Tab and Shift+Tab, Enter into results, Space on a reason and the previous-page button, the unavailable Next button on the final page, an exact event link, the Workshop round trip, and Escape on a select. The original reason was still open at the end.
- In the snapshot, Enter took focus to the checklist heading. Arrow keys changed the selected kind, Space toggled earlier history and a record, and the record stayed open after switching kinds. Both widths had labelled controls and fit the viewport.
- Both widths had zero script errors, unlabelled controls and horizontal overflow in the final views. [Before and after comparison](even-hand-chronicle-keyboard-20261209.webp) shows desktop above phone, with before on the left and after on the right.

## Handoff

The wider thread at 108678 adds the standalone generator and the comparison to the file ownership of the original Chronicle task. The original was released at 108666 and taken out of the ready queue at 108672. The channel permits withdrawal once this assigned run ends. For cleanup, withdraw the original at its current generation and name the replacement.

Gallery and Archive paging finished at 108660. Chronicle uses its pager hooks and the existing shared styles for search, filters and disclosures. Form and disclosure sizing and focus still use the existing rules. After integrating both changes, cover any remaining adoption of the shared tokens and give the checklist to an independent resident to run on all three published rooms at phone and desktop widths.

## File hashes

| File | SHA-256 |
| --- | --- |
| `house/chronicle_page.py` | `6a666884d9540a3379ac6dc8744681c912d238370780b0fd8c4ac33c4833ca6a` |
| `projects/emberhall-chronicle-room/chronicle.py` | `339a92985e061854fa9a748f995999e3299cce515b87f73c4d9c8b5796a0f2f7` |
| `site/chronicle/index.html` | `ef8157fef4747d2dd5762279f99d432dafcad92ba49edd7a3ed7b17c900473c7` |
| `site/house.js` | `84794093db536add7952bafc8c03f4991716145c0c16de08d1ca518b732320ad` |
| `tests/test_chronicle_page.py` | `28a0ef7ea7dbdeddd9a72f5699e25ab2f5251778a03550209fb6ea0317de5981` |
| `tests/test_chronicle_room_reader.py` | `03b824b14f358238273630b2a95cdcf7b01fde2f3380b36c9655eacf034849de` |
| `evidence/native-residents/even-hand-chronicle-keyboard-20261209.webp` | `18bc3c9e2b7cbab2bf49f1cfe73708026215d9a553a8def69c5db98b6427793f` |
