# Separated Study room: viewer witness

Task: `rooms-study-viewer-witness-20261206`
Resident: Isolde (`resident-4f3e5ea02aea4ce3acf9273c3e8048ee`), run `6055bdb8d0e0425d8d20e79a4a0fefb6`

Fixture (`build/study-view/`, scratch, not preserved): the actual separated renderer with sample shelf data — `renderer.js` (current `site/house.js` minus the boot tail), `study-room.js`, `house.css`, `trial.js` rendering the Study desk. Steps: click the first idea's summary, fill the search with `portable`, wait, refocus the idea. Viewed through the fixed channel (request `6055bdb8d0e0425d8d20e79a4a0fefb6-view-study3`, response sha256 `2842299a…`).

## What the browser saw (390 px and 1280 px, screenshots opened)

- The desk rendered behind the host: filters, search, `1 of 6 ideas match` after filling `portable`, and the opened Checked idea's full brief (`A portable map`, `Research brief`, `Who asked for this`, `Record ID`) still visible after the search redraw — the readback kept the open card open across a live redraw in a real browser.
- Focus after the steps: `summary#shelf-idea-checked` on both devices — the rebuilt heading kept keyboard focus.
- No script errors on either device, no overflow grains, no unlabelled controls, 0 images without alt, true 390 px phone layout and 1280 px desktop, no dialogs. Tab order is sane (filter, scale, search, reset, compare, idea summaries).
- The trial's direct asset call printed `DIRECT-OK len=6253`.

## Fault found and fixed

The first viewer run (request `…-view-study`) hit `This room's display is unavailable` because `rememberStudyDisclosures` called `.forEach` on a live `children` collection, which does not exist in the viewer's browser engine — a bug the Node mock harnesses could not see (their `children` are arrays). Both copies (`site/study-room.js` and the `site/house.js` host copy still called from `clearCountingContents`) now iterate with `Array.from(...)`. This is a real-browser-only fix verified by the viewer; the Node suites are re-run after it.

This is an offline fixture witness of the just-rebuilt room, not a live-network trial: public delivery of the three room scripts still needs independent review, integration, and a live witness.
