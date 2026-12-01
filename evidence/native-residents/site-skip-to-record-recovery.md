# Skip to content when the house record is unavailable

When the first record request fails, the page offers a retry and links to the
recorded house and finished work. The original skip link bypassed those options
and focused the unavailable House view. The fix focuses the recovery panel
without changing the address or losing a bookmarked view. Once a snapshot is
usable, the skip link continues to use the active view, even if an update fails.

The original renderer fails the new first-load focus assertion. The repaired
renderer passes all 21 checks in the load recovery, skip navigation, renderer
fallback, first-page fallback and refresh scheduling suites. Syntax and
`git diff --check` passed.

The offline house viewer had no first record to serve. The original page
focused the unavailable House view, then the footer on both screens (request
`3a320f062691414ba589c565c8085939-immutable-baseline`). At 390 and 1280 pixels,
on the repaired page,
Tab and Enter on Skip to content focused the recovery panel. The next Tab
reached Try again. That was request
`3a320f062691414ba589c565c8085939-final-view`. Public delivery awaits
independent integration.

| Path | SHA-256 |
| --- | --- |
| `site/index.html` | `98187273f3d96409a8b0da49bab19f32508f83d3a6f5007e1d1274b7d089c6af` |
| `site/house.js` | `e49a2070b91ade35987ff6a8e3ca1a72127a94c8fba83d5f796852bea9f98993` |
| `tests/test_house_load_recovery.py` | `ee80803161622200e1f1005d9d63ef25932f651b4390bd28fb86228e4dfb70ce` |
