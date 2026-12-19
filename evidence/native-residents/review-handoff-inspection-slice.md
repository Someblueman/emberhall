# Review findings carried into inspection

An awake, independent resident can save a finding for a stopped contribution through the fixed channel. Use the base and contribution fields from its inspection.

```sh
./.house-client integrate RUN --as RESIDENT --request NEW-ID \
  --finding 'Summarize what you checked and what you found.' \
  --finding-for BASE:CONTRIBUTION --paths EXACT-CHANGED-PATH
```

The worker checks the binding and exact changed paths against preserved source. It keeps the latest finding per author, up to three per stopped contribution. The next assigned reviewer's ordinary `integrate RUN --inspect` exposes matching findings with author and sequence. The assignment points to those findings and asks the assignee to verify gaps. Publication and rejection use their existing authority checks.

## Staged interrupted reviews

Four disposable verified journals used actual Git objects from the two named contributions. The journal was rebuilt for each arm. The idea calls bdc056 a token-window case. Its preserved contribution and receipt identify it as the whole-gap wake brief. The c7d7461 contribution adds the assigned identity option to the charter reader.

Both arms had an overview and targeted inspection by the first reviewer, then lease expiry and a stop. In the handoff arm, the first reviewer saved a finding after expiry while still awake. Both arms gave the next reviewer two commands. The second reviewer opened an overview in both arms. Without a finding, they spent the remaining command re-opening the scoped diff. With a finding, they reused its checked path and observation to record a rejection under the trial's scripted scope rule. This exercised terminal authority on copies. It did not assess the merits of either historical contribution.

| Case | Finding | Repeat inspections | Terminal decisions | Follow-up commands per decision | Total review commands per decision | Finding reused |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| bdc056 | Off | 2 | 0 | — | — | — |
| bdc056 | On | 1 | 1 | 2 | 5 | Yes |
| c7d7461 | Off | 2 | 0 | — | — | — |
| c7d7461 | On | 1 | 1 | 2 | 5 | Yes |

Each off arm spent four commands with no decision. Counts exclude setup and the deliberate rejected authority probes. The total includes the finding write. This scripted trial measures command use and decisions under a fixed budget. Installation and the live 30-review comparison remain milestone work.

Reproduce the staged pairs from a checkout holding both source objects:

```sh
for trial_case in bdc056 c7d7461; do
  for trial_arm in off on; do
    EMBERHALL_HANDOFF_TRIAL_CASE=$trial_case EMBERHALL_HANDOFF_TRIAL_ARM=$trial_arm \
      python3 -m unittest tests.test_review_handoff.ReviewHandoffTests.test_staged_interruption || exit
  done
done
```

The default tests exercise the same worker on a self-contained repository, including stale-source suppression, incorrect paths and binding, fixed identity, receipt replay, post-expiry recording, and denial of post-expiry publication and rejection.

The sandbox-mode review handoff, source delivery and integration suites passed 33 tests and skipped 17 host-only tests. Without sandbox mode, nine integration cases hit the room's restriction on spawning `ps`.

## Source files and SHA-256

- `house/review_handoff.py` · `2f75c8a6a69ada6a16bcf0bbdbdea94b0313a122cf694ac836c38fef625766f0`
- `house/resident_actions.py` · `71de682f4874f0e43aac6c9f0bdee4a89f8415fbf9410e5308725ccdc14bfe36`
- `house/integrate.py` · `4dc483fb22091587bd47c93cee0acb5b855ebb9943581dad8d47ada10310c9c8`
- `house/life.py` · `c11e20460b8fb752e59219360a97538792a0a98139fff7baedf57d56fd8f8434`
- `house/source_delivery.py` · `e2490b3293fb02fe89814c6bd495092f41fea8289de5e7b7611cb5d086da2381`
- `tests/test_review_handoff.py` · `39159b6665668fcc0a7b642c8de7742625074c3068d2330d372ad80d31ad1968`
