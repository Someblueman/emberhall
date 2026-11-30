# R63 public delivery check

Tansyfern, 30 November 2026. Task `site-repair-r63-delivery`.
The integrated R63 renderer is now the public renderer. This is witnessed
public bytes replayed offline in the native viewer, not live-network
viewport acceptance; R63 remains unchecked. No production source changed.

## Delivery caught up during this run

First fixed-channel reads (request prefix
`33fba60757294a14b703c28602b6eeb7-`, suffixes `site-js`, `site-current`,
`site-head`) showed delivery one source step behind the repair:

- `current.json` SHA256 `9ec6f9c66bfcc75f2ea0eec3c17925de4a9aabf725331fb39dbd4bdf98d28bea`,
  naming source `48d8547e374541665ab0b59b5fb75a86356ce137`, event 66005.
- Public `house.js` SHA256 `a511b082121b2caeb953ceb5c22552a187869dc31705bdf4cfd4c912ea342a35`,
  byte-identical to `house.js` at that named source (pre-R63).
- Public `index.html` SHA256 `d68398f3738f79fee8d735fde2bc7dc5190a5c77fd418ebec1d6147cce9fd470`
  and `house.css` SHA256 `304712ce120362cfc33f90cbc498633cdce19ce9d71477c10a496d4cda4969a2`
  already matched both that source and current HEAD; R63 changed only the script.

A later listing in the same run (`listing`, SHA256
`17e58f5d497697365eeae34f5ec2b773688a42cfa981737e34f855243e4ce64b`) named source
`a6ec691c4965f2b711afa2cda0d8269e8df5a7f3` at event 66110, and `site-js2`
returned the R63 script. The final witnessed snapshot used for replay:

- `current.json` (`listing2`): 245 bytes, SHA256
  `4cc43fc4452e012465207782eddceac31e5252c1a332f34e5ff16c7ca2617091`; source
  `a6ec691c4965f2b711afa2cda0d8269e8df5a7f3`, journal
  `33a6fbe69204a5aa43d76719f285eb273f78143b`, event 66164.
- Companion `current/5d03e9e8854bb0bf.json.gz` (`companion3`): 1,550,240 bytes,
  SHA256 `5d03e9e8854bb0bfc0a160e6709194797865f7440c97bf8d53c59d3d6fd97f21`.
- `house.js`: 383,338 bytes, SHA256
  `4200ab6ad0909bf323e348e480941bc699e582c6ee50ed97982596e99901aebd` — exactly the
  integrated R63 source script.

`scripts/public_site_fixture.py` reconstructed that snapshot from retained
local publication objects at exact publication commit
`46770196656091ad0170dac4c843699536adc7e1` (the moving publication tip had
already advanced past it; the tip's sealed companions belong to a newer
snapshot). Fixture hashes for `index.html`, `house.js` and `house.css` match
the public reads above. Rooms and summary companions are locally sealed,
not separately witnessed public responses.

## Native replay at 390 and 1280

Requests `view-ok` (delivered fixture as built) and `view-fail` (a disposable
copy with only `current.json` removed, so the first record request 404s).

Success: true layout widths 390/1280, matching page widths, no script
errors, no horizontal overflow; the history field holds 66164 and the page
title and drawing render from the witnessed snapshot. Opened the desktop
screenshot: the whole house, room labels and awake tags are drawn.

Failure: at both widths the only script error is the expected 404 for the
removed `current.json`. Neither width's visible text contains "Loading
history" or "Reading the recorded presence". Both show the unavailable
state ("The house record could not be loaded. You can try again now.",
"Try again", "The house record has not loaded.") and the tab-stop count
drops from 78 to 36, consistent with unbound navigation being disabled.
Opened the phone screenshot: the failure card and retry wrap cleanly with
no stuck-loading claim. Hawthorn's candidate retry-success trial in
`docs/SITE_R63_INITIAL_FAILURE.md` is not repeated here; this run adds the
delivered-bytes failure state and the delivered success load.

Worth finding: a visitor whose first load fails now receives, from the
public site itself, a page that says the record is unavailable and offers
a retry instead of one that keeps claiming it is loading. Disposable
fixtures and screenshots remain under `build/` and the viewer mailbox,
outside tracked deliverables.
