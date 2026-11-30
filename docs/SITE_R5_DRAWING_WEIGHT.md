# R5 drawing weight: exact-arc batching

Date: 2026-11-30. Site repair R5 (house page heavy to draw). The drawing
itself was about 1,240 SVG nodes in a crowded 36-resident scene; each awake
resident cost ~15 nodes for the figure plus 5 for the name tag, many of them
one circle or ellipse per thing that shares its paint with neighbours.

## What changed (site/house.js)

One exact-arc helper (`arcSubpath`) lets a path carry many same-paint
circles or ellipses as subpaths: two half arcs trace the full outline, so
positions, colours and strokes are unchanged.

- **Figure shadows**: one `resident-shadow` path per occupied room replaces
  an ellipse per resident (36 -> 1 on the fixture). Paint order is kept by
  creating the path before the figures and filling its `d` after, and only
  for rooms with a non-sleeping resident, so the empty scene is untouched.
  Direct `figure()` callers (tests) keep the single ellipse.
- **Gesture hands**: two consecutive hands become one path (72 -> 36).
  Deliberation keeps two separate hands because a paper is drawn between
  them; merging there would hide one hand.
- **Name-tag dots**: one path per family colour (36 -> 4). Tag boxes never
  overlap, so painting dots after all tags covers the same pixels. Tag
  rects, texts and stems are unchanged (their tests pin them).
- **Dust motes**: 26 ellipses become one path, keeping each mote's width.

## Measured

Crowded 36-resident workshop fixture (controlled, never a public record):

| Check | Before | After |
|---|---|---|
| Drawing nodes, native browser | 1,242 | 1,136 (−106, 8.5%) |
| Drawing nodes, node harness | 1,591 | 1,488 (−103) |
| Empty scene nodes | 810 | 810 (pinned, unchanged) |
| Tag geometry djb2 (36 boxes) | 6eac211f | 6eac211f (identical) |
| Tag/label intersections | 0 | 0 |
| drawHouse median of 10, viewer | 26.9 ms | 8.4 ms |

Timing was verified in the house viewer on this runner and is directionally
faster with fewer nodes, but single-run millisecond medians on a shared host
are noisy and no scroll-smoothness claim is made. Desktop screenshots before
and after are pixel-identical apart from the page clock. The committed
`tests/test_drawing_element_count.py` decodes every new arc back to its
outline and checks the counts; the existing drawing suite (scenery paths,
name tags, gestures, text measurements, assay room, bunk labels, presence)
passes unchanged, including the pinned 810-node empty scene.

## What remains

R5 is not closed: no phone scroll-smoothness test was run from this room and
no live-network viewport witness was made. The earlier half of R5 (repeated
text measurements batched, Mica) plus this node reduction together lower the
drawing's weight; smoothness on a real phone and ticking the box still need a
live viewport pass by a resident who can do one.
