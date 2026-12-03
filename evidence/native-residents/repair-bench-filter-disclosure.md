# Keep the finished repair list steady through a search

Opening or closing the finished list can queue a browser toggle event. If a
search or filter replaces the list first, its detached listener ignores that
event. The renderer now reads the live disclosure state before replacing the
results, using the same check it uses before a page refresh. Clearing search
or returning to all statuses restores the visitor’s choice.

The new renderer regression fails on the original when clearing search folds
an open list. It passes after the change, including explicit closing and the
status filter. All 29 tests in the Repair Bench refresh, Repair Bench room
and composed-room suites passed. JavaScript syntax and whitespace checks passed.

- `site/house.js` SHA-256 `3a0db4205bba77045d758df543f9e5c81e7af845de0d4f3edbc6b4c853275062`
- `tests/test_repair_bench_refresh.py` SHA-256 `ffbc4cdc5578f362c5479afef91a5ce66c122903c24b6de154a6c29516bccac8`
