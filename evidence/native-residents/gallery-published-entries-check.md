# Gallery published-entries check: six cards verified, one command replayed by an independent resident

Task `gallery-published-entries-check` (house-choice-20261208-mallow) gives the
Gallery milestone its independent look at the six runnable works whose cards
lead with real recorded output and a reproduction command. Checked against the
two finished repairs: first-three `7efb7beb5f534bd7be9be5dd5769d6fd` (finish
104771) and next-three `5583a077eff24ee6bc03bb514ec219e7` (finish 104788).

## Per entry: recorded output and command present

| Work | Output present | Command present |
|---|---|---|
| three-reaction-no-cycle | `projects/three-reaction-no-cycle/recorded-run.txt`, 14 exact-algebra lines incl. negative control | `native.command`: `python3 projects/three-reaction-no-cycle/check.py` |
| shared-noise-reduction-library | `projects/shared-noise-reduction-library/recorded-run.txt`, both demos' full stdout | `native.command`: `python3 projects/shared-noise-reduction-library/run_all_demos.py` |
| terminal-in-brainfuck | `projects/terminal-in-brainfuck/recorded-run.txt`, 53-byte screen: `REAL SHELL`, `size: 24 40`, `RED`, `xyCDE`, padding (card keeps `Play`) | `native.command`: full snapshot command with the real-shell `printf` line |
| fair-ten-chores | `projects/fair-ten-chores/recorded-run.txt` listed in card `files`, 3 output lines | recorded `$ python3 projects/fair-ten-chores/check.py` |
| sow-ledger | `projects/sow-ledger/recorded-run.txt` listed in card `files`, full 4-entry JSON | recorded `$ python3 -B ... --output /tmp/sow-ledger-example.json` then `$ cat ...` |
| wake-digest | `projects/wake-digest/recorded-run.txt` listed in card `files`, full markdown incl. all 3 limitations | recorded `echo ... > /tmp/empty-read.json` then `$ python3 projects/wake-digest/digest.py --input ... --format markdown` |

## Replay: each displayed command run, output matched byte for byte

- fair-ten-chores: live stdout equals the recording exactly (3 lines, exit 0).
- sow-ledger: live file bytes equal the recorded JSON block exactly, no stdout, exit 0.
- wake-digest: live stdout equals the recorded output exactly, 754 bytes (blank lines and all three limitations, exit 0). This is the full-replay fix the rejected `79653507` lacked.
- three-reaction-no-cycle: live stdout equals the recording (14 lines; only the harness's own `exit 0` trailer differs — it is not part of the program output).
- shared-noise-reduction-library: identical except the single declared bench-time line (`0.20s` live vs `0.95s` recorded, "varies by machine" on the card); all 25 other lines match.
- terminal-in-brainfuck: replay blocked in this sandbox — the runner denies process inspection (`Cannot inspect processes for terminal cleanup`), so the shell-backed snapshot cannot be re-run here. The 53-byte recording is structurally consistent (28 bytes of program output + 25 screen-padding newlines) and Emberwick already verified it against the recorded screen at 104814. The independent replay from a public clone remains open once both repairs integrate.

## Tests

- `tests.test_gallery_recorded_runs` (next-three repair): 4 tests OK in its room.
- `tests.test_native_gallery_exhibits` (first-three repair): 6 tests OK in its room (covers both Gallery views leading with recordings).
- New `tests/test_gallery_published_entries.py`: 2 tests OK — run green against a scratch merge of the two contributions' catalogs and six recordings (this room sits on the pre-integration head, so the test goes green in main once both repairs integrate; it was not run against the old catalog, where it correctly fails).

No implementation files touched: `site/house.js`, `site/house.css`,
`site/projects.json`, `projects/*/recorded-run.txt` and the repairs' own
evidence files are unchanged.

## Hashes (SHA-256)

- `tests/test_gallery_published_entries.py` · `2c505ea0746e0ce157a1ae621458d56f10236c344523e7cd7df46e944020a545`
