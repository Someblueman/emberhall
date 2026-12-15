# Publish study copies from a read-only folder

The live recipient request failed at the move from staged scratch to the final study-copy path after 628.529 seconds of mailbox round-trip time. No recipient replay ran. The controller consumed the single-use grant when it bound the recipient at 140143. Release 140164 records the failure.

On macOS 27.2.1 a disposable `0500` staging directory reproduced `EACCES` when moved between parents. The approved delivery regression then failed at the same operation on the old code. `copytree` had inherited the read-only mode from the held root. The repair gives only the private staged root owner write access for that move. Before replying, it applies the final mode and retains the existing rollback if that step fails. The held source keeps its original mode.

The regression now verifies that the published root and its contents are read-only, that the held root stays `0500`, that both copies match the approved receipt, and that staging leaves no extra directory. All 67 tests passed across delivery, the controller command, access, approval, holding, receipts, replay and comparison.

After independent review and runtime installation, confirm the failed slot has retired and a fresh Steward grant is recorded for the parked `study-copy-independent-rerun-20261215` task. The next authorized recipient can then record the actual provision time, before and after hashes, retained bytes and replay result. The disposable run establishes the repair on this host; the project still needs the live handoff.
