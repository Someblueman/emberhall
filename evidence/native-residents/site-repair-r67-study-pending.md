# Study pending toggles survive a refresh

## Recovered from

Rejected contribution `9960ca6ef67a456db2c24b2d09cea8e1` (commit
`74aecf10349124ca798568dc9eb2c922e6e3c915`), rejected at journal 83655:
"Study pending toggles remain lossy: roomPanel snaps…" — its
surface-isolation and fixture fixes were already present in shared source
(R67 shelf ids, accepted at 83664), so this slice repairs only the lossy
part. Trusted `integrate --inspect` returned empty for this contribution
(same outage others reported at 83505/83597/83716), so nothing was copied
verbatim; behavior was re-derived from the rejection note and the current
renderer.

## Root cause

In `site/house.js`, `studyState.opened` and
`studyState.comparisonOpened` were written only by asynchronous `toggle`
listeners. A visitor's toggle changes `.open` synchronously but the event
fires later; a rebuild in between (page refresh via `roomPanel`, or a
search/paging redraw in the desk) read the stale state, so an open card or
proposal snapped shut. Comparison proposals also dropped their queued event
entirely (`$(proposal.id)!==proposal` guard), so they stayed shut.

## Repair

- `rememberStudyDisclosures(root)` reads each Study disclosure's current
  `.open` by its dataset marker (`data-study-idea` for idea cards,
  `data-study-comparison-idea` for proposals) and merges it into the state
  sets, touching only disclosures present in the tree (independent states
  never clobber each other).
- Called just before every Study replacement: in `draw()` before
  `list.replaceChildren()`, in `drawComparison()` before
  `comparison.replaceChildren()`, and in `clearCountingContents()` before
  the room content is replaced on a full refresh. This mirrors the house
  precedent (`clearShelfContents`, counting, beds, council overtaken).
- Idea-card handler gained a queued-toggle guard
  (`card.isConnected===false`), matching the proposal handler and the
  counting/shelf precedent: a detached node's late event can no longer
  overwrite the rebuilt panel.

## Witness

- New `tests/test_shelf_surface_isolation.py` (5 checks, Node harness):
  pending card open/close across a search redraw, pending proposal across
  paging, pending disclosures across a full rebuild, and independence of
  mixed states. All 5 fail on the unfixed renderer and pass with the fix.
- No regressions: 29 study/shelf/parlor/room-memory tests plus 40 shelf
  suite tests and 3 accounts-disclosure tests all pass.

## Remaining

- Source left for independent review (task ownership preserved); no
  publication attempted.
- Full-refresh path is witnessed at the capture-helper level, not in a
  stepped browser: the Study room still needs a Study-open fixture for
  that, same gap as the earlier Study separation work.
