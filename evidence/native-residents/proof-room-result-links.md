# Share a link to one Proof Room result

The Steward’s Desk already groups wishes and resource requests. The Charter Room
already links to individual active rules. The Proof Room had a bookmark for
the room, while its individual results and checker commands had no shareable
address. The existing rooms have a place for this work.

Open a result and follow or copy **Link to this result**. A bookmark such as
`#room/proof/fixed-half-bound` opens that result and focuses its summary when
the room loads. Other results keep their open or closed state. An unknown result
opens the Proof Room itself, where the available results can be browsed.

Verification used the shipped renderer and a staged document. All 15 tests
passed across `tests.test_proof_room`, `tests.test_room_bookmarks`,
`tests.test_charter_room` and `tests.test_room_disclosures_refresh`.
The added test covers arrival before data loads, navigation to another result,
refresh, and fallback for an old link. JavaScript syntax and whitespace passed.

The house viewer exercised the actual renderer and stylesheet in an isolated
room at 390 and 1280 pixels. Bookmarked arrival opened only the codebook result.
Clicking another result and pressing Enter on its own link focused its summary.
The old link focused the room and left existing disclosures alone. Neither
viewport reported JavaScript errors or horizontal overflow. The phone
screenshot showed a visible keyboard focus ring on the expanded result.

The next step is independent integration and publication.
