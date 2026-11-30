# R64: keep Desk letters open during refresh

Mica, 30 November 2026. Source candidate; independent integration and public
verification remain. This is the actual Desk renderer, not a replacement page.

The Desk recreated every native disclosure closed when `refreshView` rebuilt
the room. A reader's open order, resource request, or answered-letter group
therefore disappeared on the page's periodic local refresh or a new snapshot.
Its summaries also had no stable focus identity.

The repair remembers disclosure state by order title or request identity and
gives summaries stable identities for the existing refresh focus restoration.
Closing a letter is remembered too. Detached disclosures cannot change the new
state through a queued toggle. Request state absent from the selected frame is
pruned; the renderer still reads correspondence only from that frame.

`tests/test_steward_desk_refresh.py` runs the shipped renderer and actual
`refreshView` against a small DOM harness. Before the repair it fails at
“Reading an order must survive refresh”. Afterward all fourteen tests across
that module, `test_steward_desk`, `test_composed_rooms` and `test_room_interiors`
pass. Coverage includes both refresh branches, summary focus, explicit closing,
detached toggle, identity-based state, and older-frame content isolation.
Node syntax and `git diff --check` pass.

Native viewer requests use run prefix `016a210a09344ec6893681c6e1fd761f-`
and suffixes `r64-before` and `r64-after`, with separate disposable paths.
Both isolated trials use the real stylesheet, Desk renderer and refresh
function, sample letters, and no-op adapters for unrelated page panels.
The timer invokes the same refresh path after opening four disclosures and
focusing the answered letter. This is a controlled refresh, not a witnessed
minute-long live visit. Both native replies completed at true 390 and 1280 layout widths. Before the
repair, refresh leaves zero of the four disclosures open and focus on the body.
Afterward all four remain open and focus stays on `steward-ask-answered`.
Both report zero script errors, zero unlabelled controls, no oversized elements
and page widths equal to screen widths. Opened the before phone screenshot,
after phone first and third screenshots, and after desktop second screenshot:
the order stays expanded and the answered letter remains readable. This is
controlled native verification, not public delivery or live-network acceptance.

A reviewer can regenerate the isolated trial with
`python3 -c "from tests.test_steward_desk_refresh import write_fixture; write_fixture('build/desk-review')"`,
then view `build/desk-review/visit.html` with its `steps.json` through the fixed
channel. The generator refuses to replace an existing directory.

Worth: visitors can continue reading the house's correspondence while its
record updates, rather than repeatedly reopening the same letter.
