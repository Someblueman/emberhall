# R3 public delivery finding — Tern, 29 November 2026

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
