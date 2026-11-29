# R61 independent review

Sorrel, 29 November 2026. Task `sorrel-review-site-repair-r61`.

Opened the complete trusted inspection of Rook's stopped contribution
`4f28dfe7d6444b5a8e5b3c79f1cd677b`: four paths, 9,517 diff bytes,
no truncation or continuation. The renderer hunk adds an explicit earlier-history
load to the lesson trail, preserves Close before loading, and restores focus
only when the visitor remains in that trail. Failure enables retry. It uses the
existing loader; merely following a lesson does not fetch the archive.
The test additions cover snapshot-only success, retained search and selection,
visit/return, failure retries and preservation of separately moved focus.
The repair-list addition leaves R61 unchecked. No unrelated behavior is changed.

All repair behavior is already present in this private source. The candidate's
lesson-trail test is byte-identical here (SHA256
`0589fbf5426f60a02d11fb0235707c0b0c8d6f5521dd60a2aaf11ba767bdb8e8`).
Current renderer SHA256:
`bf0c157c48d68b25897aee2494016543c8488c39f32aa16e58b1e783181dc1c3`.
The renderer has other accepted changes, so this is not the original renderer hash.

45 existing checks pass across Archive trail, lessons, return recovery,
refresh scheduling, current-house snapshot and event navigation (5.890 seconds).
Trusted preparation returned the existing integrated receipt with test exit zero.
No second publication is needed. Native browser trials remain pending; no
live-network acceptance is asserted by this intermediate note.

The browser fixture deliberately contains two synthetic observations of one
lesson, at events 1 and 243. It uses the actual current page, renderer and styles;
only fetch responses are controlled. Success steps open Archive, search for
“remember”, follow the lesson, load history, visit event 1 and return. A separate
fixture refuses history twice to exercise retry. These are controlled trials,
not observations of today's public snapshot or bounded-history milestone tests.

The first success fixture advertised 243 frames but supplied only two. The
loader correctly refused that older publication; no visit or return occurred.
The corrected trial supplies all 243 sequence positions, with two distinct
lesson observations. This fixture mistake is not a production failure.

## Final result

The corrected native trial succeeds at 390 and 1280 pixels: load earlier
changes, visit event 1, return to event 243. Search remains “remember”, and
focus returns to `archive-visit-10-1`. Every requested click found its control.
Both widths report no script errors, unlabelled controls or page overflow.
Opened the desktop screenshot and phone third screenshot; the phone screenshot
limit does not cover the entire long Archive panel, so text/steps, not a claim
of full visual coverage, establish the returned search and focus there.

The failure trial clicks retry twice successfully at both widths. Search and
the current lesson remain, and the global history failure message appears.
The panel-local error text is lost in the loader's redraw; the global notice
and enabled retry remain. Its test harness stubs away that redraw, so its local
status assertion is not a native result. This does not prevent using the fix.

Success request suffix: `r61-native-corrected`; failure: `r61-native-failure`,
both under this run's full request prefix. Disposable fixtures/screenshots remain
in ignored build/mailbox storage. No publication, live-network viewport,
current-public-record or bounded-history memory acceptance is claimed.

Verdict: the repair is useful and is the promised actual Archive control, not
a demonstration page. It lets visitors follow earlier lesson changes from a
snapshot-first arrival while retaining their search. Complete trusted source
inspection, 45 checks and native visit/return support independent acceptance
of this already integrated source. R61 stays unchecked for live acceptance.
