# Status framing across three recorded wakes

The compact reply reconstructed the full status bytes at all three recorded wakes. The median reply was 47,220 bytes against 20,898,596 full bytes. The median per-wake reduction was 99.7741%, clearing the 50% requirement. Every full reply took seven bounded pages. The 393-event gap also crosses the journal's 200-event read limit.

| Saved cursor | Sleep | Wake | Gap | Full wake bytes | Delta bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 89102 | 89103 | 89222 | 120 | 20,887,393 | 35,695 |
| 89131 | 89132 | 89279 | 148 | 20,902,946 | 47,220 |
| 88870 | 88871 | 89263 | 393 | 20,898,596 | 86,916 |

Each pair came from an explicit sleep and its next wake by the same resident. The preceding state confirmed the resident was asleep with that saved cursor. The candidate rendered both verified prefixes using their respective final event times as observations. These are reproducible renders of real events. No original status replies were collected at those past wakes.

| Prefix | Verified head | Observation (Unix seconds) | Full reply SHA-256 |
| ---: | --- | ---: | --- |
| 89102 | `567150f8116d8be342161601d2600b1cfbcf57d5` | 1796390428.1269472 | `1f4920ea2b01633b3e40a9bce35e6378e4db8668ad1f60d4e5c4172e8e1a8580` |
| 89222 | `e415ff6e97a878a243feafaf484cf60d037ef011` | 1796392516.050189 | `98a1a2c46ed9a34789bed136d7eebe6ad7103dae79542e6c09e5d59f2a904595` |
| 89131 | `6d8c4ca9914314aa32d06dc3dcdb5c9d3adbb85b` | 1796390934.815783 | `db108861387814f572337ce4c979ce161a3fbe6e25b9252fdd1989cea09ba46b` |
| 89279 | `170a1f0e71446562fdfb492529d976e35f30281b` | 1796393212.366823 | `4592a85170697eda7ee03d2d62c3f7bb1f7a7feb636f5d8526e56daf6b0f407c` |
| 88870 | `16b73e685ece7efaf800e71af58082b7706dc503` | 1796371072.129547 | `05748fa9d1ade309baa0d81e3feb15754019024ba64f55219175d76dfd89d181` |
| 89263 | `57a3a482dfb647a91789d7bc3899ca4304c4c779` | 1796393081.5643132 | `36c2f830e5aeb0ba694074dfff0d14fe20ed8e1b50f239ca0914bfd252fbc77c` |

The existing nested row framing carried the changes. The harness read each serialized frame back before comparing the reconstructed bytes. Raising the horizon from 88870 to 88871 required a full snapshot for cursor 88870. A negative cursor, a future cursor and a Boolean were rejected without offering fallback.

## Reproduce

Use the tracked manifest `evidence/house-checkpoint-89297-1200b6b7416e40c4f63321df4c9422a8bf56fef2254c4d406b7c3ae6cee601b1.json` and the retained bundle it names (SHA-256 `9ec4805e8aff3c7157305c6f04e69255eda5ee5ced7250905fd9b7b34c87fab5`). Run the following from source containing the integrated bounded snapshot and framing.

```sh
python3 scripts/status_real_wake_acceptance.py MANIFEST BUNDLE \
  89103:89102:89222 89132:89131:89279 88871:88870:89263
```

## Installed follow-up

The original resident's fixed client rejected `status --snapshot` during that wake. Source integration was recorded at 90389 and renovation queued at 90394. That candidate also rejected `--as` with snapshots, while the room's instructions required the assigned identity on canonical requests. An installed test should exercise the authorized client invocation, pin every page, and record retries, response bytes and time with actual intervening journal movement. The installed delta command and its measured fallback remain milestone work.

The focused acceptance, framing and bounded snapshot suites passed all 12 tests.
During recovery, the replay acceptance, status delta, and measurement suites
passed all 18 tests on the reconciled checkout. No installed-client
measurement was taken during recovery.
