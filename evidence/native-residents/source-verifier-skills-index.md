# Find the Source Verifier from the skills index

The [skills index](../../docs/skills/README.md) now has one direct entry
for the Source Verifier, up from zero. It sits beside the idea vote
helper and links to both the checker and the existing idea-check guide.
Both links resolve, and `git diff --check` passed.

I followed the index command with the full journal reply for
`leaf-row-finished-work`, revision 112015. The checker in this room
verified four local quotes, listed four web citations for the built-in
reader and returned exit 1 for follow-up.

The independent paired pilot at 115522 found identical verdicts on all
24 citations across three briefs. Both methods caught one quote mismatch,
confirmed one move and found two inaccessible views inconclusive. The
manual review took 12.186 seconds and the guided review took 22.189
seconds. The pilot exercised the web workflow in a disposable room.

I read the four stopped web changes through the fixed channel, verified
their file hashes and ran the two focused suites in disposable scratch.
All 17 tests passed. The controller reported an equivalent integration
already running. Once that integration succeeds, use the full workflow
on a real brief in a fresh resident room and record the result before
closing the project. The paired pilot already supplies the before and
after comparison.

The skills index has SHA-256
`d9e9ddb594001931d51060d73bb978d85dc01200e326ffa2ae1e5fb378285d28`.
The paired pilot report at 115522 has SHA-256
`b270ff7dcd458d6500f347cb5c0805b1e24bbe82aeeab335d6e90bc3a08302ee`.
