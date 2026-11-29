#!/usr/bin/env python3
"""Compare candidate portions with existing-part dependency loading, offline."""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path
import resource
import sys
import time
import tracemalloc

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from house.history_portions import Archive, MAX_COMPRESSED, MAX_LISTING, decoded_work, json_bytes, read_portion
from house.public_history import decode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Extracted public tree containing history.json and history/")
    parser.add_argument("--output", type=Path, help="Export every immutable portion and seek listing here")
    parser.add_argument("--trace", action="store_true", help="Trace Python allocations (slower; not browser heap)")
    parser.add_argument("--verify-all", action="store_true", help="Compare every exported frame with the full decoder (requires --output)")
    parser.add_argument("--read-portion", type=int, metavar="SEQUENCE", help="Read one moment from an exported portion tree instead of rebuilding")
    args = parser.parse_args()
    if args.read_portion is not None:
        began = time.monotonic()
        listing_path = args.archive / "history-portions.json"
        if listing_path.stat().st_size > MAX_LISTING:
            raise ValueError("Oversized seek listing")
        listing = json.loads(listing_path.read_bytes())
        transferred = listing_path.stat().st_size

        def load(path):
            nonlocal transferred
            file = args.archive / path
            if file.stat().st_size > MAX_COMPRESSED:
                raise ValueError("Oversized compressed file")
            body = file.read_bytes()
            transferred += len(body)
            return body

        projection = read_portion(listing, args.read_portion, listing["identity"], load)
        report = {"sequence": args.read_portion, "first": projection["frames"][0]["seq"],
                  "last": projection["frames"][-1]["seq"], "cold_visit_bytes": transferred,
                  "seconds": round(time.monotonic() - began, 3), "python_process_peak_rss_bytes": peak_rss()}
        print(json.dumps(report, indent=2))
        return
    if args.verify_all and not args.output:
        parser.error("--verify-all requires --output")
    if args.trace:
        tracemalloc.start()
    start = time.monotonic()
    wire_bytes = (args.archive / "history.json").read_bytes()
    wire = json.loads(wire_bytes)
    archive = Archive(wire, lambda path: (args.archive / path).read_bytes())
    joined_at = time.monotonic()
    # The old decoder is the independent equality oracle, not the portion reader.
    oracle = decode({"version": 4, "nodes": archive.nodes, "root": wire["root"], "parts": []})
    decoded_at = time.monotonic()
    metadata_entry, metadata_body = archive.metadata()
    metadata = decode(json.loads(gzip.decompress(metadata_body)))
    count = len(archive.frames)
    positions = sorted({0, count // 2, count - 1, min(255, count - 1), min(256, count - 1)})
    offsets, offset = [], 0
    for part in wire["parts"]:
        raw = (args.archive / part["path"]).read_bytes()
        offsets.append((offset, offset + part["nodes"], len(raw), len(gzip.compress(raw, mtime=0))))
        offset += part["nodes"]
    report = {"identity": archive.identity, "archive_json_bytes": len(wire_bytes) + sum(part[2] for part in offsets),
              "join_seconds": round(joined_at - start, 3), "full_decode_seconds": round(decoded_at - joined_at, 3),
              "metadata_gzip_bytes": len(metadata_body), "metadata_json_bytes": metadata_entry["decoded_bytes"],
              "samples": []}
    for position in positions:
        first = position // 256 * 256
        stop = min(first + 256, count)
        began = time.monotonic()
        entry, body = archive.portion(first, stop)
        encoded_at = time.monotonic()
        projection = decode(json.loads(gzip.decompress(body)))
        projection = {**metadata, "frames": projection["frames"]}
        read_at = time.monotonic()
        # Full field equality for every frame in each sampled portion, including
        # both sides of a boundary. Python reuses no objects between these decodes.
        if projection["frames"] != oracle["frames"][first:stop]:
            raise ValueError("Portion differs from full-decoder frames")
        if {key: value for key, value in projection.items() if key != "frames"} != {
                key: value for key, value in oracle.items() if key != "frames"}:
            raise ValueError("Portion metadata differs from full decoder")
        seen = archive.reachable(position, position + 1)
        touched = [part for part in offsets if any(part[0] <= ref < part[1] for ref in seen)]
        report["samples"].append({"sequence": position + 1, "first": first + 1, "last": stop,
                                  "portion_gzip_bytes": entry["bytes"], "portion_json_bytes": entry["decoded_bytes"],
                                  "portion_encode_seconds": round(encoded_at - began, 3),
                                  "decoded_container_slots": entry["slots"] + metadata_entry["slots"],
                                  "portion_decode_seconds": round(read_at - encoded_at, 3),
                                  "cold_gzip_bytes_without_listing": len(body) + len(metadata_body),
                                  "old_dependency_parts": len(touched),
                                  "old_dependency_json_bytes": len(wire_bytes) + sum(part[2] for part in touched),
                                  "old_dependency_gzip_estimate": len(gzip.compress(wire_bytes, mtime=0)) + sum(part[3] for part in touched),
                                  "all_fields_equal": True})
    if args.output:
        began = time.monotonic()
        total = 0
        compared = 0

        def write(path, body):
            nonlocal total, compared
            destination = args.output / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(body)
            total += len(body)
            if args.verify_all and path.endswith(".json.gz") and path != metadata_entry["path"]:
                wire = json.loads(gzip.decompress(body))
                decoded_work(wire)
                frames = decode(wire)["frames"]
                first = frames[0]["seq"] - 1
                if frames != oracle["frames"][first:first + len(frames)]:
                    raise ValueError("Exported portion differs from full-decoder frames")
                compared += len(frames)

        listing = archive.export(write)
        listing_body = json_bytes(listing)
        write("history-portions.json", listing_body)
        report["export"] = {"portions": len(listing["portions"]), "listing_bytes": len(listing_body),
                            "publication_bytes": total, "seconds": round(time.monotonic() - began, 3),
                            "largest_portion_gzip": max(item["bytes"] for item in listing["portions"]),
                            "largest_portion_json": max(item["decoded_bytes"] for item in listing["portions"])}
        report["export"]["largest_cold_visit_bytes"] = len(listing_body) + len(metadata_body) + report["export"]["largest_portion_gzip"]
        report["export"]["largest_cold_visit_slots"] = metadata_entry["slots"] + max(item["slots"] for item in listing["portions"])
        report["export"]["frames_compared_to_full_decoder"] = compared
    report["total_seconds"] = round(time.monotonic() - start, 3)
    report["python_process_peak_rss_bytes"] = peak_rss()
    if args.trace:
        report["python_peak_traced_bytes"] = tracemalloc.get_traced_memory()[1]
    print(json.dumps(report, indent=2))


def peak_rss():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak if sys.platform == "darwin" else peak * 1024


if __name__ == "__main__":
    main()
