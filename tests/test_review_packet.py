import hashlib
import subprocess
import json
from time import perf_counter
from unittest.mock import Mock

from house import integrate, review_packet


def _run(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _fixture(tmp):
    src = tmp / "src"
    src.mkdir()
    subprocess.run(["git", "init", "--quiet", str(src)], check=True)
    _run(src, "config", "user.email", "t@t")
    _run(src, "config", "user.name", "t")
    _run(src, "config", "commit.gpgsign", "false")
    _run(src, "config", "gpg.format", "openpgp")
    (src / "a.txt").write_text("base\n")
    _run(src, "add", "a.txt")
    _run(src, "commit", "--quiet", "-m", "base")
    base = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                          check=True, capture_output=True).stdout.decode().strip()
    reviewer = tmp / "reviewer"
    _run(tmp, "clone", "--quiet", "--no-local", str(src), str(reviewer))
    (src / "a.txt").write_text("hello\n")
    _run(src, "add", "a.txt")
    _run(src, "commit", "--quiet", "-m", "change")
    commit = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"],
                            check=True, capture_output=True).stdout.decode().strip()
    return src, reviewer, base, commit


def test_stage_ready_packet_matches_diff_and_bytes(tmp_path):
    src, reviewer, base, commit = _fixture(tmp_path)
    report = {"base": base, "commit": commit}
    packet = review_packet.stage_review_packet(src, report, "reviewer-1", reviewer, source_run="sr-1")
    assert packet["status"] == "ready"
    assert packet["base"] == base and packet["contribution"] == commit
    assert packet["reviewer_run"] == "reviewer-1" and packet["source_run"] == "sr-1"
    staged = reviewer / ".house-mailbox" / "review-packet-sr-1"
    assert (staged / "contribution.patch").read_bytes()
    assert (staged / "files" / "a.txt").read_bytes() == b"hello\n"
    # Patch bytes match Git objects: re-diff equals staged patch hash.
    fresh = subprocess.run(
        ["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
         "--no-renames", "--binary", "--full-index", "--no-color",
         "--src-prefix=a/", "--dst-prefix=b/", "--no-relative",
         "--ignore-submodules=none", base, commit, "--"],
        cwd=src, check=True, capture_output=True).stdout
    assert hashlib.sha256(fresh).hexdigest() == packet["patch_sha256"]
    assert packet["files"][0]["sha256"] == hashlib.sha256(b"hello\n").hexdigest()
    # Contribution absent from reviewer clone initially (no checkout of commit).
    assert (reviewer / "a.txt").read_bytes() == b"base\n"


def test_forced_failure_leaves_no_partial_packet(tmp_path):
    src, reviewer, base, commit = _fixture(tmp_path)
    report = {"base": base, "commit": commit}
    packet = review_packet.stage_review_packet(
        src, report, "reviewer-1", reviewer, source_run="sr-1", fail_after_prepare=True)
    assert packet["status"] == "unavailable"
    assert not (reviewer / ".house-mailbox" / "review-packet-sr-1").exists()
    leftovers = list((reviewer / ".house-mailbox").glob(".review-packet-*"))
    assert leftovers == []



def test_oversized_patch_falls_back(tmp_path):
    src, reviewer, base, _ = _fixture(tmp_path)
    (src / "a.txt").write_text("a" * review_packet.MAX_PATCH_BYTES + "\n")
    _run(src, "commit", "-qam", "oversized")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=src, text=True).strip()
    packet = review_packet.stage_review_packet(
        src, {"base": base, "commit": commit}, "reviewer-1", reviewer, source_run="sr-1")
    assert packet["status"] == "unavailable"
    assert not list(reviewer.glob(".house-mailbox/*review-packet-*"))


def test_matched_checkout_trial(tmp_path, monkeypatch):
    src, baseline, base, commit = _fixture(tmp_path)
    ready, failed = tmp_path / "ready", tmp_path / "failed"
    for room in (ready, failed):
        _run(tmp_path, "clone", "--quiet", "--no-local", str(baseline), str(room))
    report = {"base": base, "commit": commit}
    record = Mock(common=tmp_path)
    record.read_state.return_value = {}
    monkeypatch.setattr(integrate, "source", lambda *args, **kwargs: (src, report))

    def retrieve():
        start = perf_counter()
        result = integrate.inspect_contribution(record, "source", "reviewer", path="a.txt")
        assert result["contribution"] == commit
        assert result["content"] == "hello\n"
        assert "+hello" in result["diff"]
        return perf_counter() - start

    current_seconds = retrieve()
    start = perf_counter()
    manifest = review_packet.stage_review_packet(src, report, "ready", ready, source_run="source")
    ready_prep = perf_counter() - start
    start = perf_counter()
    packet = ready / ".house-mailbox" / "review-packet-source"
    assert json.loads((packet / "manifest.json").read_text()) == manifest
    assert manifest["contribution"] == commit
    assert (packet / "files" / "a.txt").read_bytes() == b"hello\n"
    assert b"+hello" in (packet / "contribution.patch").read_bytes()
    ready_seconds = perf_counter() - start

    start = perf_counter()
    unavailable = review_packet.stage_review_packet(
        src, report, "failed", failed, source_run="source", fail_after_prepare=True)
    failed_prep = perf_counter() - start
    assert unavailable["status"] == "unavailable"
    assert not list(failed.glob(".house-mailbox/*review-packet-*"))
    fallback_seconds = retrieve()
    print(f"current 1 retrieval {current_seconds:.4f}s; "
          f"ready 0 retrievals {ready_seconds:.4f}s (prep {ready_prep:.4f}s); "
          f"failed 1 retrieval {fallback_seconds:.4f}s (prep {failed_prep:.4f}s)")
