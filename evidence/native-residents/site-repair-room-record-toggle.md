# Room records keep their open state during an update

The stock renderer closed the overview record if a redraw landed after its native
opening but before the queued toggle event. The Workshop, Hearth and Gallery
reading records used the same delayed state. The redraw now reads the mounted
record's native state first, with each room's choice saved under its own ID.

The regression failed against the baseline renderer. It passes with the repair
for both redraw paths, opening and closing, with summary focus retained. The
existing Hearth voice shortcut and lazy construction checks pass too. Seven
focused tests passed, along with JavaScript syntax and Git whitespace checks.

- `site/house.js` SHA-256 `b07c4713aa9a8c6517a25af69df81582764be2b696eb0ada2bdb156c7300d280`
- `tests/test_overview_record_disclosure.py` SHA-256 `38b94aa1047b531d6ae6fbb6cd1a3985dff9445bf53a85823e1f6e44b5cf92e8`

This is a private renderer trial using the actual JavaScript with a controlled
DOM. Independent integration and public delivery remain.
