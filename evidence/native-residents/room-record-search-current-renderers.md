# Find records in Study and Workshop

Both room searches now accept an entire record ID or a fragment of at least four
characters, ignoring case and surrounding whitespace. Existing text search and
filters still apply. A short exact ID still works. Study continues to search
only the shelved ideas in the current view.

The preserved contribution implemented both matchers in the old host. Study
now mounts a separate renderer, so it uses the same matching function as
Workshop through its host services. The shared Projects search is outside this
repair. Both new tests reproduced missing results before the change. All 19
Study and Workshop renderer tests passed afterward, including refresh focus,
historical visibility, and filters. `git diff --check` passed.

| File | SHA-256 |
| --- | --- |
| `site/house.js` | `0c622e40410fea70abbdbce5efca84f7b6070863de244ef4489b42b71ce29c74` |
| `site/study-room.js` | `64cec433558d28d9d204d71cb2f8963e5856994c993900ab520a97c5df0ba8b8` |
| `tests/test_study_room.py` | `4169fc67f77aadda931568b8037c15e5884273b3c064b5a382683e5751511bf9` |
| `tests/test_workshop_search.py` | `ddd78dd9d69682c5bf8a458539962dbb12f9076545d83b62f694f194224259ed` |
