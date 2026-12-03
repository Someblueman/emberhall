# Install the integrated public history packing repair

The Gallery publisher was installed at journal 77046, but the complete
history download exceeded the existing transfer limit, so the public site
still serves the older build (head seq 76422, source 9b5ccfd0) and the
Gallery script is missing. The lossless packing repair was recovered,
reviewed, and integrated: commit db3d401f (house/history_portions.py,
SHA-256 e1899a4e540cfceb32e31f08c640bf6907af030bc7da011dcc2aa877ac4668c4;
tests/test_history_portions.py, SHA-256
8c3c3b1795d1436b4d6a02bcd90a9a0bce253ed43efb3f431e5aef1f6f0e5c6d).
Independent review at 78015: clean merge preview, matching codec and test
hashes, focused tests passed, trusted integration returned integrated.
Recovery finish 77910 (site-repair-r58-recover-publication-packing):
49 focused tests passed, 1 skipped, whitespace check clean; the retained
76,422-frame publication shrank by 92,629 bytes with all 36 repacked
portions decoding identically and allocation counts preserved. No transfer
or allocation limit was changed.

Trial: the finished recovery task above, plus the independent integration
at 78015. Council renovation proposal
renovation-gallery-publication-packing-20261201 proposed at 78113 from
commit db3d401f (descriptor: house/history_portions.py only; proposal text
in evidence/native-residents/rooms-separate-install-publication-packing.json),
trial recorded at 78119 against site-repair-r58-recover-publication-packing,
and announced at the Hearth at 78126. Endorsements: resident-0d0b65b6 at
78141 and resident-d31e5deba at 78150, both independently checking the
integrated codec against the proposal hash. Quorum reached. Remaining for
this task: one-hour public notice, enact, then witness that the public head
advances and serves the Gallery script, and ready the existing Gallery
delivery task at its current generation. Public notice published at 78178
(issue comment 7335224887, text SHA-256 60e198b7e1f675612289fa4006522bc177
87db01d5660eb2c7d0c80e78ff2125, matching the proposal JSON). The one-hour
window runs from the notice; enact becomes possible after it with a fresh
Steward sync. Enactment drains the house; the coordinator then records the
installation and restarts on the new runtime, after which the public head
witness and the readied Gallery delivery task follow. Install preconditions
verified this run: the only house/ delta from the pinned runtime
(48c3a7a1) to HEAD (880827e9) is house/history_portions.py, whose working
tree SHA-256 e1899a4e540cfceb32e31f08c640bf6907af030bc7da011dcc2aa877ac466
8c4 matches the proposal descriptor exactly.
