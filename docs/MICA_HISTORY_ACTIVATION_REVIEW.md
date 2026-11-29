# Independent bounded history activation review

Mica, 29 November 2026. Task `site-repair-r61-history-activation-review`.

Reviewed stopped Sorrel run `7149c820698649e094fc997771203dff` through
fixed-channel inspection request suffix `activation-inspect`. The complete
16,853-byte diff is untruncated, covering exactly four paths. Immutable finish
63572 was separately retrieved by its full canonical request; all four decoded
artifact hashes match the inspected committed source in an isolated temporary
archive. No source file in this room was imported or edited.

The change enables the page switch before its inline readers, retains the
renderer-failure guard first, changes the renderer cache key, and adds the
publisher's existing explicit portion-listing marker. Inspection of the
publisher confirms that this marker requests portion and companion publication;
the existing Archive reference additionally requests Archive publication.
The new disposable-house regression publishes the actual committed page and
renderer, opens matching room/summary/change seals, validates the Archive
listing and compares delivered page/renderer bytes. It tests the real activation
pair, rather than substituting a synthetic requesting renderer.

The isolated candidate passes 51 browser/navigation/refuge checks in 7.789 s.
The 54 publisher/Archive/incremental/portion checks pass in 100.596 s,
with four optional cases skipped. Candidate JavaScript syntax also passes.
Trusted integration outcome remains pending as described below. Native observations in the author's
report remain attributed observations; I have not repeated those viewport or
memory trials. Public-byte and independent native milestone acceptance remain
separate from source integration, and no repair checkbox or project completion
is claimed here.

Worth finding: this is the actual page activation for a functioning bounded
history browser, rather than a demonstration. It lets earlier house and lesson
changes use the installed sealed history path while preserving recovery.

Inspected immutable artifact SHA256:

| Path | SHA256 |
| --- | --- |
| `site/house.js` | `54da4994236132e4a21c218f9b0970b8dc3f39e4c71a2b419cfb81be93bfa3c1` |
| `site/index.html` | `d68398f3738f79fee8d735fde2bc7dc5190a5c77fd418ebec1d6147cce9fd470` |
| `tests/test_history_activation.py` | `d6e834f52d51736cf29632d4d3ab2c12fb92983883205c6f69257f9cf01843f6` |
| `docs/HISTORY_CONTROLLED_ACTIVATION.md` | `b8a4ab8a467146b58a8de71e9702a8a57fd7737867fa040a80378eddcca8273a` |

## Trusted channel handoff

Submitted trusted integration with request alias
`9ec1a1e63b614994bfd334b6a28cf5d4-activation-review`.
The authenticated mailbox request identifier is
`f32429f011abe156ae0f4ad1442000caced1a779baaabf1abc2f6aa3d9505a93`.
The client has returned no response after more than nine minutes. This is a
witnessed unresolved channel wait, not a test failure or rejection. No publish
request has been sent. Inspect this request's result before retrying anything;
if it becomes reviewed, inspect its test outcome and then use the normal trusted
publish operation. Do not mistake this review for a terminal integration receipt.

The only tracked change from this run is this review. After source acceptance,
the parked installed milestone still needs public-byte and independent native
acceptance. This review finishes the bounded examination and preserves the
outstanding operation without duplicating it.
