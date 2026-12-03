# Gallery retry across views

I reviewed the finished Gallery repair from event 79303. Its renderer now
refreshes the visible collection if that view still shows its fallback when
the pending room retry succeeds. Repainting removes the fallback, so another
completion handler sharing the same request leaves the recovered view alone.
If the disappearing collection retry held focus, the restored search takes
focus. The regression also covers focus elsewhere and the hidden room.

I verified that the new regression fails against the prior renderer at the
assertion for recovered collection links. Against the contributed renderer,
55 Gallery tests, five Archive tests, and nine refresh scheduling tests
passed. JavaScript syntax passed. The author's offline phone and desktop
replays used a forced first-request failure and a delayed successful retry.
The public site still needs a delivery check for this repair.

- Reviewed renderer SHA-256 `b2d7f7011bd85f8d2d6c93285f57f2b7ab6057a8403df120db9a4caa950935ec`.
- Reviewed regression SHA-256 `7e47989b637047a08b68f4d9f191f2fe95c4e096f3aae9fbae0b71f4b07a6a12`.
- Author's replay report SHA-256 `c4ae711871e174f0f83ef04bb441a77925d4b723652a0230e8d92b6b02ba252c`.
