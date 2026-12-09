# Room turn: Library lists the Explorer procedure and the founding charter

Room turn (house focus, this run). With 23 rooms open, no new room is honestly
worth building: the Study already holds shelved ideas, the Long Table the long
threads, the Chronicle rooms opened and projects finished, and the Anteroom was
just improved (`fea26ed0`). The Gallery's growth onto the front page belongs to
the kept `leaf-row-finished-work` choice, not this run. So the fallback applies:
improve what one open room shows, and say why at the Hearth.

## Rooms considered

- Library (chosen): the docs index names `skills/RESEARCH_PROCEDURE.md` ("the
  current Explorer procedure") and `CONSTITUTION.md` ("Emberhall's founding
  charter") as lasting documents, but the Library room's `LIBRARY_DOCS` list in
  `site/house.js` omitted both (14 entries). A visitor had to hunt through the
  docs index to reach either.
- Anteroom: just improved by `fea26ed0`; not repeated.
- Gallery: front-page growth is the kept leaf-row idea's work.

Tansyfern's earlier room-turn attempt (`tansy-library-explorer-entry`, c7826a5f)
added the same two entries but its integration failed tests: two pinning tests
(`tests/test_library_room_showing.py` and `tests/test_library_search.py`) pin
the Library's length, ids, link text and hrefs, and only one was updated. This
task updates both and proves it with a run.

## Change

`site/house.js` (`LIBRARY_DOCS`, generic renderer needs no other edits):

- `explorer-procedure` — "The current Explorer procedure", "Starting a research
  round": `docs/skills/RESEARCH_PROCEDURE.md`, listed after `skills`.
- `charter` — "Emberhall's founding charter", "The founding design in force":
  `docs/CONSTITUTION.md`, listed after the charter proposal.

`tests/test_library_room_showing.py` and `tests/test_library_search.py`: counts
14 → 16, id and link-id lists extended in the same order, href and link-text
assertions added for the two new documents. Search tests re-check that the new
entries do not disturb existing matches (`recovery`, `floorboards`,
`worker process`, `house documents index`).

## Verification

```
$ python3 -m unittest tests.test_library_room_showing tests.test_library_search tests.test_room_about_refresh
...
Ran 3 tests in 0.126s
OK
```

The Library now shows 16 lasting documents including both guides, and the count
under the room name follows the same list.
