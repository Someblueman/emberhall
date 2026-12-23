"""A linear Git journal, isolated from the working index and source branch."""
from __future__ import annotations

import contextlib
import copy
import fcntl
import hashlib
import json
import os
import re
import stat
import subprocess
import time
import uuid
from pathlib import Path
import zipfile
import zlib

from .governance import canonical
from .model import apply_event, require
from . import lens_index, record_checkpoint, record_work

REF = "refs/heads/house-ledger"
ANCHOR = "refs/house/foundation"
ZERO = "0" * 40
VERIFY_BATCH = 512
DEFAULT_CHECKPOINT_SUBDIR = "house-home"
CHECKPOINT_SAVE_SECONDS = 300
_AUTO_CHECKPOINT = object()
_COMMIT_ENV_KEYS = ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL",
                    "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
_MAX_OBJECT_BYTES = 8_100_000
_HEX40 = re.compile(r"[0-9a-f]{40}")


def _tree_entry_oid(body: bytes, name: bytes) -> str | None:
    """Return the hex oid of one named entry in a raw tree body, if present."""
    try:
        offset = 0
        while offset < len(body):
            space = body.index(b" ", offset)
            nul = body.index(b"\0", space + 1)
            entry = body[space + 1:nul]
            digest = body[nul + 1:nul + 21]
            if len(digest) != 20:
                return None
            if entry == name:
                return digest.hex()
            offset = nul + 21
    except ValueError:
        return None
    return None


class _LazyEventPrefix:
    """On-demand verified event prefix view for rare reducers needing prior_events."""

    def __init__(self, record: Record, commits: list[str], start: int = 0, stop: int | None = None) -> None:
        self._record = record
        self._commits = commits
        self._start = start
        self._stop = len(commits) if stop is None else stop

    def __len__(self) -> int:
        return self._stop - self._start

    def __getitem__(self, item):
        indices = range(self._start, self._stop)
        if isinstance(item, slice):
            sub = indices[item]
            if sub.step == 1:
                if len(sub) == 0:
                    return _LazyEventPrefix(self._record, self._commits, self._start, self._start)
                return _LazyEventPrefix(self._record, self._commits, sub.start, sub.stop)
            return [self._record._read_verified_events_slice(self._commits, idx, idx + 1)[0] for idx in sub]
        idx = indices[item]
        return self._record._read_verified_events_slice(self._commits, idx, idx + 1)[0]

    def __iter__(self):
        for _, event in self._record._read_verified_commit_stream(self._commits, self._start, self._stop):
            yield event


class Record:
    def __init__(self, root: str | Path = ".", *,
                 checkpoint_dir: str | Path | None | object = _AUTO_CHECKPOINT,
                 journal_root: str | Path | None = None) -> None:
        """Open the source checkout and follow its selected journal cut, if any.

        The source retains its foundation and last journal head as the minimum
        prefix an attached writer must contain. An explicit writer must match
        the selection if a cut store exists.
        """
        record_work.initialize(self)
        self._chain_cache: tuple[str, str, list[str]] | None = None
        self._lesson_birth_index: tuple[int, str, dict[str, float]] | None = None
        self.root = Path(root).resolve()
        if checkpoint_dir is _AUTO_CHECKPOINT:
            self._auto_checkpoint = True
            self.checkpoint_dir: Path | None = None
        elif checkpoint_dir is None:
            self._auto_checkpoint = False
            self.checkpoint_dir = None
        else:
            self._auto_checkpoint = False
            self.checkpoint_dir = Path(checkpoint_dir).absolute()
        parsed = [line.strip() for line in self.git(
            "rev-parse", "--absolute-git-dir", "--path-format=absolute",
            "--git-common-dir", "--show-object-format").decode().splitlines()
            if line.strip()]
        require(len(parsed) == 3, "unexpected git rev-parse output")
        self.gitdir = Path(parsed[0])
        self.common = Path(parsed[1])
        require(parsed[2] == "sha1",
                "this journal version requires Git SHA-1 object format")
        self.journal_root = self.root
        self.journal_common = self.common
        cuts = self.common / "house-home" / "journal-cuts"
        try:
            mode = cuts.lstat().st_mode
        except FileNotFoundError:
            pass
        else:
            from .record_cut import SELECTION, selected_writer

            if not stat.S_ISDIR(mode) or (cuts / SELECTION).is_symlink():
                raise ValueError("journal cut store must be a real directory with an unlinked selection")
            writer = selected_writer(cuts)
            if journal_root is not None and Path(journal_root).resolve(strict=True) != writer:
                raise ValueError("explicit writer differs from the selected journal cut")
            journal_root = writer
        if journal_root is not None:
            self._attach_journal(Path(journal_root).resolve(strict=True))

    def _attach_journal(self, path: Path) -> None:
        source_anchor, source_head = self.ref(ANCHOR), self.ref(REF)
        require(bool(source_anchor and source_head), "source journal prefix is missing")
        layout = self._git_at(path, "rev-parse", "--is-bare-repository", "--show-object-format")
        common = self._git_at(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
        require(path != self.common and layout == b"true\nsha1\n"
                and common == os.fsencode(path) + b"\n",
                "attached journal must be a separate bare SHA-1 repository")
        self.journal_root = self.journal_common = path
        require(self.ref(ANCHOR) == source_anchor, "attached journal foundation differs from source")
        head = self.ref(REF)
        require(bool(head), "attached journal head is missing")
        try:
            self.journal_git("merge-base", "--is-ancestor", source_head, head)
        except ValueError as error:
            raise ValueError("attached journal does not contain the source journal prefix") from error

    def git(self, *args: str, data: bytes | None = None) -> bytes:
        return self._git_at(self.root, *args, data=data)

    def journal_git(self, *args: str, data: bytes | None = None) -> bytes:
        """Run Git against the repository holding journal refs and objects."""
        if self.journal_root == self.root:
            return self.git(*args, data=data)
        return self._git_at(self.journal_root, *args, data=data)

    def _git_at(self, path: Path, *args: str, data: bytes | None = None) -> bytes:
        env = dict(os.environ, GIT_AUTHOR_NAME="House journal", GIT_AUTHOR_EMAIL="house@local",
                   GIT_COMMITTER_NAME="House journal", GIT_COMMITTER_EMAIL="house@local")
        result = subprocess.run(["git", "-C", str(path), *args], input=data,
                                capture_output=True, env=env, check=False,
                                pass_fds=getattr(self, "_lock_fds", ()))
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace").strip() or "Git command failed")
        return result.stdout

    def _read_loose_ref(self, common: Path, name: str) -> str | None:
        """Return a regular loose ref value, or None to let Git decide.

        Packed refs, symbolic refs, reftable storage and symlinked ref files
        all return None so the caller falls back to ``git show-ref``.
        """
        path = common / name
        try:
            if path.is_symlink():
                return None
            raw = path.read_bytes()
        except OSError:
            return None
        try:
            text = raw.decode("ascii").strip()
        except (UnicodeDecodeError, ValueError):
            return None
        return text if _HEX40.fullmatch(text) else None

    def ref(self, name: str) -> str | None:
        record_work.bump(self, 1)
        journal_ref = name in (REF, ANCHOR)
        root, common = ((self.journal_root, self.journal_common) if journal_ref
                        else (self.root, self.common))
        loose = self._read_loose_ref(common, name)
        if loose is not None:
            return loose
        result = subprocess.run(["git", "-C", str(root), "show-ref", "--verify", "--hash", name],
                                capture_output=True, check=False)
        if result.returncode == 1:
            return None
        # show-ref --verify returns 128 for an absent ref in some Git versions.
        if result.returncode and not (common / name).exists():
            git = self.journal_git if journal_ref else self.git
            listed = git("for-each-ref", "--format=%(objectname)", name).decode().strip()
            return listed or None
        require(result.returncode == 0, "cannot read house ref")
        return result.stdout.decode().strip()

    @contextlib.contextmanager
    def locked(self):
        # Descriptor inheritance keeps the lock alive if the Python parent is killed
        # while Git is updating the ref. Every house writer uses this same lock.
        with (self.journal_common / "house-writer.lock").open("a+b") as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
            self._lock_fds = (lock.fileno(),)
            try:
                # These two refs are exclusively owned by this protocol. A killed
                # Git child can leave its lockfile; no live house writer can own it here.
                for ref in (REF, ANCHOR):
                    path = self.journal_common / (ref + ".lock")
                    if path.exists():
                        path.unlink()
                yield
            finally:
                self._lock_fds = ()
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)

    def _use_local_commit(self) -> bool:
        """True when a Python-written commit matches what Git would write.

        Any caller-set Git identity environment or overridden Git hook means
        the caller controls the produced bytes, so use the Git path instead.
        """
        if any(key in os.environ for key in _COMMIT_ENV_KEYS):
            return False
        if "git" in self.__dict__ or "journal_git" in self.__dict__:
            return False
        return type(self).git is Record.git and type(self).journal_git is Record.journal_git

    def _write_loose_object(self, kind: str, content: bytes) -> str:
        """Write one canonical Git object as a loose file; return its oid."""
        payload = f"{kind} {len(content)}".encode() + b"\0" + content
        oid = hashlib.sha1(payload).hexdigest()
        objdir = self.journal_common / "objects" / oid[:2]
        target = objdir / oid[2:]
        if target.exists():
            return oid
        objdir.mkdir(parents=True, exist_ok=True)
        tmp = objdir / f".tmp-{os.getpid()}-{os.urandom(8).hex()}"
        try:
            with open(tmp, "wb") as handle:
                handle.write(zlib.compress(payload))
            os.chmod(tmp, 0o444)
            os.rename(tmp, target)
        finally:
            if tmp.exists():
                tmp.unlink()
        return oid

    def _commit_local(self, event: dict, parent: str | None) -> str:
        """Write the event blob, tree and commit objects without Git."""
        raw = canonical(event)
        blob = self._write_loose_object("blob", raw)
        tree_body = b"100644 event.json\0" + bytes.fromhex(blob)
        tree = self._write_loose_object("tree", tree_body)
        stamp = int(time.time())
        ident = f"House journal <house@local> {stamp} " \
                f"{time.strftime('%z', time.localtime(stamp))}"
        lines = [f"tree {tree}"]
        if parent:
            lines.append(f"parent {parent}")
        lines.append(f"author {ident}")
        lines.append(f"committer {ident}")
        body = ("\n".join(lines) + f"\n\nhouse: {event['op']} {event['id']}\n").encode()
        return self._write_loose_object("commit", body)

    def commit(self, event: dict, parent: str | None) -> str:
        if self._use_local_commit():
            try:
                return self._commit_local(event, parent)
            except OSError:
                pass  # A failed local write retries through the Git path.
        blob = self.journal_git("hash-object", "-w", "--stdin", data=canonical(event)).decode().strip()
        tree = self.journal_git("mktree", data=f"100644 blob {blob}\tevent.json\n".encode()).decode().strip()
        args = ["commit-tree", tree]
        if parent:
            args.extend(["-p", parent])
        return self.journal_git(*args, data=f"house: {event['op']} {event['id']}\n".encode()).decode().strip()

    def _uses_legacy_read_hook(self) -> bool:
        """Preserve subclass _verified_read hooks (e.g. ReaderRecord) until wired to _verified_state."""
        return (type(self)._verified_read is not Record._verified_read
                and type(self)._verified_state is Record._verified_state)

    def read(self) -> tuple[dict, list[dict], str]:
        """Replay the verified journal; return isolated state and event copies."""
        state, events, head = self._verified_read()
        return copy.deepcopy(state), copy.deepcopy(events), head

    def _verify_for_worker(self, verify, *, extension_only: bool):
        """Run verification, with additional worker checks in ReaderRecord."""
        return verify(extension_only=extension_only)

    def read_with_replay_base(self, after: int) -> tuple[dict, list[dict], str, dict | None]:
        """Return isolated head state, events, head ID and optionally prefix state.

        The prefix and head belong to the same verified journal chain.
        """
        require(type(after) is int and after >= 0, "invalid replay base sequence")
        if after == 0:
            return (*self.read(), None)

        def verify(*, extension_only: bool):
            head, _, commits = self._load_chain()
            kept = getattr(self, "_replay", None)
            extends = kept is not None and self._extends_replay(kept, commits)
            require(not extension_only or kept is None or extends,
                    "journal no longer extends retained replay")
            if after >= len(commits):
                state, events = self._replay_from(commits, 0, None, [])
                return state, events, head, None
            state, events = self._replay_from(commits, 0, None, [], stop=after)
            if extends and len(kept["commits"]) == len(commits):
                events.extend(self._read_verified_events_slice(commits, after, len(commits)))
                return copy.deepcopy(kept["state"]), events, head, state
            base = copy.deepcopy(state)
            state, events = self._replay_from(commits, after, state, events)
            return state, events, head, base

        return self._verify_for_worker(verify, extension_only=False)

    def read_state(self) -> dict:
        """Return an isolated copy of the verified journal state."""
        if self._uses_legacy_read_hook():
            state, _, _ = self._verified_read()
        else:
            state, _, _ = self._verified_state()
        return copy.deepcopy(state)

    def read_receipt(self, request: str | None) -> tuple[dict, int | None, dict | None]:
        """Return verified state and, when present, the 1-based sequence and event for a receipt."""
        if self._uses_legacy_read_hook():
            state, events, _ = self._verified_read()
            if isinstance(request, str) and request in state["receipts"]:
                sequence = state["receipts"][request]
                return copy.deepcopy(state), sequence, copy.deepcopy(events[sequence - 1])
            return copy.deepcopy(state), None, None
        state, commits, _ = self._verified_state()
        if isinstance(request, str) and request in state["receipts"]:
            sequence = state["receipts"][request]
            cached_events = self._replay.get("events") if self._replay else None
            if cached_events is not None:
                event = cached_events[sequence - 1]
            else:
                event = self._read_verified_events_slice(commits, sequence - 1, sequence)[0]
            return copy.deepcopy(state), sequence, copy.deepcopy(event)
        return copy.deepcopy(state), None, None

    def read_lens_trace(self, *, task: str | None = None, resident: str | None = None,
                        limit: int = 40, before: int | None = None) -> dict:
        """Return a bounded verified Hearth Lens trace without full-history replay or deepcopy."""
        from heapq import nlargest
        from . import hearth_lens

        if (task is None) == (resident is None):
            raise ValueError("select exactly one task or resident")
        if not 1 <= limit <= 200 or (before is not None and before < 1):
            raise ValueError("limit must be 1..200 and before must be positive")
        if task == "" or resident == "":
            raise ValueError("selector must not be empty")
        if self._uses_legacy_read_hook():
            state, events, head = self.read()
            return hearth_lens.build_trace(state, events, head, task=task, resident=resident,
                                           limit=limit, before=before)

        state, commits, head = self._verified_state()
        anchor = commits[0]
        cached = getattr(self, "_lens_index", None)
        loaded_from_disk = 0
        if (cached is not None and cached[0] == anchor
                and cached[2] <= len(commits) and commits[cached[2] - 1] == cached[1]):
            done, index = cached[2], cached[3]
            loaded_from_disk = done
        else:
            self._lens_index = None
            folder = self._active_checkpoint_dir()
            loaded = (
                lens_index.load_index(folder, anchor, commits)
                if folder is not None
                else None
            )
            if loaded is not None:
                done, index = loaded
                loaded_from_disk = done
            else:
                done, index = 0, lens_index.empty_index()

        if done < len(commits):
            kept_events = self._replay.get("events") if self._replay else None
            if kept_events is not None and len(kept_events) == len(commits):
                lens_index.update_index(
                    index,
                    ((seq, kept_events[seq - 1]) for seq in range(done + 1, len(commits) + 1)),
                )
            else:
                lens_index.update_index(
                    index,
                    ((done + offset + 1, event)
                     for offset, (_, event) in enumerate(self._read_verified_commit_stream(commits, done))),
                )
        self._lens_index = (anchor, commits[-1], len(commits), index)
        if done < len(commits) or loaded_from_disk == 0:
            self._maybe_save_lens_index(anchor, commits, index, loaded_from_disk)

        matched = lens_index.query_index(index, task=task, resident=resident)
        eligible = [sequence for sequence in matched if before is None or sequence < before]
        page_sequences = sorted(nlargest(limit, eligible))
        page_events = self._read_verified_events_at(commits, page_sequences)
        return hearth_lens.build_trace(
            state,
            None,
            head,
            task=task,
            resident=resident,
            limit=limit,
            before=before,
            indexed={
                "verified_events": len(commits),
                "page_events": page_events,
                "page_sequences": page_sequences,
                "expiries": index["expiries"],
                "matching_total": len(matched),
                "matching_before": len(eligible),
            },
        )

    def read_event(self, sequence: int) -> dict:
        """Return an isolated, unredacted event at a 1-based verified sequence."""
        if self._uses_legacy_read_hook():
            _, events, _ = self._verified_read()
            require(type(sequence) is int and 1 <= sequence <= len(events), "invalid event sequence")
            return copy.deepcopy(events[sequence - 1])
        _, commits, _ = self._verified_state()
        require(type(sequence) is int and 1 <= sequence <= len(commits), "invalid event sequence")
        events = self._replay.get("events") if self._replay else None
        if events is not None:
            return copy.deepcopy(events[sequence - 1])
        return self._read_verified_events_slice(commits, sequence - 1, sequence)[0]

    def read_last_event(self, predicate, *, chunk: int = 256) -> dict | None:
        """Return the most recent verified event matching a predicate, without copying the journal.

        The verified chain is walked backwards in bounded chunks, so a caller that
        needs the last matching event pays for the tail of the journal rather than
        for all of it. Returns None when nothing matches.
        """
        require(callable(predicate), "invalid event predicate")
        require(type(chunk) is int and 0 < chunk <= 4096, "invalid event chunk")
        _, commits, _ = self._verified_state()
        stop = len(commits)
        while stop > 0:
            start = max(0, stop - chunk)
            for event in reversed(self._read_verified_events_slice(commits, start, stop)):
                if predicate(event):
                    return copy.deepcopy(event)
            stop = start
        return None

    def read_events_slice(self, start: int, end: int | None = None) -> tuple[dict, list[dict], str]:
        """Return isolated state, Python-style events[start:end], and their verified head.

        Slice bounds are zero-based and half-open. Only the requested events
        are returned, and the read does not create a retained full event list.
        """
        require(type(start) is int, "invalid event slice start")
        require(end is None or type(end) is int, "invalid event slice end")
        state, commits, head = self._verified_state()
        start, stop, _ = slice(start, end).indices(len(commits))
        kept = self._replay["events"]
        events = (copy.deepcopy(kept[start:stop]) if kept is not None else
                  self._read_verified_events_slice(commits, start, stop))
        return copy.deepcopy(state), events, head

    def read_lesson_births(self) -> tuple[dict, dict[str, float], str]:
        """Return isolated state, indexed lesson timestamps and their verified head.

        Scan the verified prefix once, then read only newly verified commits.
        A rewind or divergent chain invalidates the index.
        """
        state, commits, head = self._verified_state()
        done, births = self._lesson_birth_prefix(commits)
        if done == len(commits):
            return copy.deepcopy(state), births.copy(), head
        indexed = births.copy()
        kept = self._replay["events"]
        events = ((kept[index] for index in range(done, len(kept))) if kept is not None else
                  (event for _, event in self._read_verified_commit_stream(commits, done)))
        indexed.update((event["data"]["lesson"], event["at"])
                       for event in events if event["op"] == "learn")
        self._lesson_birth_index = (len(commits), commits[-1], indexed)
        return copy.deepcopy(state), indexed.copy(), head

    def _lesson_birth_prefix(self, commits: list[str]) -> tuple[int, dict[str, float]]:
        prior = self._lesson_birth_index
        if prior is not None:
            sequence, oid, indexed = prior
            # A verified first-parent commit identifies its entire prefix.
            if sequence <= len(commits) and oid == commits[sequence - 1]:
                return sequence, indexed
        return 0, {}

    def read_page(self, resident: str, *, after: int | None = None,
                  limit: int = 50, tail: bool = False) -> tuple[dict, str]:
        """Verify normally without loading all events, then return an isolated redacted page.

        Borrowed state/history remain private. In particular, an empty page
        does not copy the whole journal or state before discarding them.
        A tail starts from the same verified head used to read the page.
        Reading never advances a resident's saved cursor.
        """
        if self._uses_legacy_read_hook():
            state, events, head = self._verified_read()
            total = len(events)
        else:
            state, commits, head = self._verified_state()
            events = None
            total = len(commits)
        require(type(limit) is int and 1 <= limit <= 200,
                "read limit must be between 1 and 200")
        if tail:
            require(after is None, "--tail excludes --after")
            cursor = max(0, total - limit)
        else:
            cursor = state["residents"][resident]["cursor"] if after is None else after
        require(type(cursor) is int and 0 <= cursor <= total, "invalid read cursor")
        through = min(cursor + limit, total)
        if cursor < through:
            if events is not None:
                window = events[cursor:through]
            else:
                cached_events = self._replay.get("events") if self._replay else None
                if cached_events is not None:
                    window = cached_events[cursor:through]
                else:
                    window = self._read_verified_events_slice(commits, cursor, through)
        else:
            window = ()
        summaries = []
        for sequence, event in enumerate(window, cursor + 1):
            data = dict(event["data"])
            if "artifacts" in data:
                data["artifacts"] = {name: {"sha256": item["sha256"]}
                                     for name, item in data["artifacts"].items()}
            summaries.append({**event, "data": data, "sequence": sequence})
        page = {"through": through, "latest": total, "has_more": through < total,
                "events": summaries}
        return copy.deepcopy(page), head

    def _read_loose_object(self, oid: str) -> tuple[bytes, bytes] | None:
        """Return one verified loose object as (kind, content), or None.

        Any missing, truncated, oversized or hash-mismatched loose file
        returns None so the batch falls back to ``git cat-file``.
        """
        if not _HEX40.fullmatch(oid):
            return None
        try:
            raw = (self.journal_common / "objects" / oid[:2] / oid[2:]).read_bytes()
        except OSError:
            return None
        try:
            unpack = zlib.decompressobj()
            data = unpack.decompress(raw, _MAX_OBJECT_BYTES + 1)
            if not unpack.eof or unpack.unconsumed_tail:
                return None
        except (zlib.error, ValueError):
            return None
        header, sep, content = data.partition(b"\0")
        if not sep:
            return None
        kind, _, size = header.partition(b" ")
        try:
            if int(size) != len(content):
                return None
        except ValueError:
            return None
        if hashlib.sha1(data).hexdigest() != oid:
            return None
        return kind, content

    def _read_loose_query(self, query: str) -> tuple[bytes, bytes] | None:
        """Resolve one cat-file query from loose objects, or return None.

        Commit oids read their own loose commit. ``<oid>:event.json`` walks
        the loose commit and tree to the blob, so packed journals, other
        tree layouts and corrupt chains all fall back to Git.
        """
        commit_oid, sep, path = query.partition(":")
        if not sep:
            return self._read_loose_object(commit_oid)
        if path != "event.json":
            return None
        commit = self._read_loose_object(commit_oid)
        if commit is None or commit[0] != b"commit":
            return None
        tree_oid = None
        for line in commit[1].split(b"\n"):
            if line.startswith(b"tree "):
                tree_oid = line[5:45].decode("ascii", "replace")
                break
            if not line:
                break
        if tree_oid is None or not _HEX40.fullmatch(tree_oid):
            return None
        tree = self._read_loose_object(tree_oid)
        if tree is None or tree[0] != b"tree":
            return None
        blob_oid = _tree_entry_oid(tree[1], b"event.json")
        if blob_oid is None:
            return None
        blob = self._read_loose_object(blob_oid)
        if blob is None or blob[0] != b"blob":
            return None
        return blob

    def _read_batch_objects(self, queries: list[str]) -> list[tuple[bytes, bytes]]:
        """Return verified (kind, content) pairs for one batch of queries.

        A batch that is entirely loose reads no Git process; any packed or
        unreadable member reruns the whole batch through ``git cat-file``.
        """
        loose: list[tuple[bytes, bytes]] = []
        for query in queries:
            item = self._read_loose_query(query)
            if item is None:
                break
            loose.append(item)
        else:
            return loose
        packed = self.journal_git("cat-file", "--batch",
                                  data=("\n".join(queries) + "\n").encode())
        objects = []
        offset = 0
        for query in queries:
            end = packed.index(b"\n", offset)
            header = packed[offset:end].split()
            require(len(header) == 3, f"missing journal object: {query}")
            oid, kind, length = header
            size = int(length)
            require(size >= 0, "invalid Git object stream")
            content = packed[end + 1:end + 1 + size]
            actual = hashlib.sha1(kind + b" " + str(size).encode() + b"\0" + content).hexdigest()
            require(actual == oid.decode(), "corrupt Git object")
            if _HEX40.fullmatch(query):
                require(actual == query, "corrupt Git object")
            objects.append((kind, content))
            offset = end + size + 2
        require(offset == len(packed), "invalid Git object stream")
        return objects

    @staticmethod
    def _verify_commit_pair(parent: str | None, commit_kind: bytes, commit: bytes,
                            event_kind: bytes, raw: bytes) -> dict:
        require(commit_kind == b"commit" and event_kind == b"blob", "invalid object types")
        headers = commit.split(b"\n\n", 1)[0].splitlines()
        parents = [line[7:].decode() for line in headers if line.startswith(b"parent ")]
        require(parents == ([parent] if parent else []), "journal is not linear")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).digest()
        tree_body = b"100644 event.json\0" + blob
        tree_hash = hashlib.sha1(b"tree " + str(len(tree_body)).encode() + b"\0" + tree_body).hexdigest()
        trees = [line[5:].decode() for line in headers if line.startswith(b"tree ")]
        require(trees == [tree_hash], "unexpected journal tree")
        event = json.loads(raw)
        require(canonical(event) == raw, "noncanonical event")
        return event

    def _use_direct_git_reader(self) -> bool:
        """True when a direct persistent git cat-file reader matches journal_git."""
        if "git" in self.__dict__ or "journal_git" in self.__dict__:
            return False
        return type(self).git is Record.git and type(self).journal_git is Record.journal_git

    @contextlib.contextmanager
    def _batch_object_reader(self, *, persistent: bool = True):
        """Yield a batch object reader that reuses one persistent git cat-file process on packed repos."""
        if not persistent or not self._use_direct_git_reader():
            yield self._read_batch_objects
            return
        proc: subprocess.Popen | None = None
        # 64 queries (32 commits) <= ~3 KB < 4 KB POSIX PIPE_BUF, so writing one
        # chunk to an empty pipe before draining its responses cannot deadlock.
        chunk_queries = 64

        def read_packed(queries: list[str]) -> list[tuple[bytes, bytes]]:
            nonlocal proc
            if proc is None:
                env = dict(os.environ, GIT_AUTHOR_NAME="House journal", GIT_AUTHOR_EMAIL="house@local",
                           GIT_COMMITTER_NAME="House journal", GIT_COMMITTER_EMAIL="house@local")
                proc = subprocess.Popen(
                    ["git", "-C", str(self.journal_root), "cat-file", "--batch"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env=env, pass_fds=getattr(self, "_lock_fds", ()),
                )
            assert proc.stdin is not None and proc.stdout is not None
            objects: list[tuple[bytes, bytes]] = []
            for start in range(0, len(queries), chunk_queries):
                chunk = queries[start:start + chunk_queries]
                proc.stdin.write(("\n".join(chunk) + "\n").encode())
                proc.stdin.flush()
                for query in chunk:
                    line = proc.stdout.readline()
                    require(bool(line), f"missing journal object: {query}")
                    header = line.split()
                    require(len(header) == 3, f"missing journal object: {query}")
                    oid, kind, length = header
                    size = int(length)
                    require(size >= 0, "invalid Git object stream")
                    content = proc.stdout.read(size)
                    trailer = proc.stdout.read(1)
                    require(len(content) == size and trailer == b"\n", "invalid Git object stream")
                    actual = hashlib.sha1(kind + b" " + str(size).encode() + b"\0" + content).hexdigest()
                    require(actual == oid.decode(), "corrupt Git object")
                    if _HEX40.fullmatch(query):
                        require(actual == query, "corrupt Git object")
                    objects.append((kind, content))
            return objects

        def read_batch(queries: list[str]) -> list[tuple[bytes, bytes]]:
            if proc is None:
                loose: list[tuple[bytes, bytes]] = []
                for query in queries:
                    item = self._read_loose_query(query)
                    if item is None:
                        break
                    loose.append(item)
                else:
                    return loose
            return read_packed(queries)

        succeeded = False
        try:
            yield read_batch
            succeeded = True
        finally:
            if proc is not None:
                try:
                    if proc.stdin is not None:
                        proc.stdin.close()
                except OSError:
                    pass
                if succeeded:
                    extra = proc.stdout.read(1) if proc.stdout is not None else b""
                    err = proc.stderr.read() if proc.stderr is not None else b""
                    if proc.stdout is not None:
                        proc.stdout.close()
                    if proc.stderr is not None:
                        proc.stderr.close()
                    code = proc.wait()
                    require(code == 0, err.decode(errors="replace").strip() or "Git command failed")
                    require(extra == b"", "invalid Git object stream")
                else:
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                    for stream in (proc.stdout, proc.stderr):
                        if stream is not None:
                            try:
                                stream.close()
                            except OSError:
                                pass
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()

    @staticmethod
    def _update_prefix_digest(hasher, oid: str, commit: bytes, raw: bytes) -> None:
        hasher.update(f"{oid}\0{len(commit)}:{len(raw)}\0".encode("ascii"))
        hasher.update(commit)
        hasher.update(raw)

    def _prefix_stream_digest(self, commits: list[str]) -> str:
        """Compute the exact SHA-256 digest of every verified commit and event.json blob in commits."""
        hasher = hashlib.sha256()
        with self._batch_object_reader(persistent=len(commits) > VERIFY_BATCH) as read_batch:
            for batch_start in range(0, len(commits), VERIFY_BATCH):
                batch = commits[batch_start:min(batch_start + VERIFY_BATCH, len(commits))]
                queries = [value for oid in batch for value in (oid, f"{oid}:event.json")]
                objects = read_batch(queries)
                for index, oid in enumerate(batch):
                    commit_kind, commit = objects[2 * index]
                    event_kind, raw = objects[2 * index + 1]
                    require(commit_kind == b"commit" and event_kind == b"blob", "invalid object types")
                    self._update_prefix_digest(hasher, oid, commit, raw)
        return hasher.hexdigest()

    def _read_verified_commit_stream(self, commits: list[str], start: int, stop: int | None = None):
        """Yield verified (oid, event) pairs for commits[start:stop] in bounded Git batches."""
        end_index = len(commits) if stop is None else stop
        if start >= end_index:
            return
        parent = commits[start - 1] if start > 0 else None
        with self._batch_object_reader(persistent=(end_index - start) > VERIFY_BATCH) as read_batch:
            for batch_start in range(start, end_index, VERIFY_BATCH):
                batch = commits[batch_start:min(batch_start + VERIFY_BATCH, end_index)]
                queries = [value for oid in batch for value in (oid, f"{oid}:event.json")]
                objects = read_batch(queries)
                for index, oid in enumerate(batch):
                    commit_kind, commit = objects[2 * index]
                    event_kind, raw = objects[2 * index + 1]
                    event = self._verify_commit_pair(parent, commit_kind, commit, event_kind, raw)
                    yield oid, event
                    parent = oid

    def _read_verified_events_at(self, commits: list[str], sequences: list[int]) -> dict[int, dict]:
        """Return verified events for specific 1-based sequences without reading the whole journal."""
        if not sequences:
            return {}
        kept = self._replay.get("events") if self._replay else None
        if kept is not None and len(kept) == len(commits):
            return {seq: copy.deepcopy(kept[seq - 1]) for seq in sequences}
        result: dict[int, dict] = {}
        for batch_start in range(0, len(sequences), VERIFY_BATCH):
            batch = sequences[batch_start:batch_start + VERIFY_BATCH]
            queries = [value for seq in batch for value in (commits[seq - 1], f"{commits[seq - 1]}:event.json")]
            objects = self._read_batch_objects(queries)
            for index, seq in enumerate(batch):
                parent = commits[seq - 2] if seq > 1 else None
                commit_kind, commit = objects[2 * index]
                event_kind, raw = objects[2 * index + 1]
                result[seq] = self._verify_commit_pair(parent, commit_kind, commit, event_kind, raw)
        return result

    def _read_verified_events_slice(self, commits: list[str], start: int, stop: int) -> list[dict]:
        """Return verified events for commits[start:stop] without retaining them in Record."""
        return [event for _, event in self._read_verified_commit_stream(commits, start, stop)]

    def _load_chain(self) -> tuple[str, str, list[str]]:
        record_work.bump(self, 0)
        head = self.ref(REF)
        anchor = self.ref(ANCHOR)
        require(bool(head and anchor), "house not founded/restored; read AGENTS.md")
        cached = getattr(self, "_chain_cache", None)
        if cached is not None and cached[0] == head and cached[1] == anchor:
            return head, anchor, cached[2]
        commits = self.journal_git("rev-list", "--reverse", "--first-parent", head).decode().splitlines()
        require(bool(commits) and commits[0] == anchor, "foundation anchor mismatch")
        if cached is not None and cached[1] == anchor \
                and commits[:len(cached[2])] == cached[2]:
            commits = cached[2] + commits[len(cached[2]):]
        self._chain_cache = (head, anchor, commits)
        return head, anchor, commits

    def _active_checkpoint_dir(self) -> Path | None:
        """Return the configured checkpoint directory, or auto-discover a keyed private house-home."""
        explicit = getattr(self, "checkpoint_dir", None)
        if explicit is not None:
            return explicit
        if not getattr(self, "_auto_checkpoint", False):
            return None
        folder = self.common / DEFAULT_CHECKPOINT_SUBDIR
        try:
            info = os.lstat(folder)
        except OSError:
            return None
        if (not stat.S_ISDIR(info.st_mode)
                or stat.S_ISLNK(info.st_mode)
                or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            return None
        if record_checkpoint.read_key(folder) is None:
            return None
        return folder

    def _maybe_save_checkpoint(self, anchor: str, commits: list[str], state: dict) -> None:
        folder = self._active_checkpoint_dir()
        if folder is None or not commits:
            return
        checkpoint = folder / record_checkpoint.CHECKPOINT_NAME
        try:
            info = checkpoint.lstat()
        except OSError:
            info = None
        try:
            reducer_sha256 = None
            if info is not None and time.time() - info.st_mtime < CHECKPOINT_SAVE_SECONDS:
                header = record_checkpoint.read_checkpoint_header(checkpoint)
                if header is not None and self._checkpoint_on_chain(header, anchor, commits):
                    reducer_sha256 = record_checkpoint.reducer_source_sha256()
                    if header["reducer_sha256"] == reducer_sha256:
                        return
            record_checkpoint.save_checkpoint(
                folder, anchor, commits[-1], len(commits), state, reducer_sha256=reducer_sha256
            )
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError, zipfile.BadZipFile):
            # The checkpoint is optional. The verified Git state is still usable.
            pass

    def _maybe_save_lens_index(self, anchor: str, commits: list[str], index: dict,
                               loaded_sequence: int) -> None:
        folder = self._active_checkpoint_dir()
        if folder is None or not commits:
            return
        target = folder / lens_index.INDEX_NAME
        try:
            info = target.lstat()
        except OSError:
            info = None
        try:
            source_sha256 = None
            if (loaded_sequence > 0
                    and len(commits) - loaded_sequence < lens_index.SAVE_TAIL_THRESHOLD
                    and info is not None
                    and time.time() - info.st_mtime < lens_index.SAVE_INTERVAL_SECONDS):
                header = lens_index.read_index_header(target)
                if header is not None and self._checkpoint_on_chain(header, anchor, commits):
                    source_sha256 = record_checkpoint.reducer_source_sha256()
                    if header["source_sha256"] == source_sha256:
                        return
            lens_index.save_index(
                folder, anchor, commits[-1], len(commits), index, source_sha256=source_sha256
            )
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError,
                zipfile.BadZipFile, zlib.error):
            # The lens index is optional. Verified streaming always remains available.
            pass

    @staticmethod
    def _checkpoint_on_chain(header: dict, anchor: str, commits: list[str]) -> bool:
        """Only a recent checkpoint of this journal's own first-parent history may defer a save."""
        sequence = header.get("sequence")
        return (header.get("anchor") == anchor and type(sequence) is int
                and 0 < sequence <= len(commits) and commits[sequence - 1] == header.get("commit"))

    @staticmethod
    def _extends_replay(kept: dict, commits: list[str]) -> bool:
        previous = kept["commits"]
        return (len(previous) <= len(commits) and commits[len(previous) - 1] == previous[-1]
                and commits[:len(previous)] == previous)

    def _verified_state(self, *, extension_only: bool = False) -> tuple[dict, list[str], str]:
        """Internal borrowed state replay; public readers must copy before returning it.

        Extends an in-memory replay, including its event list if retained. Otherwise
        loads a sealed on-disk checkpoint when configured and verifies only tail
        commits without retaining events. An unusable checkpoint falls back to
        full replay from refs/house/foundation.
        """
        head, anchor, commits = self._load_chain()
        kept = getattr(self, "_replay", None)
        self._replay = None
        kept_events = None
        if kept is not None and self._extends_replay(kept, commits):
            done, state = len(kept["commits"]), kept["state"]
            kept_events = kept.get("events")
        else:
            require(not extension_only or kept is None, "journal no longer extends retained replay")
            folder = self._active_checkpoint_dir()
            loaded = (
                record_checkpoint.load_checkpoint(folder, anchor, commits)
                if folder is not None
                else None
            )
            if loaded is not None:
                done, state = loaded
            else:
                done, state = 0, None
        if kept_events is None:
            indexed_through, indexed = self._lesson_birth_prefix(commits)
            if done < len(commits) and indexed_through == done:
                births = indexed.copy()
                state = self._replay_state_from(commits, done, state, lesson_births=births)
                self._lesson_birth_index = (len(commits), commits[-1], births)
            else:
                state = self._replay_state_from(commits, done, state)
        elif done < len(commits):
            # Extend a copy: a reader still copying the previous list must not see it grow.
            state, kept_events = self._replay_from(commits, done, state, list(kept_events))
        self._replay = {"commits": commits, "state": state, "events": kept_events}
        if done < len(commits):
            self._maybe_save_checkpoint(anchor, commits, state)
        return state, commits, head

    def _check_event_foundation(self, event: dict) -> None:
        if event["op"] == "daughter-bootstrap":
            require(isinstance(event["data"], dict) and event["data"].get("foundation") == self.ref(ANCHOR),
                    "daughter bootstrap foundation differs from verified journal")

    def _replay_state_from(self, commits: list[str], done: int, state: dict | None, *,
                           lesson_births: dict[str, float] | None = None) -> dict:
        """Verify and apply commits[done:] without retaining an in-memory event list."""
        if done == len(commits):
            assert state is not None
            return state
        seq = done
        for _, event in self._read_verified_commit_stream(commits, done):
            record_work.bump(self, 2)
            self._check_event_foundation(event)
            state = apply_event(state, event, prior_events=_LazyEventPrefix(self, commits, 0, seq))
            if lesson_births is not None and event["op"] == "learn":
                lesson_births[event["data"]["lesson"]] = event["at"]
            seq += 1
        assert state is not None
        return state

    def _verified_read(self, *, extension_only: bool = False) -> tuple[dict, list[dict], str]:
        """Internal borrowed full replay; public readers must copy before returning it.

        Every read used to replay all events from the foundation: about three seconds at 28,700 events, and
        each write threw that away, so the coordinator answered residents about once a minute (21 November).
        A Record now keeps its own last verified replay, never handed out, and applies only the commits that
        extend it; any other history is replayed from the foundation, and any failure discards the replay.
        A retained inspection can require an extension and leave a full replay to a fresh worker."""
        head, _, commits = self._load_chain()
        kept = getattr(self, "_replay", None)
        self._replay = None
        if kept is not None and self._extends_replay(kept, commits):
            done, state = len(kept["commits"]), kept["state"]
            events = (
                kept["events"]
                if kept.get("events") is not None
                else self._read_verified_events_slice(commits, 0, done)
            )
        else:
            require(not extension_only or kept is None, "journal no longer extends retained replay")
            done, state, events = 0, None, []
        state, events = self._replay_from(commits, done, state, events)
        self._replay = {"commits": commits, "state": state, "events": events}
        return state, events, head

    def _replay_from(self, commits: list[str], done: int, state: dict | None,
                     events: list[dict], *, stop: int | None = None) -> tuple[dict, list[dict]]:
        """Verify and apply commits[done:stop] on top of a replay of commits[:done]."""
        if done == (len(commits) if stop is None else stop):
            assert state is not None
            return state, events
        for _, event in self._read_verified_commit_stream(commits, done, stop):
            record_work.bump(self, 2)
            self._check_event_foundation(event)
            state = apply_event(state, event, prior_events=events)
            events.append(event)
        assert state is not None
        return state, events

    def found(self, name: str, rules: str, owner_key: str = "") -> dict:
        with self.locked():
            require(not self.ref(REF) and not self.ref(ANCHOR), "house already exists")
            event = {"id": str(uuid.uuid4()), "op": "found", "actor": "founder",
                     "at": time.time(), "data": {"name": name, "rules": rules,
                     "owner_key": owner_key.strip(), "house_id": str(uuid.uuid4())}}
            state = apply_event(None, event)
            oid = self.commit(event, None)
            # Atomic ref transaction; restart cannot find a half-founded house.
            self.journal_git("update-ref", "--stdin", data=(f"start\ncreate {ANCHOR} {oid}\n"
                             f"create {REF} {oid}\nprepare\ncommit\n").encode())
            self._chain_cache = (oid, oid, [oid])
            return {"head": oid, "anchor": oid, "house_id": state["house_id"]}

    def append(self, op: str, actor: str, data: dict, request: str | None = None, *, check=None) -> dict:
        """Append an event, optionally checking current state under the writer lock."""
        request = request or str(uuid.uuid4())
        with self.locked():
            if not self._uses_legacy_read_hook():
                state, commits, head = self._verified_state()
                if request in state["receipts"]:
                    sequence = state["receipts"][request]
                    cached_events = self._replay.get("events") if self._replay else None
                    if cached_events is not None:
                        prior = cached_events[sequence - 1]
                    else:
                        prior = self._read_verified_events_slice(commits, sequence - 1, sequence)[0]
                    require(prior["op"] == op and prior["actor"] == actor and prior["data"] == data,
                            "request id reused with different content")
                    return {"request": request, "sequence": sequence, "replayed": True}
                work_state = copy.deepcopy(state)
                prior_events = _LazyEventPrefix(self, commits)
            else:
                work_state, events, head = self.read()
                if request in work_state["receipts"]:
                    sequence = work_state["receipts"][request]
                    prior = events[sequence - 1]
                    require(prior["op"] == op and prior["actor"] == actor and prior["data"] == data,
                            "request id reused with different content")
                    return {"request": request, "sequence": sequence, "replayed": True}
                prior_events = events
                commits = None
            if check is not None:
                check(work_state)
            event = {"id": request, "op": op, "actor": actor,
                     "at": max(time.time(), work_state["at"]), "data": data}
            require(len(canonical(event)) <= 8000000, "event exceeds 8 MB")
            record_work.bump(self, 3)
            self._check_event_foundation(event)
            next_state = apply_event(work_state, event, prior_events=prior_events)
            if op == "shelf" and data.get("kind") == "need-answer" and "study_copy_grant" in data:
                # Check live inputs only at admission. Replay must also work on
                # hosts where the trusted receipt and source have been retired.
                from .study_copy_command import grant_inputs
                grant_inputs(self, data["study_copy_grant"])
            oid = self.commit(event, head)
            self.journal_git("update-ref", REF, oid, head)
            if commits:
                self._chain_cache = (oid, commits[0], [*commits, oid])
            return {"request": request, "sequence": next_state["sequence"], "head": oid,
                    "replayed": False}

    def bundle(self, destination: str) -> dict:
        with self.locked():
            if self._uses_legacy_read_hook():
                state, _, head = self._verified_read()
            else:
                state, _, head = self._verified_state()
            target = Path(destination).resolve()
            require(not target.exists(), "bundle destination already exists")
            self.journal_git("bundle", "create", str(target), REF, ANCHOR)
            return {"head": head, "anchor": self.ref(ANCHOR), "events": state["sequence"],
                    "bundle": str(target)}

    def _publish_restored_refs(self, anchor: str, head: str) -> None:
        """Publish both verified ref targets together under the writer lock."""
        self.journal_git("update-ref", "--stdin", data=(f"start\ncreate {REF} {head}\n"
                 f"create {ANCHOR} {anchor}\nprepare\ncommit\n").encode())

    def _restore_verified(self, source: str, expected_anchor: str, *,
                          selected_head: str | None = None) -> tuple[dict, dict, list[str], str, float, float]:
        """Restore and return (receipt, state, commits, prefix_sha256, first_at, last_at)."""
        if selected_head is not None:
            require(len(selected_head) == 40 and all(c in "0123456789abcdef" for c in selected_head),
                    "selected checkpoint head must be a full lowercase SHA-1 object ID")
        with self.locked():
            require(not self.ref(REF) and not self.ref(ANCHOR), "refuse to overwrite an existing house")
            source = str(Path(source).resolve())
            advertised = self.journal_git("bundle", "list-heads", source).decode().splitlines()
            refs = dict(line.split(" ", 1)[::-1] for line in advertised)
            require(set(refs) == {REF, ANCHOR} and refs[ANCHOR] == expected_anchor,
                    "bundle trust anchor mismatch")
            # Fetch objects to temporary refs, validate before publishing canonical refs.
            prefix = "refs/house-import/" + uuid.uuid4().hex
            try:
                self.journal_git("fetch", "--no-write-fetch-head", source,
                         f"{REF}:{prefix}/ledger", f"{ANCHOR}:{prefix}/foundation")
                if selected_head is not None and selected_head != refs[REF]:
                    lineage = self.journal_git("rev-list", "--first-parent", refs[REF]).decode().splitlines()
                    require(selected_head in lineage,
                            "selected checkpoint is outside the bundle's first-parent history")
                    refs[REF] = selected_head
                # Validate the imported chain from scratch using an isolated Record view
                # without retaining all events or deep-copying state.
                reader = Record(self.journal_root, checkpoint_dir=None)
                original_ref = reader.ref
                reader.ref = lambda name: refs[name] if name in refs else original_ref(name)
                head, _, commits = reader._load_chain()
                hasher = hashlib.sha256()
                state: dict | None = None
                first_at: float | None = None
                last_at: float | None = None
                parent: str | None = None
                seq = 0
                with reader._batch_object_reader(persistent=len(commits) > VERIFY_BATCH) as read_batch:
                    for batch_start in range(0, len(commits), VERIFY_BATCH):
                        batch = commits[batch_start:min(batch_start + VERIFY_BATCH, len(commits))]
                        queries = [value for oid in batch for value in (oid, f"{oid}:event.json")]
                        objects = read_batch(queries)
                        for index, oid in enumerate(batch):
                            commit_kind, commit = objects[2 * index]
                            event_kind, raw = objects[2 * index + 1]
                            event = reader._verify_commit_pair(parent, commit_kind, commit, event_kind, raw)
                            record_work.bump(reader, 2)
                            reader._check_event_foundation(event)
                            state = apply_event(state, event, prior_events=_LazyEventPrefix(reader, commits, 0, seq))
                            self._update_prefix_digest(hasher, oid, commit, raw)
                            if first_at is None:
                                first_at = event["at"]
                            last_at = event["at"]
                            parent = oid
                            seq += 1
                assert state is not None and first_at is not None and last_at is not None
                self._publish_restored_refs(expected_anchor, head)
                self._chain_cache = (head, expected_anchor, commits)
                self._replay = {"commits": commits, "state": state, "events": None}
                receipt = {"head": head, "events": state["sequence"], "anchor": expected_anchor}
                return receipt, state, commits, hasher.hexdigest(), first_at, last_at
            finally:
                for suffix in ("ledger", "foundation"):
                    self.journal_git("update-ref", "-d", f"{prefix}/{suffix}")

    def restore(self, source: str, expected_anchor: str, *, selected_head: str | None = None) -> dict:
        """Restore a full bundle or a verified first-parent point within that bundle."""
        receipt, _, _, _, _, _ = self._restore_verified(
            source, expected_anchor, selected_head=selected_head
        )
        return receipt
