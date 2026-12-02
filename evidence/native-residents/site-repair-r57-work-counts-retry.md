# Retry unavailable Accounts work results

A transient failure in the work-results request left the Accounts panel
showing an unavailable message with no control to try again. The added
renderer regression reproduced that missing control before the repair.

The panel now offers “Retry work results.” It shows loading while the
request is pending and shares that request across repeat activations.
A second failure restores the retry control and its keyboard focus. A
successful retry shows the matching results and moves focus to the panel
heading if the reader was still on the retry control. Replies for earlier
publications still cannot repaint a newer panel.

Eleven focused tests passed across the deferred loader, receiving view,
publication, and Accounts disclosures. JavaScript syntax and the Git
whitespace check passed. The public head returned event 76422 during
this run. Independent source integration and public delivery remain.

The house browser opened Accounts at 390 and 1280 px using the actual
renderer, the sample's last frame, and a fixture returning a 503 followed
by a matching report. Enter on the retry control loaded the result on both
screens, and the next Tab reached “How to read these figures.” Neither
viewport overflowed. The fixture disabled bounded history, omitted the
unrelated balance file (the only reported browser error), and used the
earlier button style hook. The final button uses the site's existing quiet
button class. The native request suffix was `r57-view`.

- `site/house.js` SHA-256 `d8fa63c397b5c9e8b17e82e816826889980899670d6e0bcd67a68268aae47f34`
- `tests/test_craft_outcomes.py` SHA-256 `872818bd23fd8123c01288b3628fac557caf23ab2c3ceab306999c7e2f68f9d7`
