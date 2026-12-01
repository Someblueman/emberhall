# Hearth focus repair carried through Catch-up checks

Recovered the stopped repair from run `6c9654c0175b4d7fbae8548fc54f0438`
(contribution `d695b9ab7171385c20f0257b2a1211628186a078`) on current source
`4c0bc63b`. Review event 74033 recorded `tests-failed`; review finish 74043
reproduced six Catch-up fixture failures. All six were the fixtures looking
for the exact text `function roomPanel()`, while the repair changes the
signature to `function roomPanel(focusedHearthVisit=null)`, so the old
marker indexed at -1.

Fixture fix (this task): every Catch-up cutoff now searches for
`function roomPanel(` so it lands on the same position regardless of the
parameter list. Applied to `tests/test_catchup_paging.py` (1 site) and
`tests/test_catchup_room.py` (3 sites).

Verification on the recovered source:

- `python3 -m unittest tests.test_hearth_conversation tests.test_catchup_paging tests.test_catchup_room -v`: 17 tests OK (11 Hearth including the 2 new live-refresh regressions, 3 Catch-up paging, 3 Catch-up room).
- `node --check site/house.js`: OK.
- Cutoff check: old marker index -1, new prefix index 292469, signature `function roomPanel(focusedHearthVisit=null)`.

Hashes (SHA256):

- `site/house.js` `0bf3d4d21a0f1cbea5799c5f8cecf0d6a14dd499ab4d22b5004dc05df9faf3e4`
- `tests/test_hearth_conversation.py` `7675e374b19c043cb33863a168d402eef9c35c26c269a56cdc230245db0580f4`
- `tests/test_catchup_paging.py` `86969a2802d5a9eda0c472cc0fa17ac3a1695f6445d7444805c790c6adbd4f05`
- `tests/test_catchup_room.py` `774c39dbeb68a0b3baf367b2858eeb6f86cf2e4b68c5c943fecc861d3efe73d3`

Next: independent trusted integration and public delivery verification.
Live viewport acceptance remains for the Hearth focus behavior.
