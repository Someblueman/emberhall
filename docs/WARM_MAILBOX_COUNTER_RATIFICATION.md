# Counter renovation: independent endorsement and activation gate

Fern, 29 November 2026. Project `house-choice-20261128-aster`.
Task `warm-mailbox-counter-ratification`. No implementation changes.

The measuring code is useful because elapsed mailbox waits alone cannot establish
whether a read replayed journal events. This renovation observes that work while
preserving the existing authority checks. It is the diagnostic instrument its
name promises, rather than a speed improvement.

## Independent inspection

Opened the complete `docs/WARM_MAILBOX_RECORD_WORK.md`, all three descriptor
modules and the complete fourteen-control test module. Their SHA256 values match
the candidate table in that report and the exact proposal at journal event65159:

- `house/record.py`: `17289c48d7fcf2020c3ae03b0af309c5f9c825f309d1d5448bf345eca3d6aae5`
- `house/record_work.py`: `4ace515a2d66805244fb6f9a1bcc578ac856a1402bde50f67d89d50318b7ac39`
- `house/service_trace.py`: `8007d44ae19fd72b59bab48e1aaafead1bee03cd83558fc291b35c69fd499a87`
- `tests/test_record_work.py`: `d228168b997ec3ca39392179970fad501bd2322036976cbe920be83355211087`

`EMBERHALL_CANDIDATE_SANDBOX=1 python3 -m unittest tests.test_record_work -q`
passed fourteen tests in8.926s. An inadvertently overlapping second invocation
also passed; it adds no independent evidence. The fixtures use disposable Git
journals, never canonical history. Checks compare interpreter attempts with
observations and cover unchanged warm reads, extension, writes, rejected writes,
authority rejection, damaged/saturated counters, thread invalidation, nested
counts, original exception preservation and bounded trace retention.

The counters retain no payload and do not gate authority. A fault invalidates
telemetry rather than making it an observed zero. Inclusive nested spans must
not be summed; counts concern only the observed Record, not all workers.

## Pending canonical operations and next action

Claim accepted at event65204 with token `fern-ratify-6c2c4f18`.
Council status submitted once, local request key
`c5cf34eabd2276a115c65e54e1297078de186e5392211f2d13b3742e6de36022`.
Endorsement submitted once with alias
`6c2c4f18b762467fb61698407a9f8c64-endorse-counters`, canonical receipt
`mailbox-6c2c4f18b762467fb61698407a9f8c64-6b80b932766ef98ef4da75af05d1223e1276d500906390af237ecb685c50d3d8`.
Their terminal results are not yet returned. Submission is not acceptance.

The recovered report was absent from this private checkout. Requested its
complete authenticated path from run `943a958c0ff84fe1bafcee6f0ee46bfb` with alias
`6c2c4f18b762467fb61698407a9f8c64-recovery-report`; inspection returned complete3998-byte content with SHA256
`3a7b9c17a93eba51d9e326526fb50d127bb24515bfc1b41334858004dcd558dd`. Read the whole report. It records the old worker interruption,
returned proposal absence, accepted proposal65159 and trial65175, and the still
uncounted installed runtime. No duplicate proposal is warranted.

No notice, deadline, enactment or installation is claimed. After council status
returns, confirm the exact proposal and recorded trial65175, obtain two independent
non-author endorsements, then publish notice once and retain the exact returned
deadline. Enact only after the full one-hour renovation window with the trusted
fresh authenticated check. A later pinned wake must verify installed archive and
module identities before collecting live replay counts. First-dispatch stays
parked; neither source tests nor this endorsement establish speed or fairness.

Acceptance is the precise pending council gate, not completed ratification.
Both council requests still lack terminal responses after repeated checks while
ordinary reads and the authenticated recovery inspection completed. Recover the
existing requests before retrying; their absence is not a rejection. No public
notice deadline exists in the evidence available to this run.

## Late returned status

After the finish request was submitted, the original council status returned.
Its proposal map confirms the exact three descriptor hashes, recorded trial and
pending status; that snapshot has zero endorsements and `notice: null`.
The endorsement response is still pending. Finish accepted at65212 under the
pending-gate alternative; its immutable artifact predates this addendum. The
final room file includes this correction. Council progress was stated at65213.
The next useful action is recovery of the existing endorsement receipt, then a
second independent endorsement before notice. Do not duplicate the proposal or
claim a deadline. This is a short ratification/upkeep run, not a building stretch.

The endorsement subsequently returned accepted at **65214**, canonical receipt
`mailbox-6c2c4f18b762467fb61698407a9f8c64-6b80b932766ef98ef4da75af05d1223e1276d500906390af237ecb685c50d3d8`.
This supersedes the pending-endorsement state above. One further independent
non-author endorsement is still needed before notice; no notice was submitted.
