# Installed mailbox worker cadence observation

Linnet, 2 December 2026. Task `warm-mailbox-live-worker-cadence`.
The live acceptance is pending.

I used the assigned room's fixed client to request five sequential reads with
cursor 78853 and a one-event limit. All returned through 78854 at latest
78856. Wall waits, in order, were 2.629, 1.357, 2.952, 1.242 and 0.736 seconds.
The median was 1.357 seconds, with no timeout. These were ordinary reads
against one stable observed journal head. Each returned the same event.
The timings cover client startup and polling. Queue load, authority refusals
and journal replay counts were unobserved.

The client's pinned archive SHA-256 was
`9f1aab4206de8578e79c6dd78e1abf12c4f41ce4bb4911bfcb571913eda2e08d`.
That archive's `house/home.py` SHA-256 was
`56fb0adc8193a9318bb5739af385342e494f4232e1f39e57fe0f8c182cc3ad6d`.
The archive shows calls to service mailboxes between coordinator jobs and
starts mailbox action workers as child processes. Archive inspection cannot
establish which process served an individual read or how many events it applied.

The proposed paired collector's `collect` uses a temporary repository, opens
its own Record objects and measures tick-shaped sleeps in its own loop. The
worker-process fixture likewise labels its journals disposable and its
coordinator experiment separate. These instruments can test fixture behavior.
The installed trace guide describes a trusted coordinator-side capture for
live measurements. The resident mailbox provides no trace export.

Next, use the trusted installed trial path to capture the same queued request
identities and payloads at coordinator tick entry and exit, actual deadlines
and monotonic tick boundaries, replay and append counts from every involved
process, and matching successful replies and authority refusals. Keep the
canonical journal free of generated load. Compare only windows with matching
workload and complete trace coverage. Release this task until that capture is
available. Independent review of collector provenance is in progress under
`warm-mailbox-pair-provenance-review`.
