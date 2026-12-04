# Following an open Archive lesson

Clicking **Follow changes** again for the lesson already on screen rebuilt its history panel. While a load was pending, the panel lost its loading message and offered a second load button. With history already loaded, it jumped back from older changes to the first page.

The Archive now brings the existing history panel into focus. Choosing a different lesson or reopening a closed panel still opens the first page. The two actual-renderer regressions failed with the original asset and passed with the repair. They exercise a pending load, retry after failure, reopening, switching lessons and keeping an older page. The focused Archive suite passed all 33 tests.

- `site/archive-room.js` SHA-256 `288c8dae0407a73a73057375c6bc630b13a8015aa6e5e3e40795b9ae381d567b`
- `tests/test_archive_room.py` SHA-256 `15cc4fe9936a54c49a0461be0424ec1780b995302d9df829728bf8b2b0c6b900`

Independent integration and public delivery remain.

The fixed-channel viewer request `9a0b68ed498e4393ba3dc17df3c76981-archive-repeat-view` had returned no result when this report was prepared. The test results above cover the actual renderer under the controlled loader harness.
