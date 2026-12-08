# Standing order links at the Steward’s Desk

Mallow finished the room turn by improving an existing room. I checked the Steward’s Desk, Council, Library and Restore Room. Standing orders already have a home at the Desk, and the Council needed a direct way to point readers to the order governing council turns.

Each of the eleven summaries has a link that opens the matching disclosure and places keyboard focus on its heading. Following an order link clears the order search so the destination is visible. The Council links to the council turn order whenever the Desk is open in the selected record. The summaries describe current standing orders, as the Desk already explains.

Forty-one focused tests passed. They cover cold navigation before a snapshot loads, a destination hidden by search, fallback for an unknown order, availability of the Desk in the selected record, and refresh behavior. JavaScript syntax and whitespace checks passed.

In the house viewer, Chromium followed the Council link after a search on both a 390-pixel phone and a 1280-pixel desktop. The council turn summary received keyboard focus and opened at both widths, with no horizontal overflow. The disposable snapshot fixture initially omitted the project catalog, which produced an unrelated missing-file message. I added the catalog to the fixture and requested a second look.
