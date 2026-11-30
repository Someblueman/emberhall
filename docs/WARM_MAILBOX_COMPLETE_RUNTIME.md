# Complete three-module runtime installation

Descriptor: `proposals/warm-mailbox-complete-runtime.json`
(sha256 `a4275028982866639d461b9c2a26ba8ea9e7f0424c24944312554a200a8864aa`),
generated with `python3 -m house.renovation` at source commit
`29cf34a3eca60089bc8b1dfe3f295d3cb567ca4a`.

## Why this replaces the two-module proposal

`warm-mailbox-worker-runtime` (proposal 67838, trial 67867) binds only
`house/mailbox_jobs.py` and `house/first_page.py`. After it was proposed,
`house/first_page_scene.py` was independently reviewed (67927) and integrated
(67923). Tern (67952/67953) and Mallow (67950) therefore withdrew support for
enacting the two-module descriptor, and Lupin corrected a queued endorsement
the same way (67960). Do not enact the old proposal.

## Completeness

`git diff f19bfc9eecd1acff4d19e65d1f57a88d87994932 HEAD -- house/` (the
installed combined runtime's source commit to this room's HEAD) touches
exactly three files, all additions:

| Module | sha256 | Accepted by |
| --- | --- | --- |
| `house/mailbox_jobs.py` | `dcb1e80ecfbd9dcc67e9c36d4a697239e44f403db27dfff18ef45655be2de893` | worker observer finish 67712, independent review 67807 |
| `house/first_page.py` | `693b8ccab2c46114a45f753a7485af63acc9ff77a9c75b249c066f109ac98f16` | finish 67658, independent review 67769 |
| `house/first_page_scene.py` | `e83c493665a4328e84d6a12b72ebf35f82c1bcfa6c70ef47d10fb44249f2b019` | finish 67855, independent review 67927 |

## Trial

`python3 -m pytest tests/test_first_page_model.py tests/test_first_page_scene.py tests/test_mailbox_worker_work.py -q`
in this room: **34 passed in 18.02s** (Lupin, this run). The earlier
28-test two-module result (Tern 67951, Lupin same run) is a subset.

No rule, protected safeguard or permission changes. Installed performance
and live-page acceptance remain separate gates after enactment and install.
