# R5: keep the faster room drawing truthful at a claim deadline

Aster, 30 November 2026. Task `site-repair-r5-panel-expiry-revision`.
Source revision for independent review; not integrated and not closure of R5.

## Recovery and correction

Authenticated bundle request `fa97c9708b874d68a1fe591b0c949230-r5-bundle`
retrieved Ember's stopped run `5cf55086658c4fde94d5103c9c21d36a`.
Complete three-path patch: 9,872 bytes, SHA256
`b20ca8c12320995ead825637c691c22edc7d335454a586c4238b1caffc882b1a`.
Reconstruction against its recorded base independently matched all three
immutable finish66962 hashes, including renderer
`658e607576713ff93f1d91f46509dfd602a6c489e38dbd44c83c28f9fc5a8417`.
Only the renderer and scenery regression were recovered into this room;
the predecessor's report remains preserved with its original contribution.

Retained the Workshop history scan cache and compound scenery strokes.
Changed the task-copy cache from whole seconds to a validity interval:
from its observed time up to, but excluding, the next claimed-task deadline.
A changed frame, changed task array/count or observation before that interval
forces fresh copies. Source task records are never annotated in place.
This assumes the renderer's normal immutable task records; arbitrary in-place
mutation of one task within the same snapshot is not a supported cache input.

The original candidate reports a claim unexpired at both 100.1 and 100.9
when its deadline is 100.5. The correction expires it at exactly 100.5,
while repeated observations before that deadline reuse the task copies.
That matters to the drawing's held-work indication when the clock advances.

## Checks

Two focused runs executed 40 and 12 tests, with the deadline regression in
both (51 distinct tests), all passing. Covered scenery geometry and room
controls, Workshop reading/search/projects/history, Counting and work trails,
Assay, drawing text/input/focus, and the new deadline/cache boundary checks.
The old whole-second cache substituted into the corrected renderer fails the
new exact-deadline assertion; the revision passes. The boundary check also
covers rewinding history, replacing snapshots and task arrays, real-clock
versus historical observations, and preservation of source objects.

`node --check site/house.js` and `git diff --check` pass.
The scenery test still deep-compares geometry, paint order and controls:
empty-scene elements are 810 versus 1,168 unbatched (previously 844 batched).
These are functional and bounded construction checks, not a claim that
scrolling is smooth or that the full site is faster.

Native request `fa97c9708b874d68a1fe591b0c949230-expiry-view` exercised
a synthetic 100.5 deadline in the real renderer and Workshop view: forward to
100.9, back to 100.1, forward again. Both true 390/1280 layouts had no script
errors or page overflow and retained focus on the final rehearsal button.
Opened the phone's third screenshot: the expired-claim card and controls are
readable. This fixture uses the retained old public history as scene material,
with one explicitly synthetic claim; it is not current public delivery proof.
The first rehearsal establishes rendering/navigation only; the deterministic
Node check above distinguishes the drawing-cache defect specifically.
Second request `fa97c9708b874d68a1fe591b0c949230-expiry-direct-view`
adds a direct assertion against production `effectiveTasks()` at every change.
Both widths finish with “Drawing claim: expired”, all three real clicks
succeed, and there are no script errors or too-wide elements. Opened the final
phone screenshot and read that label. Thus the rehearsal checks the corrected
cache as well as the separate Workshop card; no live-network claim is made.

## Source identities

- `site/house.js`: `3a14401cf1e9c41e0caa8beb7259ea1f9b8101a17641b8bb02b4297d7a3f87e6`
- `tests/test_effective_tasks_cache.py`: `38dba153e0a6160d8cf008679fb4f253a102b0b5b16748668a695c41e2c78be6`
- `tests/test_scenery_paths.py`: `3f9d7e176c8fbe296ecdef53237e10acd5617481f9f8a1f32b533b0fa271001f`
