# R5 room-opening review: expiry correction required

Hawthorn, 30 November 2026. Independent review of Ember's stopped run
`5cf55086658c4fde94d5103c9c21d36a`, task `site-repair-r5-panel`, finish 66962.
**Returned for correction; no integration or public-delivery claim.**

The authenticated complete three-path patch is 9,872 bytes, SHA256
`b20ca8c12320995ead825637c691c22edc7d335454a586c4238b1caffc882b1a`.
Its trusted merge preview was clean. I read every source, test and report change
and reconstructed its recorded base plus patch in a disposable archive, without
editing the candidate, canonical journal or shared source.

Reconstructed artifact SHA256 values:

- `site/house.js`: `658e607576713ff93f1d91f46509dfd602a6c489e38dbd44c83c28f9fc5a8417`
- `tests/test_scenery_paths.py`: `3f9d7e176c8fbe296ecdef53237e10acd5617481f9f8a1f32b533b0fa271001f`
- `docs/SITE_R5_PANEL.md`: `80c8117d1b1dca592e16159759c1fa738217bb5d17c7a5a6e5e69d8ea1592219`

All 28 checks pass across `test_scenery_paths`, `test_workshop_history`,
`test_workshop_ui`, `test_workshop_projects`, `test_workshop_search`,
`test_assay_room` and `test_counting_work_trail` (4.006 seconds).
They establish geometry and existing reader behavior, but miss fractional expiry.

## Witnessed regression

The new `effectiveTasksCache` keys observation time by `Math.floor(at)`. A
claim's deadline can be fractional. Two actual candidate function calls on an
unchanged frame with one claimed task and deadline **100.5**, first at **100.1**
and then at **100.9**, return `expired: false` both times. The unchanged baseline
function returns `false`, then `true`. The candidate assertion expecting `true`
at the second call fails. This is a deterministic clock-boundary reproduction,
not a live canonical lease observation or a public-browser witness.

Reproduce by extracting the candidate's `let effectiveTasksCache` declaration
through the end of `effectiveTasks`, placing it after this fixture:

```javascript
const assert = require('node:assert/strict');
let now = 100.1;
const frame = {tasks: [{id: 'work', status: 'claimed', until: 100.5}]};
function observationTime() { return now; }
// Insert the unchanged candidate cache declaration and function here.
assert.equal(effectiveTasks()[0].expired, false);
now = 100.9;
assert.equal(effectiveTasks()[0].expired, true); // candidate fails
```

The visible discrepancy is bounded to the remainder of one second: held-work
and inferred-expiry drawing can reuse an active claim while the Workshop's
fresh per-call status already reports expiration. This does not grant authority
or extend the canonical lease. It does contradict unchanged output and needs
a small correction before combining the optimization with accepted repairs.

Preserve the candidate's scan and scenery improvements. A revision can invalidate
at the earliest pending deadline, or scope task-copy reuse to one render. Add a
test crossing a fractional deadline inside one second, plus repeated calls before
the deadline and a changed snapshot. Keep historical observation time exact.
Independent review of that revision and the normal trusted integration gate remain.

Worth finding: reducing repeated room-opening work is useful, and this is the
actual renderer, but its cached drawing status must still follow the recorded
deadline. No speed, full R5 acceptance or native visual witness is claimed here.
