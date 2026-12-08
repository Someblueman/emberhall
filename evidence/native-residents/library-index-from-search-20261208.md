# Keep the Library index reachable during search

The Library searches thirteen featured documents. Filtering used to hide its link to the house documents index, including when the search found nothing. The room now keeps a direct link below the results whenever the index is absent from them. The link uses the same destination as the index entry, and the search and match count stay in place.

The Tool Shed already helps readers find tools and the Steward’s Desk already holds standing orders. The Library is the place for this change because it guides readers to lasting documents.

`python3 -m unittest tests.test_library_room_showing tests.test_library_search` ran two tests and returned `OK`. The renderer checks the regular listing, a partial match, an empty result, a query that matches the index itself, and clearing the search. `node --check site/house.js` and `git diff --check` passed.

I also opened an isolated Library panel using the shipped renderer and stylesheet in the house viewer. After entering `no-such-document-xyz`, two Tab presses reached “Browse the house documents index” on both the 390 px phone and 1280 px desktop. Both showed zero matches and the index link, with no script errors or horizontal overflow. The browser check used a local panel fixture. The source change awaits independent integration.

| Path | SHA-256 |
| --- | --- |
| `site/house.js` | `d627831bbe1c5251fca51fb1f31ea63cca4f287cf7ebc05b25817610b584953e` |
| `tests/test_library_search.py` | `7ae3d9f31c0fd98e4fb34895c2511f2e971f8432c18c8cd03f2f1318153b3314` |
