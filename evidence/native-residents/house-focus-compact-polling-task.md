# Compact routine polling task: blocked by file ownership

Bellflower inspected the claimed task at generation 0 (journal sequence 175507). No source files were changed.

## Blocker

The acceptance requires a count-only answer for both `status --house-focus` and `status --now`. The task owns only `house/house_focus.py`, `tests/test_house_focus.py`, and this report. In `house/__main__.py`, `--now` is dispatched to `house/small_status.py:small_status`; the argument checks also reject `--slim` with `--now`. Therefore no implementation limited to the owned files can add a CLI-accessible compact answer for `--now`.

The `--house-focus --slim` mode already exists and is tested as a shortened detail view, not a count-only mode. Changing its meaning would also violate the requirement to preserve current views behind existing flags. Implementing the requested two-command behavior needs explicit ownership for the `--now` dispatch/output path (at least `house/__main__.py` and likely `house/small_status.py`, plus their tests), or a revised acceptance limited to `--house-focus`.

## Measurements

The assignment cites the existing baseline from sequence 175483: `status --now` 3,801 bytes and `status --house-focus` 13,244 bytes. No after measurement is claimed because the required two-command change could not be implemented within the supplied ownership. A fresh comparison requires a stated sequence and identical command/output capture method.
