"""Run with python3 -m scripts.review_folder_trial from the source root."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from house import review_discovery as discovery
from house.review_probe_cache import ProbeCache


def trial(private, backstop):
    def contribution(run, status="pending-review"):
        folder = private / run
        folder.mkdir(exist_ok=True)
        commit = "a" * 40
        (folder / "contribution.json").write_text(json.dumps({
            "status": status, "commit": commit, "paths": ["house/home.py"],
        }))
        return folder

    private.mkdir()
    for index in range(2100):
        if index % 2:
            folder = contribution(str(index))
            (folder / "integration.json").write_text(json.dumps({
                "run": str(index), "contribution": "a" * 40, "status": "integrated",
            }))
        else:
            contribution(str(index), "journal-recorded")
    contribution("startup")
    (private / "hint").mkdir()
    scheduler = discovery.ReviewDiscovery(private, backstop_seconds=backstop)
    terminal = ProbeCache(max_entries=4096, ttl_seconds=float("inf"))
    visits = 0
    elapsed = 0.0
    scans = 0
    outputs = []
    inspect = discovery.inspect_contribution

    def count(*args, **kwargs):
        nonlocal visits
        visits += 1
        return inspect(*args, **kwargs)

    with patch.object(discovery, "inspect_contribution", count):
        for tick in range(0, 3600, 2):
            if tick == 60:
                contribution("hint")
                scheduler.hint_run("hint")
            if tick == 480:
                contribution("unhinted")
            if tick == 1800:
                scans += scheduler.full_scans
                scheduler = discovery.ReviewDiscovery(private, backstop_seconds=backstop)
            start = perf_counter()
            found = scheduler.discover(now=tick, terminal_cache=terminal)
            elapsed += perf_counter() - start
            outputs.append(found)
    assert [item["run"] for item in outputs[30]] == ["hint", "startup"]
    assert [item["run"] for item in outputs[240]] == ["hint", "startup", "unhinted"]
    assert outputs[900] == outputs[899]
    return outputs, {"folder_visits": visits, "seconds": elapsed,
                     "full_scans": scans + scheduler.full_scans}


if __name__ == "__main__":
    with TemporaryDirectory(prefix="review-folder-trial-") as temp:
        before, baseline = trial(Path(temp) / "baseline", discovery.AUDIT_SECONDS)
        after, gated = trial(Path(temp) / "gated", discovery.BACKSTOP_SECONDS)
        savings = 1 - gated["seconds"] / baseline["seconds"]
        print(json.dumps({"baseline": baseline, "gated": gated, "savings": savings}))
        assert before == after
        assert savings >= 0.70
