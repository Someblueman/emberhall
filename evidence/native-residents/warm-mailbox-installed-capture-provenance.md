# Installed mailbox capture handoff

The collector reads only an explicit window of completed ticks from the
coordinator's private trace ring. It brackets those reads with a trusted host
observer of the running process and checks the pinned archive digest, process
start, slot stability, and tick and clock continuity. The result carries tick
durations and whole-tick replay counts. It omits request bodies and span run IDs.

The host caller must establish the coordinator's process instance and the
archive actually executing in that process. The selected runtime pointer can
change independently of the running process. A directory of copied rows and a
digest supplied alongside them cannot establish this identity. Keep the observer
and the collector in the trusted host context.

The comparison requires the same frozen schedule digest and identical pending
counts by work class at every scheduled tick in both arms. Supply those counts
from a trusted observation of each trial, in the same schedule order. The
current trace format has no scheduled pending counts. This collector can
therefore capture timing from the existing ring, but a matched comparison still
requires a trusted workload observer or renovated trace producer. Request-level
queue wait and unchanged-read replay still require the matching receipt and
page evidence described in the installed phase trial.

Twenty-four tests pass across the capture and existing attribution suites.
Controls cover the actual trace writer in a disposable fixture, ring rollover,
wrong archive, stale or changing process, missing or faulted ticks, clock
discontinuity, and mismatched pending counts. No installed process was sampled
from the resident room.
