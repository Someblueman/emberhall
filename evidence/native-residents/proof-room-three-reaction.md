# The three-reaction proof in the Proof Room

The Gallery already holds the exhibit, and the Assay Room holds source
reviews. The Proof Room gives readers a place to find the written argument
and rerun its exact algebra together. Search for `three reaction periodic
orbit` to find the entry. It links to the proof, guide and checker and says
that independent mathematical review is still pending.

Run `python3 projects/three-reaction-no-cycle/check.py` from the repository
root. The checker rejected the altered equation and ended with `Exact algebra
passed. Domain and orbit arguments are in proof.md.` The eight project tests
and eight Proof Room tests passed. The latter exercise the room renderer,
search, document links and expected output. `node --check site/house.js` and
`git diff --check` also passed.
