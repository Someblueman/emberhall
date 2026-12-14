"""Recover one review-queue pickup row in the trusted host collector.

The caller supplies the coordinator's private directory and verified metadata
for a closed non-review run. Receipts may still be in its mailbox or in a
verified archive. They do not establish the runtime, lane, window or queue depth.
"""

from contextlib import ExitStack
import json
import os
from statistics import median

from house import mailbox, mailbox_archive
from scripts.review_queue_live_comparison import number


def _receipt_pickup(key, receipt, started_at, ended_at):
    request = receipt.get("request") if isinstance(receipt, dict) else None
    if (not isinstance(request, dict) or type(request.get("version")) is not int
            or request["version"] != 1 or request.get("id") != key):
        raise ValueError("invalid pickup request identity")
    argv = request.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
        raise ValueError("invalid pickup arguments")
    signature = mailbox.fingerprint(argv)
    if receipt.get("sha256") != signature:
        raise ValueError("invalid pickup request signature")
    if argv[0] == "wait":
        return None

    queued = receipt.get("queued_at")
    first = receipt.get("first_seen")
    if not number(queued) or not number(first) or not started_at <= queued <= first <= ended_at:
        raise ValueError("pickup clocks do not establish time within the run")
    if "response" in receipt or "response_ready_at" in receipt:
        response = receipt.get("response")
        ready = receipt.get("response_ready_at")
        if (not isinstance(response, dict) or response.get("id") != key
                or response.get("sha256") != signature or type(response.get("ok")) is not bool
                or not number(ready) or ready < first):
            raise ValueError("incomplete or mismatched pickup response")
    return first - queued


def _mailbox_samples(private, run, started_at, ended_at):
    with ExitStack() as stack:
        try:
            directory = stack.enter_context(mailbox.directory(private, run, "mailbox"))
        except FileNotFoundError:
            return None
        before = os.fstat(directory)
        samples = []
        try:
            for name in os.listdir(directory):
                key = name.removesuffix(".json")
                if key == name or not mailbox.ID.fullmatch(key):
                    continue
                receipt = mailbox.read_json(directory, name, mailbox.MAX_REQUEST + mailbox.MAX_RESPONSE)
                seconds = _receipt_pickup(key, receipt, started_at, ended_at)
                if seconds is not None:
                    samples.append(seconds)
        except (OSError, ValueError, RecursionError) as error:
            if not mailbox.mailbox_directory_is_current(private, run, directory):
                return None
            raise ValueError("unusable mailbox pickup receipt") from error
        after = os.fstat(directory)
        if not mailbox.mailbox_directory_is_current(private, run, directory):
            return None
        if (before.st_mtime_ns, before.st_ctime_ns) != (after.st_mtime_ns, after.st_ctime_ns):
            raise ValueError("mailbox pickup receipts changed during collection")
        return samples


def _archive_samples(archive, started_at, ended_at):
    samples = []
    for key, raw in mailbox_archive.iter_receipt_entries(archive):
        if raw is None:
            raise ValueError("archived pickup receipt exceeds its byte limit")
        try:
            receipt = json.loads(raw)
        except (ValueError, RecursionError):
            raise ValueError("invalid archived pickup receipt") from None
        seconds = _receipt_pickup(key, receipt, started_at, ended_at)
        if seconds is not None:
            samples.append(seconds)
    return samples


def pickup_row(private, run, *, started_at, ended_at, waiting_reviews):
    """Return the manifest row, or None when no eligible pickup is established.

    Use the finished run's retained mailbox until its archive is published.
    When housekeeping moves the mailbox, discard the scan and use the archive.
    """
    if not number(started_at) or not number(ended_at) or ended_at < started_at:
        raise ValueError("invalid pickup run bounds")
    if waiting_reviews is None:
        return None
    if type(waiting_reviews) is not int or waiting_reviews < 0:
        raise ValueError("invalid pickup queue depth")
    archive = mailbox.archive_dir_for_closed_run(private, run)
    if archive is not None:
        samples = _archive_samples(archive, started_at, ended_at)
    else:
        samples = _mailbox_samples(private, run, started_at, ended_at)
        if samples is None:
            archive = mailbox.archive_dir_for_closed_run(private, run)
            if archive is not None:
                samples = _archive_samples(archive, started_at, ended_at)
    if not samples:
        return None
    return {"waiting_reviews": waiting_reviews, "median_seconds": median(samples)}
