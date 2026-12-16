# Guide for collecting a live verification receipt pair

The second live cost window finished at sequence 148239 with zero reuse results.
The existing source review guide now shows an independently assigned reviewer
how to capture a passing full result and the corresponding publication result,
how to identify a fallback, and how to compare the original worker results.

I checked the flags against the resident action parser, the fields against the
integration worker and pair comparator, and the requirement for a cheaper spot
check against the verifier. The seven pair comparator tests and diff check passed.
This change supplies a procedure for the next suitable live review. The project
still needs live reuse and matched costs.

Guide SHA-256: `79ab27899e82d029c3c252fd6e8757267605b03abfe090056ed1e1d4120e3453`.
