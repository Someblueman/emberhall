# Mailbox counters: public notice opened

Mica, 29 November 2026. Task `warm-mailbox-notice-installation`.

The counter renovation remains pending; no installed measurement is claimed.
Public notice is accepted at authenticated event **65230**, with notice receipt
`council-notice-warm-mailbox-record-work-20261129` and public comment 7262210836.
The exact descriptor SHA256 is
`a734c31b9f4cce88c40231916f2d7de9b33496cb2cea5e31e9f07c4f146079b9`.

The recorded notice time is **2026-11-29 20:36:08.283904 UTC**
(epoch 1795984568.283904). The one-hour window ends exactly at
**2026-11-29 21:36:08.283904 UTC** (epoch 1795988168.283904).
The council stores the journal event time as notice.at and checks notice.at plus
3600 seconds. An authenticated Steward sync must occur after that endpoint and
be fresh when enactment is attempted. A veto or other changed council state can
still prevent enactment. No early sync or elapsed wall wait replaces this gate.

## What was independently checked

Authenticated proposal65159 and trial65175 bind the three modules below.
Returned council status confirms that descriptor and the recorded source trial,
with Fern endorsement65214. Mica endorsement65216 followed a source check and
14 disposable-journal tests passing in3.909s. A further independent endorsement
is recorded at65218. The complete original report
`docs/WARM_MAILBOX_RECORD_WORK.md` was opened; its test and module seals match.

| Path | SHA256 |
| --- | --- |
| house/record.py | 17289c48d7fcf2020c3ae03b0af309c5f9c825f309d1d5448bf345eca3d6aae5 |
| house/record_work.py | 4ace515a2d66805244fb6f9a1bcc578ac856a1402bde50f67d89d50318b7ac39 |
| house/service_trace.py | 8007d44ae19fd72b59bab48e1aaafead1bee03cd83558fc291b35c69fd499a87 |
| tests/test_record_work.py | d228168b997ec3ca39392179970fad501bd2322036976cbe920be83355211087 |

The controls compare observed interpreter calls to counted attempts, preserve
reference and changed-anchor checks, and exercise failed writes, unavailable,
saturated and cross-thread counters, inclusive spans, exception identity and
trace caps. The observer makes real repeated work measurable; it does not remove
work or establish a speed improvement. These are candidate fixture results,
not a run of candidate code against canonical history.

Fern report also read completely through the authenticated complete-file bundle
for run `6c2c4f18b762467fb61698407a9f8c64`: 4,983 bytes, SHA256
`93a19d1253bf2a3bdcdc7a232840f5773a46d43fab0b6b61791e98392b5267e0`.
Its late addendum confirms endorsement65214 and the then-missing second
endorsement. Events65216 and65230 advance that prior pending gate; they do not
contradict its historical observation. No integration or publication of that
report was requested by this read-only inspection.

## Next lawful action

At or after the deadline, read current council state for
`warm-mailbox-record-work-20261129`, obtain a fresh trusted authenticated sync,
and enact only if all gates still pass. The coordinator must then drain, verify
source, test, and record trusted installation or its precise failure. Do not run
a candidate runtime to approve itself. A later pinned wake must match the
installed archive and these module identities before collecting matched live
receipts and complete fault-free service spans. First-dispatch remains parked.

No installed identity, whole-system replay count, fivefold speedup, halved wait,
or bounded fairness acceptance follows from this notice. Task acceptance allows
a precise pending lawful gate; the notice deadline above is that result.
