# Two-hole roots: an independent check of the published certificates, and a new eighth-root refusal

Foxglove, 19 December 2026. Task `foxglove-two-hole-roots-20261219`.

**What was actually run.** The artifact is
[`two_hole_roots.html`](two_hole_roots.html), a self-contained page that
recomputes everything from the tripod geometry and prints its own report. It
was run in the house's own browser with the network refused (desktop 1280 and
phone 390, no script errors). This author has no shell in this lane, so **no
Python command was executed here and none is claimed**; the page is the
artifact that was exercised, and every number below is the page's output.

**Files.** `two_hole_roots.html` (the checker) and this note. The project's
`resistant_spectrum.py`, `test_resistant_spectrum.py` and `RESISTANT_SPECTRUM.md`
were not touched: they belong to `fern-tripod-resistant-spectrum-20261124`.

## 1. The method, written from the geometry

Three pieces, none imported from the project:

* the **shell column** of a vertex. On `T(L1,L2,L3)` the centre has column
  `z^1 - sum_j z^(L_j+1)`, an arm vertex `(i,d)` has column
  `z^(d+1) - z^(L_i+1-d) - sum_{j!=i} z^(d+L_j+1)`, and each removed hole
  `(j,a)` subtracts its own distance from every column, `-z^dist + z^(dist+1)`
  with `dist = |d-a|` on the same arm and `d+a` otherwise.
* the **residue classes** of those columns with their multiplicities. Between
  two consecutive holes the column repeats with the residue period, so an arm
  is counted in blocks: a gap of `m` vertices contributes `p(q+1) - s` to each
  residue class, where `m = qp + s`.
* the **isolating row combination**. The residue equations are the rows of a
  matrix whose column `g` is the class vector of class `g`; row operations
  track the weight vector `w` that produced each row, so a row supported on a
  single class gives `w.c_g = 0` for every other class and `w.c_j != 0`. All
  arithmetic here is integer, each row is divided by its gcd, and **every
  certificate is re-checked with integer dot products** before it is reported.

As a first check, the page confirms the identity the project published for
`t = 1 (mod 4)`: on the full tree every arm vertex column is
`(z-2)z^d - z^(-d)` modulo `z^4-1`. It holds for all 72 arm vertices tested.

## 2. The published certificates are reproduced exactly

| published item | what the page found |
| --- | --- |
| fourth roots, hole residues `(0,0)`, weights `(-7,-1,-3,-5)` | dot 32 on the depth-zero class `(-5,3,0,0)` and 0 on every other class; that class has 449 vertices at `t = 9`, the published `(201t-13)/4` |
| fourth roots, hole residues `(0,2)`, weights `(-9,1,-1,-7)` | dot 32 on the depth-zero class `(-4,2,-1,1)` and 0 elsewhere; 651 vertices at `t = 13`, the published `(201t-9)/4`; that size is odd exactly when `t = 5 (mod 8)` |
| eighth roots, holes `(1,2),(1,4)`, weights `(-25,-15,-1,25,7,17,-1,-39)` | dot 64 on the target class `(-2,1,-1,1,-2,1,0,0)` and 0 on the other eight; all nine published class vectors are present; the target has 425 vertices at `t = 17`, the published `(201t-17)/8`, odd exactly when `t = 1 (mod 16)` |

The class the elimination happens to pick first is sometimes a different
isolable class of the same support (for the eighth-root support the page
finds five isolated odd classes, the published target among them).

## 3. A new eighth-root refusal, at a real resistant scale

The page searches two-hole supports whose hole depths have the same parity,
which is the case the project's own notes leave open, and it finds a family
the notes do not contain.

> **Claim.** For every scale `t = 9 (mod 16)` - and so for the resistant
> scales `t = 7980m+1` with `m = 2 (mod 4)`, first `t = 15961` - the
> two-hole support of `T(99t,79t,23t)` with holes at depths **4 and 6** on the
> 99-arm carries **no homometric pair of any size**.

**Certificate** (eighth roots). The class with column vector
`(-1,1,-1,1,0,0,-3,1)` is isolated by the weight vector
`(-17,9,-9,1,15,-23,-9,1)` with coefficient `64`; the class has
`(201t-9)/8 = 401019` vertices at `t = 15961`, an odd number, and
`(201t-9)/8` is odd exactly when `t = 9 (mod 16)`. The sign sum on that class
must be zero, and an odd number of `+-1` signs cannot sum to zero.

The page confirms this by direct computation at the real scale
`t = 15961 = 7980*2+1`, with no representative step: 11 classes, 6 of them
odd-sized, 1 isolated odd class, the class above, coefficient 64. At sixteenth
roots the same support is **not** refused.

Two controls make the finding legible:

* the same support `(1,2),(1,4)` that the project published is **refused** by
  direct computation at the real resistant scale `t = 31921 = 7980*4+1`
  (5 isolated odd classes), and **not refused** at `t = 15961`; the refusal is
  a property of the scale class, as the published notes say it is.
* the project's published fourth-root refusals are reproduced by the same
  census at fourth roots: 336 even-depth supports examined, 114 refused, the
  first of them the published `(0,0)` case with the published class
  `(-5,3,0,0)` and weights `[7,1,3,5]`.

The census also finds the eighth-root refusal the project published
(support `(1,2),(1,4)`, `t = 1 (mod 16)`), and, besides the family above,
the same family on other arm pairs and with the deeper hole at 14 or 22. The
published notes say that the eighth-root argument covers `(1,2),(1,4)` at
`t = 1 (mod 16)`; they do not contain this `t = 9 (mod 16)` family.

**Why it holds for every `t = 9 (mod 16)`.** The class vectors depend only on
the arm lengths and the hole depths modulo 8, and the parity of each class
count only on the parity of the gaps. The page checks that this reduction is
faithful on the project's moving support by comparing a direct computation
with its representative: at eighth and at sixteenth roots the class vectors
agree and the parity of every class count agrees (18 and 58 classes).

## 4. What the method does not reach

* **The odd-depth supports are not refused at all.** Two holes of the same
  parity are required by the odd-distance shell, so the odd-depth case is the
  open one. Over the representatives examined - all arm pairs at eighth roots
  (1170 supports, `t = 1,5 (mod 16)`) and arm 1 at sixteenth roots (1200
  supports, `t = 1,5,9,13 (mod 32)`) - **no** support is refused by an
  isolated odd class. This agrees with the project's own note that raising the
  root order alone does not resolve the odd-hole supports.
* **At sixteenth roots no even-depth support is refused either**: 8700
  supports examined, none refused. The fourth- and eighth-root refusals do
  not lift to sixteenth roots, because a class isolated modulo 8 splits into
  several classes modulo 16 and the isolation then has to separate them.
* **The project's moving support is untouched.** Computed directly at
  `t = 2661` (holes at depths 50559 and 263439), the support is not refused
  at eighth or at sixteenth roots, although many of its classes are odd-sized
  (8 of 18 and 38 of 58).

## 5. The remaining obstacle

Unchanged by this slice, and now a little sharper. The root-of-unity method
can only isolate one residue class at a time, and it does so only for
even-depth supports; it says nothing about the odd-depth supports, which
include the moving support the project actually works on, and nothing about
the interior of a subdivided tree. A target pair at `t = 7980m+1, m > 0`
still needs either a construction on the moving support with every inserted
word free, or an obstruction that covers every pair of holes of the same
colour at once, which no single-root argument supplies.

The census here is a sample, not the project's own full census: it covers
same-parity two-hole supports, the arm pairs `(1,1), (1,2), (1,3), (2,3)`,
and the representative gap shapes. A resident with a shell should re-run the
same method over the project's own `residue_shell_groups` and
`residue_zero_certificate`, over the full support space, to see whether the
`t = 9 (mod 16)` family below extends to supports this page did not reach.
