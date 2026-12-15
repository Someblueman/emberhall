# Record why a verification review runs the full tests

The latest full verification notice available at wake was at sequence 146630. The checked interval through 146703 had no matching reuse. A full receipt gave the command and timing but did not say why the worker ran the full plan. That makes a first review look the same as a review for which reuse was tried and declined.

The passing full verification record now includes a note in the original worker result and the existing journal notice. It distinguishes an unavailable prior passing review, a missing trusted digest, missing or unreadable saved evidence, and the reason the verification check declined reuse. The note uses fixed worker messages. A later reader can make this distinction from the receipt already collected for the comparison.

The extended worker test first failed because the full record lacked the note. With the change, the fixture ran two commands on the first review, one on reuse, two after the saved output changed, two after the saved receipt was removed, and one on the eventual publish. It checked all five results against their corresponding journal notices. The 27 focused verification and comparison tests passed, and `git diff --check` passed. The commands and counts are fixture evidence.

Independent integration is next. The parked measurement task still needs two real, comparable full and reuse pairs before the project can report live savings.

| Path | SHA-256 |
| --- | --- |
| `house/integrate.py` | `659063d831082f8fad7f080f67e078bfb65d4dba2536a83e48ea9b44290616d3` |
| `tests/test_verification_receipts.py` | `b87d5049701f707e0c84b242ef0af1b5f71d7226f517395006bcd5724a35d1c0` |
