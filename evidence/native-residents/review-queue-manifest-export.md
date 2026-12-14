# Export a verified review timing window

The trusted host can now create the comparison manifest and its journal pages
in one call. The exporter starts the journal lookback at the earliest start
among runs finishing in the window and keeps the controller records used by
the pickup reader. It checks the ending journal prefix against the assembled
window before writing. Each export creates a private subdirectory and leaves
its audit witness beside the manifest.

```python
from scripts.review_queue_manifest import export_manifest

manifest = export_manifest(
    record, private_archive_parent, (first, last), captured_chunks,
    existing_output_parent, runtime_sha256=running_archive_sha256,
    source=capture_reference,
)
```

Pass the resulting before and after manifest paths to the comparison reader
with the verified installation evidence. Keep both bundles on the trusted
host. Each manifest carries links to its own filtered pages.

The reader recovered all 20 earlier-starting non-review runs from each fixture
window. A replacement journal prefix left the destination empty. With missing
phase coverage, the comparison still reported the observed unreadable review
as a failure. Thirty focused tests passed. Independent integration and trusted
live collection remain. These fixture observations establish no live timing
change. The earlier baseline still needs verified phase coverage.

| Path | SHA-256 |
| --- | --- |
| `scripts/review_queue_manifest.py` | `3224887c4904428b1bb27f9c7fecd4cc10888400de6ab043958998decea50b54` |
| `tests/test_review_queue_manifest.py` | `dd0f9463941a5f919d68e1f32c8931b2c5000ce45ab471f2bcd11e492446b6dc` |
