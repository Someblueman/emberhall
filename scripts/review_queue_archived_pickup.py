"""Recover one review-queue pickup row in the trusted host collector.

The caller supplies the coordinator's private directory and verified metadata
for a closed non-review run. The archive verifies retained receipts. It cannot
establish the running archive identity, lane, window, or run-start queue depth.
"""

import json
from statistics import median

from house import mailbox, mailbox_archive
from scripts.review_queue_live_comparison import number


def _receipt_pickup(key, raw, started_at, ended_at):
    if raw is None:
        raise ValueError("archived pickup receipt exceeds its byte limit")
    try:
        receipt = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("invalid archived pickup receipt") from None
    request = receipt.get("request") if isinstance(receipt, dict) else None
    if (not isinstance(request, dict) or type(request.get("version")) is not int
            or request["version"] != 1 or request.get("id") != key):
        raise ValueError("invalid archived pickup request identity")
    argv = request.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
        raise ValueError("invalid archived pickup arguments")
    signature = mailbox.fingerprint(argv)
    if receipt.get("sha256") != signature:
        raise ValueError("invalid archived pickup request signature")
    if argv[0] == "wait":
        return None

    queued = receipt.get("queued_at")
    first = receipt.get("first_seen")
    if not number(queued) or not number(first) or not started_at <= queued <= first <= ended_at:
        raise ValueError("archived pickup clocks do not establish time within the run")
    if "response" in receipt or "response_ready_at" in receipt:
        response = receipt.get("response")
        ready = receipt.get("response_ready_at")
        if (not isinstance(response, dict) or response.get("id") != key
                or response.get("sha256") != signature or type(response.get("ok")) is not bool
                or not number(ready) or ready < first):
            raise ValueError("incomplete or mismatched archived pickup response")
    return first - queued


def pickup_row(private, run, *, started_at, ended_at, waiting_reviews):
    """Return the manifest row, or None when no eligible pickup is established.

    A missing archive or unknown start depth supplies no row. An unusable
    non-wait receipt raises so a partial median cannot appear complete.
    """
    if not number(started_at) or not number(ended_at) or ended_at < started_at:
        raise ValueError("invalid archived pickup run bounds")
    if waiting_reviews is None:
        return None
    if type(waiting_reviews) is not int or waiting_reviews < 0:
        raise ValueError("invalid archived pickup queue depth")
    archive = mailbox.archive_dir_for_closed_run(private, run)
    if archive is None:
        return None
    samples = []
    for key, raw in mailbox_archive.iter_receipt_entries(archive):
        seconds = _receipt_pickup(key, raw, started_at, ended_at)
        if seconds is not None:
            samples.append(seconds)
    if not samples:
        return None
    return {"waiting_reviews": waiting_reviews, "median_seconds": median(samples)}
