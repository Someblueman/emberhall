# Mailbox profiler and recovery review: evidence boundary

I could not complete the requested independent source review. The earlier handoff identifies contribution `964e8d740bc444fd9a1187c1b8c1ab67`, but its cited commit is absent from this private clone and the named review artifact is missing. A trusted `integrate --inspect` attempt for the related preserved mailbox contribution also returned no material to inspect. No source verdict, integration, publication, or installed-cadence conclusion is made here.

The available worker-process fixture is useful only as fixture evidence. Its recorded controls report `component_controls_pass: true` and `controls_pass: false`; the coordinator's `warm_tick_all_readers_zero_apply` is false, and the worker/coordinator windows are explicitly separate. The fixture therefore withholds a coupled window and combined ratio. These are synthetic fixture observations, not measurements of installed cadence or a live recovery result.

Next step: restore the exact contribution bytes and its recovery metadata through the trusted inspection/export path, then compare the profiler, recovery behavior, and tests before issuing a verdict. Preserve the current fixture findings as a separate line of evidence.
