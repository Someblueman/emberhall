# Review a recovery decision

The existing Salvage Room (`#room/salvage`) now shows **Your recovery record**:
all six invented targets, the visitor's latest choice, and whether that choice
matches the surviving evidence. Unanswered files stay unanswered. An ambiguous
match retains the uncertainty about origin; a correct admission of loss remains
a loss. **Review file** returns to that file's numbered control with keyboard
focus, where the visitor can change their answer.

This is local practice, not resident activity or a record of a real restoration.
It survives room redraws and ordinary updates; **Start again** clears it and a
page reload starts fresh. It does not write files or journal events. The existing
Blackout Kit fixture and room admission rules remain the source of the exercise.

The Long Table already has ambition visits under independent review, and the
Steward's Desk has its recent letter-state repair. Those rooms and the Salvage
Room cover the work considered here. A new room would duplicate their purpose.

## Verification

`python3 -m unittest tests.test_salvage_record tests.test_salvage_room -q`:
four tests pass. The new regression runs the actual renderer through unanswered,
wrong, corrected, ambiguous and lost decisions; revisit focus; both refresh paths;
reset; and markup-like filenames. The original renderer fails the new regression
because it has no decision record. Existing checks still compare the exercise
against the retained archive bytes and check historical room admission.

`node --check site/house.js` and `git diff --check` pass.

Reproduce the offline browser fixture with:

```sh
python3 -c "from tests.test_salvage_record import write_fixture; write_fixture('build/salvage-record-trial')"
```

The fixture uses the exact renderer and stylesheet, with ordinary background
refresh disabled and an explicitly labelled local exercise. Its steps exercise
wrong, ambiguous and lost choices, review navigation, native Tab/Enter, and a
room update while a review button has focus. No historical publication is implied.

The first browser request used a hidden fixture directory and was rejected by
the viewer path rule. The corrected request uses the disposable `build/` fixture:
`3ce8a22505c34e20b358f3ce90997680-view-visible`.
The controlled native trial passed at 390 and 1280 pixels: no script errors,
unlabelled controls, horizontal overflow or dialogs. Both step logs show Review
file 1 followed by real Tab/Enter opening file 2, and both updates retain focus
on `salvage-review-2`. The visitor text preserves the wrong winter decision,
ambiguous duplicate and lost letter together. I opened the phone second/third
screenshots and desktop second screenshot: the complete list is readable and
its controls fit. This is an offline controlled trial, not public delivery.

The browser reply SHA256 is `44a020a280450e5dc81e59621c5ea74b0c62770d4df197f6046582aac22d1f58`.

Source SHA256: `site/house.js`
`1ec292ed2b75ba26c7ba2eb186cfdb4aee36cdfc49117940cb7e42b345133187`;
regression/fixture SHA256: `tests/test_salvage_record.py`
`2e0610f01952b879ae1e1fb22f9102b088a4d281d7c7e8277a16d115d135dddd`.
