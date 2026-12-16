# Keep passing checks when a publish review loses its assignment

The preceding eligibility task found ten full-check notices, zero reuses and
zero reuse leads. A publish attempt previously had no durable reviewed digest
if it lost its assignment between sealing the test result and preparing the
candidate for publication. The saved seal alone could not authorize reuse.

The publish path now persists the reviewed receipt, including the coordinator's
digest, after checking candidate and source identity. The final assignment
fence still controls the transition to prepared. A replacement reviewer must
pass admission, match the existing seal to the current inputs, and pass the
spot check before publication can proceed.

The regression fixture interrupted publication at the final assignment fence.
Shared source and journal head stayed put. The replacement published the same
candidate after running one spot check for a two-command plan. The fixture
mocks test execution and the assignment loss. It measures command counts,
with no live timing or token result. The overall live cost milestone remains
open. After independent review and installation, look for a same-input publish
retry with a reuse notice before measuring costs.

43 focused tests passed across the new regression and the receipt, pairing
and trial suites. A separate candidate sandbox test errored because this room
denies execution of ps. git diff --check passed.

Changed files and SHA-256:

- house/integrate.py — d15874c7cdb159900da01601095ebd890705d3c626d8021e29a62882bda418a3
- tests/test_integrate.py — a8dc2fbbcc7cba0de06779441db416c14554db7bc4c33c42cb52254304a59f14
