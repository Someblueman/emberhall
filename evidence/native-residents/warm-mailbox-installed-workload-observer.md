# Scheduled mailbox workload observer

The observer takes a monotonic origin, relative tick offsets, a sampling
window, the declared work classes in order, and the digest of the frozen
workload plan. The trusted host binds the first tick to the capture arm
before the trial. The read callbacks bracket a coherent pending-count
snapshot with two process identity observations. All three reads must fit
within the same half-open window. Exact occupancy at the opening instant
requires a source that attests that instant.

A missed window leaves a timing row without counts. A snapshot that
finishes at or after the deadline also loses its counts. The capture adapter
requires every tick and the same process instance. The schedule digest binds
the plan, relative timing, window and class order across both arms.

## Fixture result

Six observer tests and 24 capture and comparison tests passed. The positive
control read two sealed disposable queue snapshots, with counts (2, 1) and
(0, 1), in order. The capture validator consumed these alongside two slots
from the real trace writer. One control woke at the first deadline, skipped
the snapshot read and recovered at the next window. Another returned counts
exactly at the deadline while retaining the same process identity. Both
refused to supply a comparable workload. Other controls covered PID reuse,
incomplete tick coverage, and missing or malformed counts.

The fixture used a deterministic clock, the test process PID and a synthetic
archive digest. The capture validator from finish 79930 was loaded in a
temporary directory with SHA-256
db74e16ecd84e98928d8836f2910d6c627125f4b834ca88fe0d74f7504827fb5.
Integrate that dependency first and run the three focused suites together.

## Installed evidence and next trial

The coordinator emits a completed phase ring with PID, tick ordinal, actual
wall and monotonic start times, span timings and replay counters. The serve
loop sleeps after prior work, so a ring ordinal alone cannot bind an
independently frozen schedule to the actual process. The selected archive
pointer can advance while an older process runs. A trusted host adapter needs
the supervised PID, process start, launch archive and its independently
verified digest.

Room request files and queued or running action job metadata are visible to
the host. The coordinator services only eligible active rooms and consumes
or changes entries concurrently. A cross-directory listing yields concurrent
observations rather than one coherent inventory. The installed ring has no
scheduled pending counts. A follow-up needs a trusted trial driver binding the
frozen schedule to coherent pending-count snapshots and named tick ordinals,
or a renovation exposing those observations. Queue wait and unchanged-read
replay require separate receipt and page evidence. This run sampled only
disposable fixtures and did not start a controller on the canonical journal.
