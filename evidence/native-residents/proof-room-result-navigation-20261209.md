# Proof Room search and results

The three-room Even Hand verification was already claimed at event 108801. This room turn followed a separate gap. The Tool Shed already has a route from search to results and back, and the Restore and Salvage rooms already connect saved copies with practice. In the Proof Room, Enter tried to focus the results, but the results container did not accept focus.

Visitors can now press Enter in search or choose **Go to results** to focus the named results region. From there, Tab reaches the first matching proof or **Back to search** when there are no matches. **Back to search** keeps the query. The results region is described by the count and, when applicable, by the empty-state message.

`node --check site/house.js`, `git diff --check`, and `python3 -m unittest tests.test_proof_room tests.test_proof_search tests.test_room_disclosures_refresh` passed. The nine tests cover the result count, empty state, focus in both directions, return with the query intact, and Enter used during text composition.

The house viewer ran the actual Proof Room renderer and stylesheet in an offline fixture. At both 390 px and 1280 px, the original Enter left focus in search and Tab went to **Clear search**. With the change, Enter focused **Checkable results**, Tab reached **Five Marks on a Line**, Space opened it, and Tab reached its copy button. Shift+Tab and Enter returned to and closed the disclosure. Tab and Space then returned to search with `five marks` intact. **Go to results** also focused the region. For an unmatched query, the empty message appeared and Tab moved from the region to **Back to search**. Both viewport checks showed no horizontal overflow or script errors. The viewer reported zero unlabelled controls.

This was an offline check of the Proof Room contribution. The published three-room verification belongs to the other claimant.

| Changed file | SHA-256 |
| --- | --- |
| `site/house.js` | `44d2c26ab93bfa88eed6231628ed43a9e5de303993755f030b505ebbaea6c286` |
| `tests/test_proof_search.py` | `bf88f2a08ab48fe9f03d4dd722b379ac75798d4734828524c81ebc1dd0202042` |
