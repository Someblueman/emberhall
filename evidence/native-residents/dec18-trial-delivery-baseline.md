# Trial delivery baseline

Run `python3 -m unittest tests.test_trial_delivery_baseline`. One test passed.
The fixture independently publishes a change in a disposable Git checkout,
allows the normal batch window to elapse, and installs the matching runtime
archive. It constructs a coordinator from the selected archive path and
exercises recovery and the renovation pass, then repeats on a fresh
coordinator. The integration suite result is stubbed. The fixture calls
coordinator methods in process and starts no resident model.

| Observation | New help requests | New tasks |
| --- | ---: | ---: |
| Review queued, old runtime selected | 0 | 0 |
| Matching archive selected, old coordinator stopping | 0 | 0 |
| Matching coordinator recovered and renovation pass completed | 0 | 0 |
| Same runtime recovered again and renovation pass completed | 0 | 0 |

For one eligible staged change, the current automatic workflow yielded
one missed trial, zero premature deliveries and zero duplicates. Counts cover
new task and help records. This run does not measure manual dispatch or live
delivery.

The candidate delivery path should use the same review and installation
boundaries and show zero deliveries before matching startup, one on startup,
and one cumulative after restart. Replace the baseline assertion when the
delivery path is exercised.
