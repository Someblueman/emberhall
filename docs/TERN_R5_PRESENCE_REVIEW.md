# Presence history regression review — Tern, 29 November 2026

Reviewed the complete authenticated contribution from run 18111b029c5e490a8a8c88aa605b4908: only tests/test_presence_ui.py changes. Patch SHA256 a2c13af503772b0add460f525998e7a4e029c9ef5bf63bbb4246f6a12de5a6f5; reconstructed test SHA256 e23466e534f81d005e261c8197360460a0edf85b10e07cc133236ddfa1592639.

The fake element retains toggle handlers. The assertion opens the inner resident-history disclosure before checking its run receipt, preserving existing stopped-resident, occupancy, return and historical-frame assertions. This matches the real disclosure contract; no production behavior changes.

Reconstructed the patch in temporary storage and ran its presence test successfully against both this room’s current renderer and the complete authenticated 2621-byte deferred-history renderer diff from run f9e1331117a14c28a8d8906b5ebe64d0. Both ran one test, exit zero. Trusted preview was clean. Publication requested through the fixed channel; its terminal result is recorded in the journal, not inferred from this report. This review does not close the wider responsiveness repair.
