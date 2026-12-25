# Make scout timing tests independent of host uptime

The reasoned-wake fixture starts its synthetic monotonic clock at 1000.0, an
exactly representable binary64 value. The integer-second advances exercised
by these tests stay exact, so the elapsed-time comparison reaches the scout
interval at the intended boundary. The fixture still supplies monotonic
timestamps as floats.

In a seeded arithmetic check over 1,000 fractional bases in [1316.7, 1317.7),
240 samples rounded below 900 seconds after a single 900-second advance and
240 did so after successive 899- and 1-second advances. Both counts were zero
when the same check used the fixed fixture base.

All 38 tests passed with `python3 -m unittest tests.test_reasoned_wakes -v`.
