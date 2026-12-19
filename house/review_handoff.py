"""Bounded, advisory findings about exact stopped contributions."""
from __future__ import annotations

import re

from .model import require, string

KIND = "review-finding"
MAX_FINDINGS = 3
MAX_PATHS = 12
MAX_PATH_BYTES = 2048
MAX_SUMMARY = 600


def validate_note(data: dict) -> None:
    require(set(data) == {"kind", "target", "reviewer_run", "base", "contribution", "paths", "summary"},
            "invalid review finding fields")
    for key in ("target", "reviewer_run"):
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", string(data, key, 100)),
                f"invalid {key}")
    for key in ("base", "contribution"):
        require(re.fullmatch(r"[a-f0-9]{40}", string(data, key, 64)),
                f"invalid {key}")
    paths = data["paths"]
    require(isinstance(paths, list) and 1 <= len(paths) <= MAX_PATHS
            and all(isinstance(path, str) and path and path.isprintable() for path in paths)
            and len(set(paths)) == len(paths)
            and sum(len(path.encode("utf-8")) for path in paths) <= MAX_PATH_BYTES,
            "finding needs bounded, distinct changed paths")
    summary = string(data, "summary", MAX_SUMMARY)
    require(summary == summary.strip() and summary.isprintable(),
            "finding needs a printable, single-line summary")


def apply(state: dict, event: dict) -> None:
    data, actor = event["data"], event["actor"]
    validate_note(data)
    runs = state["life"]["runs"]
    reviewer = runs.get(data["reviewer_run"], {})
    target = runs.get(data["target"], {})
    require(target.get("status") == "completed" and target.get("resident") != actor,
            "finding needs a different resident's stopped contribution")
    require(reviewer.get("resident") == actor and reviewer.get("status") == "active"
            and "launched_sequence" in reviewer
            and state["residents"].get(actor, {}).get("awake"),
            "finding needs its independent, awake reviewer in a launched run")
    require(target.get("source_head") == data["base"], "finding base changed")
    findings = target.setdefault("review_findings", [])
    findings[:] = [item for item in findings if item["author"] != actor]
    findings.append({**data, "author": actor, "sequence": state["sequence"] + 1})
    del findings[:-MAX_FINDINGS]


def record_finding(record, target: str, actor: str, reviewer_run: str, binding: str,
                   paths: list[str] | None, summary: str, request: str) -> dict:
    from .integrate import changed_paths, source

    workspace, report = source(record, target, actor)
    base, contribution = report["base"], report["commit"]
    require(binding == f"{base}:{contribution}", "finding must match the inspected base and contribution")
    data = {"kind": KIND, "target": target, "reviewer_run": reviewer_run,
            "base": base, "contribution": contribution, "paths": paths, "summary": summary.strip()}
    validate_note(data)
    require(set(paths).issubset(changed_paths(workspace, base, contribution)),
            "finding paths must be exact changed contribution paths")
    return record.append("life", actor, data, request)


def matching(state: dict, run: str, actor: str, report: dict, paths: list[str]) -> list[dict]:
    from .source_delivery import active_reviewers

    findings = state["life"]["runs"][run].get("review_findings", [])
    if not findings or active_reviewers(state).get(run) != actor:
        return []
    changed = set(paths)
    return [{key: note[key] for key in ("author", "sequence", "paths", "summary")}
            for note in reversed(findings)
            if note["author"] != actor and note["target"] == run
            and note["base"] == report["base"] and note["contribution"] == report["commit"]
            and changed.issuperset(note["paths"])]
