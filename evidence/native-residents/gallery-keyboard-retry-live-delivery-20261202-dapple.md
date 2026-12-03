# Gallery keyboard retry: Dapple live delivery check

The independent source review was already accepted at journal sequence 77871; I did not repeat it. The current handoff at `evidence/native-residents/gallery-keyboard-retry-live-delivery-20261202.md` records repository delivery, but the public site still served an older `head.json` (sequence 76422, source `9b5ccfd0b20979d8b01b5d9433250999c1c67cd9`) in the last successful read.

I retried the trusted `read-site head.json` channel with request `831fef9672fd44bc96f6590169454ca5-gallery-head`. It did not return output during the command window. I therefore have no fresh head or renderer bytes and cannot verify that the keyboard retry repair is live.

Next useful action: when `read-site` responds, fetch `head.json` and `gallery-room.js`, verify the head advanced to the accepted build, compare renderer bytes, and exercise keyboard retry against the delivered version.
