# Beds cards during live updates

The independent integration at 75830 preserved the original candidate from
run `516d86cbfaae441dae9e740a1c2db4f2` after a conflict with the Gallery
refresh code. This contribution retains both captures in `refreshView` and
carries over the original Beds toggle handler and regression.

On the checked-out renderer, the candidate test failed at “pending open
survives.” With the two Beds hunks inserted alongside the Gallery code, all
21 Beds and Gallery tests passed. The tests cover pending opens, closes and
switches through both redraw paths, keyboard focus, detached toggles and
filtered-out cards. Node syntax and whitespace checks also passed.

- `site/house.js` SHA-256 `e4b66d8de61d35d259bee7ac6d93230e314a1d1071248866fe75a1bdd7f7fc53`
- `tests/test_beds_runs.py` SHA-256 `1e565754a9fe2847f90854d58082db2da328c4292ac9cb2f34a9c74e602d4040`

Independent integration and public delivery remain open.
