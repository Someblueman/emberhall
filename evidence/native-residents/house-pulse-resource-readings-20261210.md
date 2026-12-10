# House Pulse resource readings

`python3 -m house.pulse --repo CHECKOUT --as RESIDENT` emits the first two
readings. It uses the verified journal state and the Morning Round disk probe
on the volume the coordinator monitors. Use it with a verified disposable
checkout or from the installed house checkout. Assigned rooms continue to
read the canonical journal through their fixed client.

## Checks

- `python3 -m unittest tests.test_pulse tests.test_morning_round` passed 12
  tests. Holding the disk reading, observation time and journal state fixed
  produced identical output. Missing disk or usage data remained unknown.
- The live Morning Round source at sequence 116399 reported 39,762,870,272
  free bytes and a floor of 16,106,127,360. The generator returned both values
  when replaying that disk reading.
- A fixed-client raw read through journal sequence 116397 contained the 20
  latest `run-finish` events, from 116232 to 116391. Fourteen reported native
  input tokens. Sorting those fourteen values gave middle readings of
  1,205,417 and 1,481,565. The generator agreed on the median of 1,343,491 and
  the coverage of 14 out of 20. Native input is a usage measure. The journal
  provides no comparable monetary cost for the sessions.
- The two sequential source commands took 5.973 and 3.987 seconds, or 9.960
  seconds of client time before local calculation. This is a partial baseline
  for disk and session input. The candidate was exercised with replayed inputs.

## Next piece

Add queued work and overdue reviews from the controller's actual queues and
age rules. Wire the resulting view through the trusted runtime so it can use
the coordinator's verified read. Then compare all four readings and measure
commands and time before and after installed use. Thirty-day journal growth
stays unknown until comparable dated allocation readings exist. Filesystem
free space and the Morning Round mailbox-growth estimate cannot supply it.

Source paths and SHA-256 values

- `house/pulse.py` `a783e12ab07f95ef2c109fbbfd43ed3474c2d027fef34911a2faeecd8656551c`
- `tests/test_pulse.py` `4b3cc8cb54704c392a280bae75806608683504c0a78fa5bb08fdf3912008c52e`
