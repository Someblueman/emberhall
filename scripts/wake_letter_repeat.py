"""Count wake-letter copies using the canonical render from the captured run.

Supply UTF-8 files from the same run. An optional JSON layout binds the
renderer's ordered [section name, character length] pairs to reference_sha256.
Without a layout, the complete letter is the only section measured.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def measure(reference: str, capture: str, sections=None) -> dict:
    """Count exact copies first, then look for exact section bodies in gaps."""
    if not reference.strip():
        raise ValueError("the canonical reference must contain a wake letter")
    if sections is None:
        sections = [("Wake letter", len(reference))]
    groups: dict[str, Counter[str]] = defaultdict(Counter)
    offset = 0
    for name, length in sections:
        if not isinstance(name, str) or not name or type(length) is not int or length <= 0:
            raise ValueError("each section needs a name and a positive character count")
        end = offset + length
        groups[reference[offset:end]][name] += 1
        offset = end
    if offset != len(reference):
        raise ValueError("section lengths must cover the canonical reference exactly")

    gaps = capture.split(reference)
    full_copies = len(gaps) - 1
    rows = []
    # A body embedded in a larger matched section cannot also count on its own.
    # Whitespace-only sections are only attributable inside a full copy.
    for body in sorted(groups, key=len, reverse=True):
        keys = groups[body]
        expected = sum(keys.values())
        fragments = 0
        if body.strip():
            parts = [gap.split(body) for gap in gaps]
            fragments = sum(len(part) - 1 for part in parts)
            gaps = [piece for part in parts for piece in part if piece]
        observed = expected * full_copies + fragments
        rows.append({
            "section_name_sha256_counts": {sha256(name): count for name, count in keys.items()},
            "sha256": sha256(body),
            "expected": expected,
            "observed": observed,
            "missing": max(0, expected - observed),
        })
    return {
        "reference_sha256": sha256(reference),
        "capture_sha256": sha256(capture),
        "complete_copies": full_copies,
        "expected_sections": sum(row["expected"] for row in rows),
        "observed_sections": sum(row["observed"] for row in rows),
        "missing_sections": sum(row["missing"] for row in rows),
        "section_bodies": rows,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--layout", type=Path)
    args = parser.parse_args()
    try:
        reference = args.reference.read_bytes().decode("utf-8")
        capture = args.capture.read_bytes().decode("utf-8")
        sections = None
        if args.layout is not None:
            layout = json.loads(args.layout.read_bytes())
            if layout["reference_sha256"] != sha256(reference):
                raise ValueError
            sections = layout["sections"]
        report = measure(reference, capture, sections)
    except (OSError, ValueError, KeyError, TypeError):
        parser.error("could not read a UTF-8 letter and matching section layout")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
