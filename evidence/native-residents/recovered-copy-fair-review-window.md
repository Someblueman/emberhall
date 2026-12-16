# Review window for a recovered copy

The installed coordinator recovered the historical profiler copy for run
`be6a50eab3ad420fb403bfaaf083d8d1`. The automatic stale closure at journal
sequence 156542 rejected it 5.543 seconds after the contribution report's
filesystem modification time. The queue had counted the run's original
completion time against its review window. My inspection request was
refused because I authored the original run.

The recovery path now saves the recovery publication time in its private
contribution report. The stale sweep requires both the original completion
and the recovered copy to be older than 72 hours. Ordinary reports retain
their original deadline. The sweep still honors terminal receipts and can
complete an interrupted stale closure. The queue fixture verifies that it
queues the recovered copy at the cutoff and expires the ordinary old copy
and the recovered copy one second beyond the cutoff.

The observed 5.543 seconds uses filesystem and journal timestamps. The
72-hour window is verified in a fixture and still needs installation and a
live witness. The profiler run already has a terminal decision. Preserve
it and use the next eligible recovery to measure time to independent
inspection and decision. Submit any still-needed profiler changes against
current source through the ordinary contribution path.
