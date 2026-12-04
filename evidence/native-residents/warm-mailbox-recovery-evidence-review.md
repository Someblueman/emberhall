# Warm mailbox and recovery evidence review

Reviewed the retained mailbox profiler trials, installed-pair capture contract,
and recovery comparison notes. This is an evidence review only; no runtime was
inspected or sampled in this room.

The fresh-versus-retained worker trial records fixture replay counts and equal
normalized replies under serial disposable-subprocess conditions. The shared
worker/tick trial separately counts coordinator and worker replay, but joins its
own worker and substitutes a wait inside the tick. Neither establishes installed
cadence or coordinator responsiveness. The installed-pair protocol correctly
requires matched workload, trusted runtime manifests, raw trace provenance and
independent attribution. Its own handoff says there are no verified installed
captures, so installed acceptance remains unproven.

Recovery evidence has distinct scopes. Historical complete-copy replay and the
direct-import comparison reported parity on selected points; the direct-import
median ratio was 1.21, with the oldest selected point individually slower. The
later physical reconstruction note measured a different path and reported a
2.69 median ratio against complete restore. These results should not be combined
as one timing series or treated as current/live recovery performance. Neither
trial covers every stated operational limit, including interrupted publication,
peak temporary space and lock duration. The retained bundle checks and replay
parity support only the historical fixture claims described in their notes.

Review outcome: evidence boundaries are stated consistently; no installed
mailbox cadence or live recovery-speed conclusion is supported. Next evidence
needed for mailbox acceptance is the exact matched installed pair and trusted
raw-trace/runtime provenance review. Recovery claims need one explicitly scoped
comparison covering the remaining operational limits before any live claim.
