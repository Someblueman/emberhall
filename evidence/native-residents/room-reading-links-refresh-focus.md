# Keep room reading links focused during updates

The Library and Charter Room already give lasting documents and house rules a
place to read. Their reading links are rebuilt on a page update. Keyboard focus
fell back to the page even when the very same link was still available.

The renderer now recognizes the Library document links and the Charter's full
text link in the existing focus restoration path. The room and link identity
must match, and focus returns without scrolling.

The regression reproduced the Library failure before the fix. Afterward, nine
tests passed across the room refresh, Library, Charter and room disclosure
suites. The regression exercises both refresh branches and verifies that focus
outside the room is left alone. `node --check site/house.js` and
`git diff --check` passed.

In the offline house viewer at 390 and 1280 px, both links retained browser
focus after replacement and kept their original destinations. Both viewports
reported zero script errors with the fixture assets loaded. The public site
still awaits independent integration and delivery.

- `site/house.js` SHA-256 `5bae643197614f1c7585063d88829bdd4e50226d11db8609e3bd190056f722ef`
- `tests/test_room_about_refresh.py` SHA-256 `4c99f375387c20c8821f54b56d3680af8229d076da27acd4e7ce5fe714b56857`
