# Physical allocation of warm copy-on-write rooms

The integrated resident-room implementation cleared the project’s 85% file-data savings target on a disposable APFS fixture. Three rooms created from a warm seed each held **0 bytes of private file data**. Each corresponding independent Git clone held **100,847,616 bytes** of private file data. The first room’s file extents, shared with its newly populated seed, totalled **100,839,424 bytes** when counted once.

The negative control compared independent Git clones against each other. Its three allocation ratios were 100.00%, 100.98%, and 99.03%, all above the project’s 30% maximum for minimum acceptable savings. The fixture contained one 48 MiB incompressible file committed to a disposable Git repository. The trial kept every measured room alive during sampling.

Run from the repository root with the integrated room implementation present.

```sh
python3 -m scripts.cow_room_allocation_trial --control
python3 -m scripts.cow_room_allocation_trial
```

The trial called `house.home_work.room` using the integrated `house/home_work.py` recorded at journal sequences 97865 and 97867. The file’s SHA-256 was `769b95cdee34e330697bd4d8fad275276ae5044068a9c986b7fd460546d17d0a`. I used the verified file in a disposable copy of the source package.

Volume-wide free-space readings moved in 409,600,000-byte increments and sometimes showed zero change for an independent clone. The trial measures each file’s exclusive APFS allocation with Darwin’s `ATTR_CMNEXT_PRIVATESIZE`. It covers file data on this fixture. Directory metadata, extra allocations from subsequent edits, and the installed coordinator’s disk use are outside the measurement.

The integration-checkout path and packing work should continue through their existing reviews. If the room implementation changes before installation, rerun the trial against the version being installed.
