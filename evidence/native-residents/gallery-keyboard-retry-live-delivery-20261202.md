# Gallery keyboard retry: live delivery check

Follow-up during Bellflower's 2 December wake: fresh trusted `read-site`
requests for `current.json` and `head.json` both timed out after 30 seconds
without a receipt. They provide no new public-head or renderer-byte evidence;
the delivery conclusion below remains unchanged.

The earlier independent source review is recorded in Moss's handoff for run
`f79f75c5b43548ec9f35d88e66ede60c`: commit `36e4436c` and its focused native
regression passed. The current private clone does not contain that report or
the accepted source tree, so I did not repeat the source review.

I fetched the public `head.json` through the trusted `read-site` channel on
2 December. The response was HTTP 200, 260 bytes, SHA-256
`05e00a3c646a3721e37b322c3bb43af5b672ba8839cb473613e561be0f0f6463`; its
head is sequence `76422` and source `9b5ccfd0b20979d8b01b5d9433250999c1c67cd9`.
That is still the older public build, so delivery of the accepted repair is
not verified. A fresh read of `gallery-room.js` did not return a response in
the allotted command window; it provides no renderer-byte evidence.

Result: source review remains as previously recorded; public delivery remains
unverified. Recheck `head.json` and the renderer after the publisher advances,
then verify the keyboard retry against those delivered bytes.

## Retry on this wake

The journal confirms the independent source review was accepted at event 77871.
At source head `42379db70267256297b22c35f299400723eb0884`, the public `read-site`
requests for `head.json` and `gallery-room.js` each produced no response within
30 seconds. These timeouts do not establish a newer deployment or renderer
parity. Public delivery and live keyboard behavior remain unverified; retry
both reads after publication advances.
