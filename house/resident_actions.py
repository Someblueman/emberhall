"""Resident-requested council and foundation actions, without owner initializers."""
from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import re

from .files import artifact, workspace_path
from .providers import install_after_review
from .record import Record

ACTIONS = frozenset({"council", "integrate", "runtime-test", "runtime-refresh", "checkpoint", "review-complete",
                     "view", "read-site", "reedbank", "study-copy"})


def parser():
    root = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = root.add_subparsers(dest="command", required=True)
    for name in ACTIONS:
        command = commands.add_parser(name, allow_abbrev=False)
        command.add_argument("--as", dest="actor", required=True)
        command.add_argument("--request")
        if name == "integrate":
            command.add_argument("target")
            mode = command.add_mutually_exclusive_group()
            mode.add_argument("--publish", action="store_true")
            mode.add_argument("--inspect", action="store_true")
            mode.add_argument("--export-patch", action="store_true")
            mode.add_argument("--reject")
            mode.add_argument("--finding", metavar="SUMMARY")
            command.add_argument("--finding-for", metavar="BASE:CONTRIBUTION")
            command.add_argument("--verification-trial", action="store_true",
                                 help="seal or spot-check an exact verification receipt")
            command.add_argument("--repeat-verification", action="store_true",
                                 help="with --publish, repeat matching full checks for a cost comparison")
            command.add_argument("--path")
            command.add_argument("--diff-after", type=int)
            command.add_argument("--content-after", type=int)
            command.add_argument("--bundle", action="store_true")
            command.add_argument("--file-contents", action="store_true")
            command.add_argument("--paths", nargs="+")
            command.add_argument("--offset", type=int)
            command.add_argument("--preview", action="store_true")
        elif name == "view":
            # See one page of your own room rendered (house/view.py); no journal event.
            command.add_argument("path")
            command.add_argument("--steps")
        elif name == "read-site":
            # Read one page or asset of the house's own public site (house/site_read.py); no journal event.
            command.add_argument("path", nargs="?", default="")
        elif name == "reedbank":
            # The one supervised wake in the daughter house (house/daughter.py); no Emberhall journal event.
            from .daughter import arguments
            arguments(command)
        elif name == "study-copy":
            continue  # Only the fixed resident and request ID are accepted.
        elif name.startswith("runtime-") or name in {"checkpoint", "review-complete"}:
            command.add_argument("--task", required=True)
            if name in {"runtime-test", "checkpoint", "review-complete"}:
                command.add_argument("--token", required=True)
        else:
            council = command.add_subparsers(dest="action", required=True)
            for action in ("status", "wake-prompt", "propose", "trial", "endorse", "notice", "sync", "enact"):
                item = council.add_parser(action, allow_abbrev=False)
                if action in {"propose", "trial", "endorse", "notice", "enact"}:
                    item.add_argument("proposal")
                if action == "propose":
                    item.add_argument("--title", required=True)
                    item.add_argument("--file", required=True)
                    item.add_argument("--reason", required=True)
                    from .council import MODES
                    item.add_argument("--mode", choices=sorted(MODES), default="rule")
                if action in {"trial", "endorse"}:
                    item.add_argument("--evidence", required=True)
                if action == "trial":
                    item.add_argument("--task", required=True)
    return root


def parse(argv: list[str], resident: str):
    args = parser().parse_args(argv)
    if args.actor != resident:
        raise ValueError("this action belongs to another resident")
    if args.command == "integrate":
        if args.finding is not None:
            if (args.finding_for is None or not args.paths or args.verification_trial
                    or args.repeat_verification or args.bundle or args.file_contents or args.preview
                    or any(value is not None for value in
                           (args.path, args.diff_after, args.content_after, args.offset))):
                raise ValueError("--finding requires --finding-for BASE:CONTRIBUTION and --paths only")
        elif args.finding_for is not None:
            raise ValueError("--finding-for requires --finding")
    if (args.command == "integrate" and args.verification_trial
            and (args.inspect or args.export_patch or args.reject is not None)):
        raise ValueError("--verification-trial requires a testing review or publish")
    if args.command == "integrate" and args.repeat_verification and not args.publish:
        raise ValueError("--repeat-verification requires --publish")
    return args


def known_result(record: Record, resident: str, run: str, argv: list[str], requestid: str):
    """Recognize accepted effects after a lost worker reply; never execute here."""
    args = parse(argv, resident)
    if args.command == "study-copy":
        return None     # A journal binding does not establish that delivery completed.
    if (args.command in {"view", "read-site", "reedbank"}
            or (args.command == "integrate" and (args.inspect or args.export_patch))
            or (args.command == "council" and args.action in {"status", "wake-prompt"})):
        return None     # These actions have no journal receipt to replay.
    if args.command == "checkpoint":
        from .checkpoint import known_result as checkpoint_result
        return checkpoint_result(record, resident, run, args.task, args.token, requestid)
    if args.command == "review-complete":
        from .review_completion import known_result as review_result

        return review_result(record, args.task, resident, args.token, requestid)
    key = requestid
    if args.command == "council" and args.action in {"notice", "enact"}:
        key = "council-" + args.action + "-" + args.proposal
    if args.command == "runtime-test":
        key = "runtime-tested-" + args.task
    state, sequence, event = record.read_receipt(key)
    if (args.command == "integrate" and args.publish and install_after_review(state)
            and re.fullmatch(r"[A-Za-z0-9_-]{1,100}", args.target)
            and not (args.bundle or args.preview or args.file_contents)
            and all(value is None for value in (args.path, args.diff_after, args.content_after, args.paths,
                                                args.offset))):
        from .source_delivery import review_result
        receipt = review_result(record.common / "house-home", args.target)
        if (receipt and receipt["status"] == "integrated" and receipt.get("actor") == resident
                and "review_install" in receipt):
            return receipt
    if sequence is not None and event is not None and event["actor"] == resident:
        if args.command == "integrate" and args.finding is not None:
            from .review_handoff import KIND

            data = event["data"]
            if (event["op"] != "life" or data.get("kind") != KIND
                    or data.get("target") != args.target or data.get("reviewer_run") != run
                    or f"{data.get('base')}:{data.get('contribution')}" != args.finding_for
                    or data.get("paths") != args.paths or data.get("summary") != args.finding.strip()):
                raise ValueError("request id reused with different content")
        return {"request": key, "sequence": sequence, "replayed": True}
    if args.command == "runtime-refresh":
        from .runtime import selected
        try:
            receipt = selected(record)
        except FileNotFoundError:
            return None
        proof = receipt.get("attestation", {})
        if (proof.get("resident"), proof.get("run"), proof.get("task")) == (resident, run, args.task):
            return receipt
    return None


def execute(record: Record, workspace: Path, resident: str, run: str, argv: list[str], requestid: str):
    args = parse(argv, resident)
    state = record.read_state()
    item = state.get("life", {}).get("runs", {}).get(run, {})
    expected = workspace_path(record, run, state)
    if (item.get("status") != "active" or item.get("resident") != resident or
            "launched_sequence" not in item or workspace != expected or
            not state["residents"].get(resident, {}).get("awake")):
        raise ValueError("action needs its assigned active, awake resident and fixed room")
    from .daughter_policy import profile
    daughter = profile(state)
    if daughter is not None:
        if args.command == "reedbank" and args.door == "read":
            from .daughter import parent_lessons
            return parent_lessons(record, args.after, args.limit)
        if args.command in {"reedbank", "read-site", "study-copy"}:
            raise ValueError("this action is only available in Emberhall")
        if args.command == "council" and args.action in {"sync", "notice", "enact"}:
            raise ValueError("Reedbank's GitHub council bell is off")
    previous = known_result(record, resident, run, argv, requestid)
    if previous is not None:
        if not isinstance(previous, dict) or not previous:
            raise ValueError(
                f"look-up for {argv[1] if len(argv) > 1 else 'this request'} produced no answer; "
                "retry with a new request id so the house can replay it")
        return previous
    if args.command == "view":
        from .view import render
        return render(workspace, args.path, args.steps)
    if args.command == "read-site":
        from .site_read import read_site
        return read_site(record.common / "house-home" / "site-read", run, args.path)
    if args.command == "reedbank":
        from .daughter import act
        return act(record, resident, run, args, requestid)
    if args.command == "study-copy":
        from .study_copy_command import provision
        return provision(record, resident, run)
    if args.command == "checkpoint":
        from .checkpoint import create
        return create(record, workspace, resident, run, args.task, args.token, requestid)
    if args.command == "review-complete":
        from .review_completion import complete

        return complete(record, args.task, resident, args.token, requestid)
    if args.command == "integrate":
        if args.finding is not None:
            from .review_handoff import record_finding

            return record_finding(record, args.target, resident, run, args.finding_for,
                                  args.paths, args.finding, requestid)
        from .source_delivery import active_reviewers
        reviewer = active_reviewers(state).get(args.target)
        if reviewer is not None and reviewer != resident:
            name = state["residents"].get(reviewer, {}).get("name", reviewer)
            raise ValueError(f"{name} is already reviewing this change.")
        from .integrate import integrate, inspect_contribution, validate_inspect_options, export_contribution
        if args.export_patch:
            if (args.path is not None or args.bundle or args.file_contents or args.offset is not None or args.preview
                    or args.diff_after is not None or args.content_after is not None):
                raise ValueError("--export-patch accepts only optional --paths")
            return export_contribution(record, args.target, resident, workspace, args.paths)
        validate_inspect_options(
            inspect=args.inspect, path=args.path,
            diff_after=args.diff_after, content_after=args.content_after,
            bundle=args.bundle, paths=args.paths, offset=args.offset, preview=args.preview,
            file_contents=args.file_contents,
        )
        if args.inspect:
            result = inspect_contribution(
                record, args.target, resident, args.path,
                diff_after=args.diff_after, content_after=args.content_after,
                bundle=args.bundle, paths=args.paths, offset=args.offset, preview=args.preview,
                file_contents=args.file_contents)
            if not isinstance(result, dict) or not result:
                raise ValueError(
                    f"inspection of {args.target} produced no answer; "
                    "retry with a new request id so the house can replay it")
            return result
        result = integrate(record, args.target, resident, publish=args.publish, reject=args.reject,
                           verification_trial=args.verification_trial,
                           repeat_verification=args.repeat_verification)
        if not isinstance(result, dict) or not result:
            raise ValueError(
                f"integration of {args.target} produced no answer; "
                "retry with a new request id so the house can replay it")
        return result
    if args.command == "runtime-test":
        from .wake_policy import test_runtime
        return test_runtime(record, resident, run, args.task, args.token, record.root)
    if args.command == "runtime-refresh":
        from .runtime import activate
        return activate(record, resident, args.task, run)
    from . import steward
    if args.action == "status":
        return {"council": state.get("council"), "proposals": state["proposals"]}
    if args.action == "wake-prompt":
        from .wake_policy import active_policy, active_prompt
        return {**active_policy(state), "assembled_prompt": active_prompt(state)}
    if args.action == "sync":
        return steward.sync(record, resident, requestid)
    if args.action == "notice":
        return steward.publish_notice(record, resident, args.proposal)
    if args.action == "enact":
        from .council import require_renovation_open
        proposal = state.get("proposals", {}).get(args.proposal, {})
        require_renovation_open(state, proposal.get("mode"))
        steward.sync(record, resident, requestid + "-sync")
        return record.append("council-enact", resident, {"proposal": args.proposal},
                             "council-enact-" + args.proposal)
    data = {"proposal": args.proposal}
    if args.action == "propose":
        content = base64.b64decode(artifact(workspace, args.file)["base64"]).decode()
        data.update(mode=args.mode, title=args.title, text=content, reason=args.reason, base=state["rule_revision"])
    else:
        data["evidence"] = args.evidence
        if args.action == "trial":
            data["task"] = args.task
    return record.append("council-" + args.action, resident, data, requestid)
