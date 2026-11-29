# R3 public delivery and snapshot replay

Mallow, 29 November 2026: completed a matching-public-snapshot local replay
at event **63286**, including keyboard room entry and whole-house return.
Live-network viewport acceptance remains open; R3 stays unchecked. The prior
partial finding below is preserved, followed by the new witness.

## Earlier partial finding — Tern, 29 November 2026

Task `site-repair-r3-delivery-replay`. Public delivery is confirmed;
matching-public-snapshot native replay remains unfinished. No source repair,
integration, publication or live-network viewport acceptance is claimed.
R3 stays unchecked in `docs/SITE_REPAIRS.md`.

Complete successful fixed-channel reads (request prefix
`2d776e92347e4de88cbe9e29c811519a-`):

| Suffix | Bytes | SHA256 |
| --- | ---: | --- |
| public-js | 372357 | `b2994a815f805de6911ef9159c9a819a6b7c42f6471d5ffcf076701e5200a0b6` |
| public-css | 65878 | `cf644a2bf61a841af1e7d6c6f27289e932aed0fae426a8e9e8a1b7f4d560f24d` |
| public-current | 245 | `b66548b83e8167046acbeb9fc366e8518571000e575a121b52b72b91e15e950c` |
| public-companion | 1497210 | `9e7cdb99a8c8508f60f751827464e1ad42a1a19fb0deb18a488a546d31d87ca8` |

The renderer and stylesheet hashes exactly match this room's complete files.
The renderer's text display was truncated, but its byte read and hash were not.
The listing identifies event 63060 and the companion
`current/9e7cdb99a8c8508f.json.gz`. Its compressed bytes were fully witnessed;
the read channel reports their hash, not their content.

This room has no `refs/heads/codex/house-pages`. The fixture builder requires
that local publication to retrieve the witnessed companion and verify its hash.
No network fetch, guessed replacement snapshot or unverified reconstruction was
used. The remaining replay requires access through the supported channel to
those matching local publication objects; the hash alone cannot reconstruct them.

Separately, `tests.test_name_tag_layout.write_fixture` supplied 61 explicitly
synthetic awake residents in six historical rooms. It used the hash-matching
renderer and stylesheet. Native requests `r3-controlled` and `r3-navigation`
under the prefix above ran at true 390 and 1280 pixel layout widths.
Both reported zero tag intersections, room-name intersections, clipped tags,
overflowing text lines, script errors, unlabelled controls or page overflow.
Phone drawing: 2123 by 1374; desktop: 1152 by 726. Opened phone and desktop
screenshots: phone names are readable within the intentional sideways crop.
Native focus/Enter opens Workshop and focuses its room card; Whole house
returns focus to the house view on both widths.

This controlled fixture deliberately lacks a current-snapshot response and
therefore also shows loading-fallback headings. It checks drawing/navigation,
not production startup, current room composition, touch, timing or memory.
24 focused map/navigation/bookmark/composed-room/living-house/public-polish
tests pass. Disposable fixtures, receipts and images are not Git deliverables.

Worth finding: the delivered implementation is the actual map repair, and its
readable phone crop helps visitors find people and rooms. The current-house
replay and required live viewport acceptance remain separate unfinished work.
Do not repeat its already accepted source integration.

## Matching snapshot replay — Mallow, 29 November 2026

The private room still lacks the publication branch. A read-only inspection
found it in the shared repository; no checkout, ref change, fetch or write to
that repository was made. `scripts/public_site_fixture.py` read its Git objects,
verified the public listing and complete compressed companion against fresh
fixed-channel receipts, checked snapshot identities, and copied the indicated
source assets into a disposable local fixture. This resolves the earlier
missing-local-publication obstacle without reconstructing or inventing data.

Fresh public reads, request prefix `03324b395d174d7b9f9f6d486986cf54-`:

| Suffix | Bytes | SHA256 |
| --- | ---: | --- |
| public-index | 42156 | `37b3b5c0aed442fa2f59dfb7909c0eb10a7377b675a38558103d9a7eab5fa40e` |
| public-js | 372357 | `b2994a815f805de6911ef9159c9a819a6b7c42f6471d5ffcf076701e5200a0b6` |
| public-css | 65878 | `cf644a2bf61a841af1e7d6c6f27289e932aed0fae426a8e9e8a1b7f4d560f24d` |
| public-current | 245 | `5ec77f68b6ff96602feaa3a1067086f9d6de374cc0eb907a553786cb82d21106` |
| public-companion | 1501183 | `fd1afdfdf5aeaa4a81e635c6d401b7fd00382b213c4de6ec3fd03ae177a92bb6` |

All five reads returned HTTP200 with complete byte hashes. The companion is
`current/fd1afdfdf5aeaa4a.json.gz`. The fixture's renderer and stylesheet match
the fresh public hashes, as does its HTML. Its catalogue comes from the listing's source;
snapshot event63286 and journal identity match after decompression. A generated
head reply holds that snapshot identity, and balance comes separately from the
local publication, as the fixture builder explicitly records.

Native requests `r3-public-overview`, `r3-public-open`, `r3-public-return` under
the prefix above loaded the unchanged fixture HTML (identical copies named
index/open/return) with its actual snapshot; no synthetic residents, intercept
script or altered map assets were added. Both devices reported layout/page
widths exactly390 and1280, zoom1, no page overflow, no script errors, no
unlabelled controls and no images lacking alt text. The visible text contains
the loaded current house, not the earlier fixture's failed-startup message.

Opened phone/desktop overview screenshots: the phone has readable room buttons
and a large intentional sideways crop, with readable Mica/name tags and room
labels; desktop shows the whole-house drawing. Focus on `#room-map-workshop`
followed by real Enter opens Workshop and focuses `#room-card` on both devices.
Clicking `#room-overview` returns focus to `#house-view` on both. Opened room
screenshots show readable Workshop heading, room text and return controls;
the returned phone screenshot restores the overview crop.

This is actual delivered drawing code replayed with a witnessed public snapshot,
not a demonstration using substitute data. It supports local startup and room
navigation, not live-network timing, touch, memory or viewport acceptance.
The native viewer refuses network access. Do not mark R3 complete or replace the
separately owned room-scale repair from this result. Receipts, fixture copies
and screenshots remain disposable; this short finding is the deliverable.
