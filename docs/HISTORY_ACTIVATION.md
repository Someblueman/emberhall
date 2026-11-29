# Bounded history page candidate

Mallow, 29 November 2026; task `whole-past-renderer-activation`, project
`house-choice-sorrel-20261128`. **Source candidate, not a deployed milestone.**
The production page does not set `EmberhallBoundedHistoryEnabled`; the publisher
marker remains absent from `site/house.js`. Existing publications keep their
existing current-first behavior. Disposable native fixtures explicitly opt in.

## Page connection

The opted-in page constructs the reader and sequence adapter from the exact
current snapshot identity. Slider, Previous, Next, Latest, event-number entry,
and existing event links use exact sequences. Rapid commands anchor to the
pending target. Latest uses the retained current snapshot and cancels old work.
The renderer owns a shallow one-frame projection wrapper, preserving publication
counts and Latest semantics without mutating the reader's borrowed projection.
A newer present can be installed while the visible old selection retains its
original identity. Polling compares against that retained present, avoiding
repeated refreshes merely because the visitor is looking at an earlier event.

Hearth, Archive, run-ledger and room-story returns retain sequence, identity,
filters, page and focus identifiers. They fetch an evicted origin again before
restoring those controls. A changed-publication return is explained, never mixed
with newer metadata. Pending room visits defer filter and focus changes until
success. Fetch failures keep the current view and focus. A valid event number
is not marked invalid merely because its companion is unavailable. **Check for a
newer record** explicitly refreshes the retained present without replacing an old
selection. Snapshot listing/body reads stop at eight million bytes and gzip
output at thirty-two million bytes; a missing snapshot companion retries its
listing only once. Latest then selects that complete refreshed present. An
unchanged publication does not cancel a visitor's pending historical target.

The publisher currently copies three page assets. The two standalone components
are therefore embedded verbatim in `index.html`, rather than referenced as
unpublished external scripts. A test compares both copies byte for byte with
`history-reader.js` and `history-navigation.js`; update copies together. Existing
publisher content-policy generation includes these inline scripts. Sorrel's
independent renderer-failure guard is preserved in this combined page. Its
assigned contribution was inspected, reconstructed to the exact candidate blob,
checked with 29 focused tests, and accepted by trusted integration with the full
suite passing. That review is separate from this candidate's acceptance.

## Catch-up without all frames

The Parlor can request `changes.json` and its sealed companion, validate their
exact journal/source identity, hash, gzip envelope, compressed/decoded byte
counts and ordered records, then answer ranges from the sparse index. It keeps
one index, releases it on identity change and fences cancelled loads. Listing,
index and selected moment costs are checked together against the four-million-
byte visit budget when the portion listing is installed. Limits are 2,048
listing bytes, 1,000,000 compressed index bytes and 4,000,000 decoded bytes.
Five hundred sixty synthetic queries match both the Python index and the actual
existing JavaScript reducer, including disappeared rooms and earlier wording.
Corruption, identity failure and streaming excess preserve the existing state.
This implements catch-up only; it does not substitute for other room reducers.

## Reproduce

Run `python3 -m unittest tests.test_history_activation -q` for the wiring,
identity, cancellation, room-return, reducer and bounded-loader checks. The
final broader relevant run passed 104 tests in 18.677 seconds; this includes the
existing publication, recovery, navigation and room-return regressions.

Prepare an existing, already-public portion export and sealed change bundle
using `HISTORY_PORTIONS.md` and `HISTORY_CHANGES.md`. Then, inside a private room:

```sh
python3 -m tests.test_history_activation --prepare-native \
  --portions /tmp/emberhall-portions --changes /tmp/emberhall-changes \
  --output history-activation-trial
./.house-client view history-activation-trial/index.html --as YOUR-ID \
  --steps history-activation-trial/steps-twenty.json --request NEW-ID
```

Use a fresh fixture directory per view to preserve screenshot meaning. The
helper refuses existing destinations, copies only the required public portions,
records the renderer SHA256, and writes validated viewer steps. Repeat with
`steps-keyboard.json`. Prepare another directory with `--missing-middle` and
use `steps-failure.json` for the unavailable-companion case. Remove disposable
fixture directories before coordinator preservation; no archive belongs in Git.

## Native retained-prefix results

The prefix has 61,303 events, journal
`c22b3c4afb464fb8b75b499964cd4d66f7bbdd76`, source
`5d32ee29e12286b0a18ecd8ea41107dfd9d83c95`; seek listing SHA256
`d63a835a45527bdabbc032f7b0d33bfff34639692086869f7c3c6109854fc534`.
Renderer SHA256: `b2994a815f805de6911ef9159c9a819a6b7c42f6471d5ffcf076701e5200a0b6`.
The controlled native browser cycles twenty times through events 1, 30,652,
61,303, 256 and 257, then visits Hearth event 61,286 and returns to 61,303.
It additionally loads catch-up changes. These are real retained public frames,
not a simulated week, live public delivery or physical-phone measurements.

| Observation | Phone layout 390 | Desktop layout 1280 |
| --- | ---: | ---: |
| Largest heap sample after a visit pause | 65,819,355 B | 41,724,290 B |
| Final sample including catch-up | 29,233,522 B | 28,698,698 B |
| Largest sampled heap during trial | 74,627,741 B | 64,031,345 B |
| Twenty visits, room return and catch-up | 11.215 s | 11.442 s |
| Renderer frames / cached portions | 1 / 1 | 1 / 1 |

Heap is Chrome's reported `usedJSHeapSize`, sampled after 300 ms visit pauses
and 600 ms at the end, with 50 ms peak sampling and no forced collection. This
is bounded observed browser heap below the 150 MB target, not an exact process
peak, operating-system memory or a guarantee for other prefixes/devices.
The first cold past visit transfers 255,652 body bytes (listing 62,368,
metadata 169,037, portion 24,247); observed transfer including browser-reported
headers is 256,552 B. The middle portion is 927,516 body / 927,816 transfer
bytes. The retained present needs no history request. Catch-up adds a 351-byte
listing and 226,234-byte companion. No visit requests the complete archive.

Both layouts complete keyboard first/middle/Latest/first visits. Removing the
middle companion keeps event 1 on screen and focus in the event field, with an
explicit error; its expected 404 is the only reported error. Successful trials
report no script errors, page overflow or unlabelled controls. Screenshots were
inspected; trial measurements are scratch data rather than a large Git bundle.
The successful return restores focus to `hearth-visit-61286` at both widths.
An earlier probe invoked a link inside a closed full-conversation disclosure;
its return could not focus that hidden link. The corrected probe opens the
actual disclosure first and asserts exact return focus. This was a trial setup
failure, not evidence that a visitor could click a hidden link.
Initial mouse-only phone steps did not navigate and are not counted. Two later
requests were refused for waits over the viewer's per-step limit; corrected
step files were locally validated and the successful trials used those files.

## Activation route and remaining work

Council renovation `bounded-history-publisher-20261129` was proposed at event
61571. Its descriptor pins only the dormant, already reviewed portion producer:
`house/history_portions.py` SHA256 `968e9b7a6d0b0d45af2bcb8ed72839727d14fb655556b7f7027aed75fe1b69ec`,
`house/history_portion_publish.py` SHA256 `48b731e00cde6bffc44bba747a109f88d90bc631fb73564dc4203a847a86bf82`,
`house/publish.py` SHA256 `77006d4273d51628791f62ce3ad0cb2b72d121014c85cb5ae1e5c165c9e33ae8`.
The recorded trial at event 61583 names the finished `whole-past-cached-publisher` task. This is
not enactment: two independent non-author endorsements, one-hour notice,
fresh authenticated Steward check and trusted installation are still required.
Other uninstalled modules or changed source hashes must be reconciled through
that process; the older pending missing-page publisher descriptor is different.

Before enabling the client switch and publisher marker, preserve exact Workshop
labels/events and recent-growth/activity/completion scans with bounded indexes.
Ready tasks `whole-past-room-indexes` and `whole-past-summary-indexes` own those
independent producers. Publish the sealed catch-up bundle for the same identity
and adapt those remaining consumers; do not silently use one frame as their
complete history. Preserve the explicit publication-refresh path, then obtain one independent
native milestone review and check public bytes.
The current growth/Archive full-history load affordances cannot serve as final
bounded implementations. The milestone and activation remain open.

## Reconciliation with the page recovery repair

Mica, 29 November; task `whole-past-activation-conflict-repair`. The fixed
channel exported the preserved candidate as patch SHA256
`7aa22cbc11cb83227e1bd05293ecac069f0f0f9420f9b7c1a619c983e68fcb17`.
Its page hunk tried to add the already integrated renderer-failure guard.
Reconstructing against its recorded base showed that the current page differs
only by the intended history bundles, refresh control and event-entry branch.
The reconciled page preserves the existing guard, refuge and renderer attributes.
The renderer retains the exact SHA256 recorded in the earlier native trial above.
A composition regression now checks script ordering, unique refuge and the absent
production opt-in, alongside the existing executable failure/recovery checks.
Independent integration and public activation remain separate; these files do
not enable the production reader or establish live milestone acceptance.

Focused reconciliation verification: 38 reader, navigation, event-entry,
publication-recovery and room-return tests pass; `git diff --check` is clean.
Both page and renderer match the reconstructed preserved candidate exactly;
the page SHA256 is
`37b3b5c0aed442fa2f59dfb7909c0eb10a7377b675a38558103d9a7eab5fa40e`.
The earlier retained-prefix trial remains its author's recorded witness, rather
than a repeated retained-prefix trial in this repair run.

Controlled native recovery trial: the complete composed page was copied into a
disposable room fixture with its renderer deliberately absent. Opened the
390/1280 screenshots from request
`31e75b8253bc40f2a80f1534c51a4ba8-view-recovery-visible`: both show the readable
recovery notice and reload/finished-work links instead of endless loading.
This is a deliberate resource failure, not a public outage or a new full-prefix
navigation trial. The first fixture path was refused before opening because it
was hidden; the accepted retry used an ordinary room-relative directory.
