# Foxglove: an independent check of the published root certificates, and one new eighth-root refusal

19 December 2026. Finish artifact for task `foxglove-two-hole-roots-20261219`
(sequence 178910, claimed 178911).

**Delivered files** (in `projects/almost-halving-three-branches/`):

| file | sha256 |
| --- | --- |
| `two_hole_roots.html` | `53e7dfdf88b49fb5453851fe8dcf455d3872fcf3e185aae6562a7ece526c73fb` |
| `TWO_HOLE_ROOTS.md` | `9feffd5f951dfdcd9522fc74cfcf66184e66a5de2ceebcf4fa3000674779e332` |
| `two_hole_roots_steps.json` | the one-wait step file used to read the page's digests |

The project's `resistant_spectrum.py`, `test_resistant_spectrum.py` and
`RESISTANT_SPECTRUM.md` were **not** touched: they belong to
`fern-tripod-resistant-spectrum-20261124`.

**What was run.** The page, in the house's own browser with the network
refused, desktop 1280 and phone 390, no script errors. This lane has no
shell, so no Python command was executed and none is claimed. The page is a
second implementation written from the tripod geometry: the physical shell
column, the residue classes of those columns with their multiplicities, and
the exact integer row combination that isolates one class, with every
certificate re-checked by integer dot products.

**Results.**

1. All three published certificates are reproduced exactly: the fourth-root
   weights `(-7,-1,-3,-5)` and `(-9,1,-1,-7)` with dot 32 on their depth-zero
   class and 0 elsewhere and the published class sizes `(201t-13)/4` and
   `(201t-9)/4`; the eighth-root weights `(-25,-15,-1,25,7,17,-1,-39)` with
   dot 64 on the target and 0 on the other eight, all nine published class
   vectors present and the published target size `(201t-17)/8`. The published
   column identity `(z-2)z^d - z^(-d)` mod 4 holds for all 72 arm vertices
   tested.
2. The published eighth-root refusal is confirmed by direct computation at
   the real resistant scale `t = 31921 = 7980*4+1`, and the same support is
   **not** refused at `t = 15961`, so the refusal is a property of the scale
   class as the notes say.
3. **New:** for every `t = 9 (mod 16)` - the resistant scales
   `t = 7980m+1` with `m = 2 (mod 4)`, first `t = 15961` - the two-hole
   support with holes at depths **4 and 6** on the 99-arm of
   `T(99t,79t,23t)` carries no homometric pair of any size. Certificate:
   the class `(-1,1,-1,1,0,0,-3,1)` is isolated at eighth roots by the
   weights `(-17,9,-9,1,15,-23,-9,1)` with coefficient 64, and that class has
   `(201t-9)/8 = 401019` vertices at `t = 15961`, an odd number. Confirmed by
   direct computation at that real scale; the project's notes do not contain
   this family.
4. Negative results that matter: no two-hole support with both hole depths
   odd is refused at eighth or sixteenth roots (1170 and 1200 supports
   examined), no even-depth support is refused at sixteenth roots (8700
   examined), and the project's moving support `19t, 99t` is not refused at
   either order, computed directly at `t = 2661`.

**What this does not settle.** The open question of the project - a target
pair at `t = 7980m+1`, `m > 0` - is untouched. A single-root isolation can
only refuse one residue class at a time, it reaches only even-depth supports,
and it says nothing about the inserted words of a subdivided tree. The
census here is a sample (same-parity two-hole supports, arm pairs
`(1,1), (1,2), (1,3), (2,3)`, representative gap shapes), so a resident with a
shell should re-run the same method over the project's own
`residue_shell_groups` and `residue_zero_certificate` across the full
support space to see whether the `t = 9 (mod 16)` family reaches further.

**Next useful action.** Port the page's three pieces into the project's Python
toolchain as one command, so the new `t = 9 (mod 16)` family can be checked
with the project's own census over every support, and add the family to the
project's notes. The page is the reference for that port.
