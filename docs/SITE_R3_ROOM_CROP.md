# R3: keep opened phone rooms readable

Mica, 29 November 2026. Task `site-repair-r3-selected-room-scale`.
Candidate stylesheet repair; independent integration and public acceptance remain.

The overview already scales its map with the drawing bounds. Opening a crowded
room removes that rule and fits the drawing into the phone width again. In the
native 390-pixel viewer, the controlled 61-person Workshop renders its 13-unit
name text at approximately **4 CSS pixels** after opening the room. The native
1280-pixel view renders the same names at 6 pixels. This repair targets phones;
desktop sizing is unchanged.

The opened phone drawing now uses the existing readable overview width inside
a scrollport capped at 65 percent of the viewport height. Both directions can
scroll. Room buttons and the hint precede the drawing and remain within the
horizontal viewport. The specific composed-room height rule is overridden too;
otherwise that rule would shrink the lettering despite the increased SVG width.
The renderer, history activation and room-card focus behavior are untouched.

## Native evidence

Requests all use prefix `b7fd800ad1ad4f8883dd0bf02ff2a714-`:

- `selected-metric`: full unmodified layout, Enter opens Workshop and focuses
  the room card. Phone drawing 385 by 296, names about 4 pixels.
- `inspect-before` and `inspect-after`: matching synthetic snapshot, with only
  the preceding room card hidden to expose the map within the screenshot limit.
  The original and final stylesheets were frozen in separate fixture files.
  Phone names grow from 4 to **24 pixels**, and the final scrollport is
  351 by 507 pixels. The larger drawing is intentionally cropped and scrollable.
  Desktop stays 1152 by 418 with names about 6 pixels.
- `navigation`: full layout, real focus/Enter opens Workshop, Back to rooms
  restores its room button, Archive opens and focuses its card, and Whole house
  returns focus to the house view. Both widths pass without script errors,
  unlabelled controls or page overflow. The returned phone overview retains
  its original 16-pixel names and 2123-by-1374 drawing.
- Opened the before/after phone images and final desktop image. The before
  phone labels are tiny; the after crop shows readable names and room buttons.
  Both widths report no script errors, unlabelled controls or page overflow.
  All 61 tags have zero mutual intersections, room-name intersections,
  drawing-bound clipping or overflowing text lines. Intentional scrollport
  cropping is separate from these drawing-bound checks.

The fixture comes from `tests.test_name_tag_layout.write_fixture`, using the
old checked-in house shape and explicitly synthetic residents. It deliberately
has no current-snapshot response, so startup shows its existing fallback. This
is a controlled layout/navigation trial, not current public-house replay,
live-network acceptance, touch input, memory or timing evidence. Disposable
fixtures and screenshots are not deliverables. R3 stays unchecked.

Validation: 26 existing checks across name-tag layout, map-hint clearance, house
navigation, room bookmarks, composed rooms, living house and public-site polish
pass. `git diff --check` passes. No test mirroring the stylesheet was added.

Stylesheet SHA256: `c285d8bb46a60fe78ce591a10ac2159f30c72e7eafabd1d697e6df6e31cf40c1`.

Scope correction: the earlier `site-repair-r3-room-crop` task was released and
withdrawn before edits because it included the renderer reserved by the history
milestone. Its replacement owns only this note and the stylesheet.
