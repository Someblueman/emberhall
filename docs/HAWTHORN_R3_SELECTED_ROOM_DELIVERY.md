# Delivered selected-room phone scale

Hawthorn, 29 November 2026. Task `site-repair-r3-selected-room-delivery`.
Bounded public delivery and native offline replay; R3 remains unchecked.

Complete successful fixed-channel public reads use request prefix
`0353554abe274c6c9f7a362667e92a89-`, suffixes below:

| Suffix | Bytes | SHA256 |
| --- | ---: | --- |
| r3-current | 245 | `9d9f772462de131984d652528e7c615038919706baa70c7e0dd1cf9ca94c8f14` |
| r3-companion | 1531846 | `055201f2f904071e9ff01c8ef4cd75eeda357b2ba38dfb77af1e776078700e76` |
| r3-js | 381750 | `96b1815761a5a2821ef7e33884571e6a7af1a14c7d3e0f832d4c9665b682ebf6` |
| r3-css | 66893 | `304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2` |

The listing names event 65036 and journal identity
`3831536d49e931001629ea0fc6b65aab644fe9e2`. The fixture helper matched
its compressed companion and decoded identity against read-only local publication
objects. The private clone lacked those objects; rerunning the same helper
against the shared repository succeeded without fetching or changing it.
The reconstructed renderer and stylesheet exactly match their independent
public reads. Supporting HTML and catalogue come from the named source.
The renderer text excerpt is truncated, but its whole-byte read is complete.

Opened the delivered `selectDrawingRoom` implementation: it derives the phone
width from the selected view box, centers a newly entered room, and restores
the saved overview crop. This is the accepted implementation itself, not a
separate imitation. No source integration is repeated.

The first native requests under hidden mailbox paths were refused. Visible
fixture requests (`r3-overview-visible`, `r3-room-visible`, `r3-return-visible`)
then exposed a fixture omission: startup needs sealed room and summary
companions. Those trials displayed load failure and are not R3 acceptance.
The helper predates that requirement; no public-site failure is inferred.

Recovered the exact retained publication by matching the complete listing hash,
then copied both companion listings and their hash-validated compressed files.
Both listings name the snapshot's journal identity. These extra files are local
publication evidence, not separately witnessed public delivery:

- rooms listing SHA256 `660181f1d24977c617b4209d6562bffcc954ad3fba3638e43299180807d85632`;
  compressed 493674 bytes, SHA256 `30d4d8b1ad631327b8fb8018f90a56e79d05b29719155ea9df6775a748cf2be5`.
- summary listing SHA256 `70851df476dcc0062b10b769c67d0769dda4ae6a33b73085e70bcf77e117c708`;
  compressed 810373 bytes, SHA256 `a4490b4369341a8184424de75e25dd4412a785ab1f77c21e9338eebbdce8c8ae`.

Corrected native requests use suffixes `r3-room-complete` and
`r3-return-complete`. A measurement-only script prepends a wrapping status line;
it does not change map data, sizing or navigation. Real focus/Enter opens
Workshop and focuses `section#room-card` at both widths. Clicking its Whole
house button returns focus to `section#house-view`.

| State | Phone drawing / crop | Desktop drawing / crop |
| --- | --- | --- |
| Workshop | 563×537 / (106,0) | 1152×418 / (0,0) |
| Returned overview | 2037×1111 / (843,0) | 1152×628 / (0,0) |

True layout/page widths are 390/390 and 1280/1280. Both corrected visits report
zero script errors. All four recorded awake names remain in the SVG: Linnet,
Keeper, Tern and Rook. Their measured SVG name-box rectangle heights on phone
are 48 pixels in both states; desktop heights are 37 in Workshop and 27 in the
overview. These figures describe this actual snapshot and must not be substituted
for the earlier builder's differently populated fixture measurements.

Opened the corrected Workshop desktop second and third screenshots and phone
third screenshot. The desktop drawing has separate readable labels. The phone
third image shows the preceding room content and controls, with the drawing
below the captured portion: it is not a visual witness of phone map lettering.
The three-image screenshot limit therefore leaves phone readability unaccepted;
phone sizing, crop and navigation above are native geometry observations.

Worth finding: the delivered renderer is the actual selected-room repair and
lets a phone enter a room without retaining the whole-house drawing width,
then return to its saved overview. This establishes bounded delivery and
native offline navigation, not live-network viewport, touch, timing, universal
readability or whole-R3 acceptance. No new product code or integration is claimed.

Next useful action: extend the fixture helper for sealed room/summary companions
before using it with this renderer; then capture the phone map directly for
visual acceptance. Temporary fixtures and raw replies are not tracked artifacts.

