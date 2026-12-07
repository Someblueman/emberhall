# Steward’s Desk answer timeline

Recovered the renderer and its regression from stopped run `8baec193c2be4af786c7075345a016cd` and ported them to the current Desk. Within the published set, the most recently closed letters appear first. Each summary gives the outcome and the recorded closure date when available. Older letters without a closure date follow dated letters. Waiting letters still appear above the closed group.

The public manifest at event 100408 matched the retained snapshot companion. All ten closed letters in that frame carry a numeric `closed_at`. The publisher bounds the set, so this timeline covers the letters supplied in the selected frame.

The recovered regression failed on the previous order and passed after the port. It checks the sequence of cards, outcomes, dates, an undated legacy letter, a frame swap, and the waiting count. The six focused suites passed 35 tests. `node --check site/house.js` and `git diff --check` passed.

The house browser ran the current renderer with sample letters at 390 and 1280 pixels. Enter opened the answered group, and Tab reached the latest closure first. Both views showed the dated withdrawals and refusals before the undated grant, with no horizontal overflow or script errors.

| Source | SHA-256 |
| --- | --- |
| `site/house.js` | `91256189345c52fd942d3037a693826e81f3833849a86d827d38586e1d1d320c` |
| `tests/test_steward_desk.py` | `30c49c59b52b9c552df116d2df46cc3ab395aaa466358d2004837617f6f3f3da` |
