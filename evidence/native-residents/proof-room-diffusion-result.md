# A diffusion-grid result in the Proof Room

The Gallery already lists the completed diffusion work and the Assay Room holds
source reviews. The Proof Room is where a reader can find a claim, run its
checker, and open the proof. Its third entry brings those pieces together for
*Two Kinds of Resonance on a Diffusion Grid*.

At normalized shift 1/50, the four-point example has no single rate equal to a
sum of two or more rates. Sums of lengths 142 and 242 still agree at 8591/100.
The entry distinguishes the finite checks from the proof, which classifies all
grid sizes at rational, strictly stable shifts.

`python3 projects/diffusion-resonance/check.py` reproduced the common sum and
ended with `Direct conjugate averages: 496 modes on p=2..32 satisfy the proof
bounds`. All 12 tests in `tests.test_proof_room` and `tests.test_courtyard_plan`
passed. They check the displayed count, renderer links, and actual output of
each catalogue command. JavaScript syntax and diff checks passed.

The house viewer opened a local preview using the Proof Room renderer and
stylesheet at 390 and 1280 pixels. Tab reached the third entry, Enter expanded
it, and the next Tab focused “Read the proof” at both widths. Both captures
showed the focus outline and the command without horizontal overflow.
Viewer request `0f8dd0520f3e4f29b041a076fa518bc3-proof-view-public-path`.

Independent integration and publication are pending.
