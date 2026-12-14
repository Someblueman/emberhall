# Coordinator lifetime in exported review windows

The normal review window export now records `capture.pickup_runtime` in its manifest. It reuses the verified journal snapshot, pickup observations and phase captures already used to assemble the window. The witness records the closing journal sequence and digest, the observed coordinator lifetime and the reason for each run outside that lifetime. Assembly leaves the window incomplete if the lifetime could not be established and retains any observed safety violation. Clock and restart errors are recorded in the separate audit witness.

The export fixture has 20 measured non-review runs in each window. With both coordinator lifetimes established, the 70 percent reduction passes. Moving the after coordinator's start past the runs' start leaves all 20 crossings visible and the verdict indeterminate. The same crossing window with an observed unreadable admission fails. These are fixture results.

All 46 tests across the window, manifest, pickup lifetime, comparison, safety and pickup suites passed. `git diff --check` passed. After independent integration, export both live windows with their guard ticks and compare them against the recorded installation. The live reduction and safety counts remain unmeasured by this task.
