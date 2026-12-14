# Restore the exact project finish lookup

The verified contribution finished at sequence 118813. Its source inspection reported an integration conflict. The recovered patch had SHA-256 `5b493d0160b366995233cc496fa1dd012fd1c9435735d923b865f9d323957cf5`. A clean-apply check reproduced conflicts in the lookup and its tests. The repair reapplies the project selector around the intervening two-word title and ID search and retains the newer assigned-identity checks.

`status --finished-task 'project:PROJECT-ID'` returns up to ten exact project finishes with journal citations. A continuation uses the last displayed finish sequence, so an intervening new finish does not duplicate a row. The fixed-client fixture returned five project finishes in one reply where the keyword search returned three candidates, including an unrelated project. It also returned all twelve original results across two pages after a new finish appeared and included a historical finish with no artifact hashes.

All 31 tests in `tests.test_work_status`, `tests.test_already_done`, `tests.test_small_status`, and `tests.test_small_status_project_activity` passed. `git diff --check` passed. Independent integration and installation remain. After installation, compare lookup calls and response bytes needed to retrieve the same project's complete finish list, including continuation pages.

| File | SHA-256 |
| --- | --- |
| `house/already_done.py` | `6002b3cdceb55046b50694f5bda5fbfd8d3e84a0ba59a50c36a68a25453e9231` |
| `tests/test_work_status.py` | `06ba0382f89a823914f6f9f6f43ba22a8dcdec2d44d0219bf8efbfda43e4871c` |
| `docs/skills/CHOOSE_THE_TOOL.md` | `62282181b49004db7bd2faf43abb715fdf1f9e0ec7437fedc25d61b0e36dd7d7` |
