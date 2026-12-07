"""A publication-only spool for events already checked by Record's replay."""
import hashlib
from itertools import islice
import marshal
import sqlite3

from .history_cache import cache_key, seal, valid
from .history_writer_store import InvalidWriterCache, read_checkpoint, write_checkpoint
from .record import ANCHOR, REF, apply_event, canonical, record_work, require


VERIFY_BATCH = 96
VERIFY_BYTES = 32*1024*1024
OBJECT_BATCH = 4096
SNAPSHOT_INTERVAL = 1024
COLD_SNAPSHOT_INTERVAL = 8192
SPOOL_VERSION = 2
EVENT_FIELDS = "seq, commit_id, blob, op, label, digest, auth"
CHRONICLE_OPS = ("shelf", "council-propose", "council-enact", "owner-migrate")
ROOM_EVENTS = (b"room-plan", b"room-repurpose", b"room-close", b"room-open")


def git_object(kind, data):
    return hashlib.sha1(kind + b" " + str(len(data)).encode() + b"\0" + data).digest()


def batches(items, limit):
    items = iter(items)
    while batch := list(islice(items, limit)):
        yield batch


class VerifiedJournal:
    """Keep an authenticated Git prefix under the publisher's private lock."""
    def __init__(self, path, record, revision):
        self.path, self.record, self.revision = path, record, revision
        self.key = cache_key(path.parent)
        self.length = 0

    def __enter__(self):
        self.db = sqlite3.connect(self.path)
        self.path.chmod(0o600)
        self.db.execute("PRAGMA cache_size=-8192")
        if self.db.execute("PRAGMA user_version").fetchone()[0] != SPOOL_VERSION:
            self.db.executescript(
                "BEGIN; DROP TABLE IF EXISTS events; DROP TABLE IF EXISTS checkpoint; DROP TABLE IF EXISTS progress;"
                "CREATE TABLE events (seq INTEGER PRIMARY KEY, commit_id TEXT, blob BLOB, op TEXT,"
                " label BLOB, digest BLOB, auth BLOB, body BLOB);"
                "CREATE INDEX events_by_op ON events (op, seq);"
                "CREATE TABLE checkpoint (id INTEGER PRIMARY KEY, digest BLOB, body BLOB);"
                "CREATE TABLE progress (id INTEGER PRIMARY KEY, auth BLOB, body BLOB);"
                f"PRAGMA user_version={SPOOL_VERSION}; COMMIT;")
        return self

    def __exit__(self, *args):
        self.db.close()

    def reset(self):
        self.db.execute("DELETE FROM checkpoint")
        self.db.execute("DELETE FROM events")
        self.db.execute("DELETE FROM progress")
        self.length = 0

    def progress(self, commits):
        row = self.db.execute("SELECT auth, body FROM progress WHERE id=1").fetchone()
        if row is None:
            if self.db.execute("SELECT 1 FROM events LIMIT 1").fetchone() is not None:
                raise InvalidWriterCache("Publication journal progress is missing")
            return 0
        auth, body = row
        if not valid(body, auth, self.key, b"journal-progress:"+self.scope):
            raise InvalidWriterCache("Invalid publication journal progress seal")
        count, head = marshal.loads(body)
        last, = self.db.execute("SELECT MAX(seq) FROM events").fetchone()
        if type(count) is not int or last != count or not 0 < count <= len(commits) or commits[count-1] != head:
            raise InvalidWriterCache("Publication journal prefix is no longer on the anchored Git chain")
        # The first-parent walk has read the commits. Check that their verified
        # trees and event blobs still exist, without reading their contents again.
        expected_seq = 1
        for rows in batches(self.db.execute(f"SELECT {EVENT_FIELDS} FROM events ORDER BY seq"), OBJECT_BATCH):
            queries = []
            for row in rows:
                seq, commit, blob, *_ = row
                if seq != expected_seq or seq > count or commit != commits[seq-1] or not self.valid_event(row):
                    raise InvalidWriterCache("Invalid publication journal event receipt")
                expected_seq += 1
                queries.extend((git_object(b"tree", b"100644 event.json\0"+blob).hex(), blob.hex()))
            response = self.record.journal_git("cat-file", "--batch-check=%(objectname) %(objecttype)",
                                               data=("\n".join(queries)+"\n").encode()).decode().splitlines()
            expected = [oid+(" tree" if i % 2 == 0 else " blob") for i, oid in enumerate(queries)]
            if response != expected:
                raise InvalidWriterCache("Verified journal objects are missing from Git")
        if expected_seq != count+1:
            raise InvalidWriterCache("Publication journal receipts are incomplete")
        return count

    def checkpoint(self, commits):
        value = read_checkpoint(self.db, "checkpoint", key=self.key, context=self.scope)
        if value is None:
            return 0, None
        head, state = value
        count = state["sequence"]
        if type(count) is not int or not 0 < count <= self.length or commits[count-1] != head:
            raise InvalidWriterCache("Invalid publication journal state sequence")
        return count, state

    def read(self):
        record = self.record
        record_work.bump(record, 0)
        head, anchor = record.ref(REF), record.ref(ANCHOR)
        require(bool(head and anchor), "house not founded/restored; read AGENTS.md")
        self.scope = anchor.encode()+b":"+self.revision.encode()
        commits = record.journal_git("rev-list", "--reverse", "--first-parent", head).decode().splitlines()
        require(bool(commits) and commits[0] == anchor, "foundation anchor mismatch")
        try:
            self.length = self.progress(commits)
        except (EOFError, AttributeError, TypeError, ValueError):
            self.reset()
        try:
            snapshot, state = self.checkpoint(commits)
        except (EOFError, KeyError, TypeError, ValueError):
            self.db.execute("DELETE FROM checkpoint")
            snapshot, state = 0, None
        try:
            for event in JournalEvents(self, snapshot, self.length):
                state = apply_event(state, event, prior_events=self)
        except (EOFError, KeyError, TypeError, ValueError):
            self.reset()
            snapshot, state = 0, None
        return self.verify(head, commits, snapshot, state)

    def verification_batches(self, commits):
        """Limit each verifier call by both Git object bytes and event count."""
        for window in batches(commits, OBJECT_BATCH):
            queries = [value for oid in window for value in (oid, oid+":event.json")]
            raw = self.record.journal_git("cat-file", "--batch-check=%(objecttype) %(objectsize)",
                                          data=("\n".join(queries)+"\n").encode()).splitlines()
            require(len(raw) == len(queries), "invalid Git object size stream")
            batch, total = [], 0
            for i, oid in enumerate(window):
                commit, event = raw[2*i].split(), raw[2*i+1].split()
                require(len(commit) == 2 and commit[0] == b"commit"
                        and len(event) == 2 and event[0] == b"blob", "missing journal object")
                size = int(commit[1])+int(event[1])
                if batch and (len(batch) == VERIFY_BATCH or total+size > VERIFY_BYTES):
                    yield batch
                    batch, total = [], 0
                batch.append(oid)
                total += size
            if batch:
                yield batch

    def verify(self, head, commits, snapshot, state):
        start = self.length
        cold = snapshot == 0
        for batch in self.verification_batches(islice(commits, start, None)):
            previous = commits[self.length-1] if self.length else None
            self.pending = iter(batch)
            if previous is None:
                state, _ = self.record._replay_from(batch, 0, state, self)
            else:
                state, _ = self.record._replay_from([previous, *batch], 1, state, self)
            require(state["sequence"] == self.length, "publication journal sequence mismatch")
            progress = marshal.dumps((self.length, batch[-1]))
            self.db.execute("INSERT OR REPLACE INTO progress VALUES (1, ?, ?)",
                            (seal(progress, self.key, b"journal-progress:"+self.scope), progress))
            interval = COLD_SNAPSHOT_INTERVAL if cold else SNAPSHOT_INTERVAL
            if self.length-snapshot >= interval:
                self.save_checkpoint(batch[-1], state)
                snapshot = self.length
            self.db.commit()
        require(state is not None and state["sequence"] == self.length == len(commits),
                "publication journal head mismatch")
        if cold and snapshot != self.length:
            self.save_checkpoint(head, state)
            self.db.commit()
        return {key: state[key] for key in ("house_id", "name", "at", "sequence")}, self, head

    def save_checkpoint(self, head, state):
        write_checkpoint(self.db, "checkpoint", marshal.dumps((head, state)), key=self.key, context=self.scope)

    def event_payload(self, seq, commit, blob, op, label, digest):
        if label is None:
            label_field = b"\0"
        else:
            label_field = b"\1"+label
        return seq.to_bytes(8, "big")+bytes.fromhex(commit)+blob+op.encode()+b"\0"+label_field+digest

    def valid_event(self, row):
        try:
            *fields, auth = row
            seq, commit, blob, op, label, digest = fields
            if (type(seq) is not int or not isinstance(commit, str) or len(commit) != 40
                    or not isinstance(blob, bytes) or len(blob) != 20 or not isinstance(op, str)
                    or (label is not None and not isinstance(label, bytes))
                    or not isinstance(digest, bytes) or len(digest) != 32):
                return False
            return valid(self.event_payload(*fields), auth, self.key, b"journal-event:"+self.scope)
        except (AttributeError, OverflowError, TypeError, ValueError):
            return False

    def append(self, event):
        self.length += 1
        commit = next(self.pending)
        op = event["op"]
        label = None
        if op == "learn":
            label = event["data"]["lesson"]
        elif op == "life":
            label = event["data"].get("kind")
        label = label.encode("utf-8", "surrogatepass") if isinstance(label, str) else None
        raw = marshal.dumps(event)
        fields = (self.length, commit, git_object(b"blob", canonical(event)), op, label, hashlib.sha256(raw).digest())
        auth = seal(self.event_payload(*fields), self.key, b"journal-event:"+self.scope)
        self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (*fields, auth, raw))

    def __len__(self):
        return self.length

    def decode(self, row):
        *fields, body = row
        if (not isinstance(body, bytes) or not self.valid_event(fields)
                or hashlib.sha256(body).digest() != fields[-2]):
            raise InvalidWriterCache("A verified publication event is damaged")
        try:
            event = marshal.loads(body)
        except (EOFError, TypeError, ValueError) as error:
            raise InvalidWriterCache("A verified publication event cannot be decoded") from error
        if not isinstance(event, dict) or event.get("op") != fields[3] or not isinstance(event.get("data"), dict):
            raise InvalidWriterCache("A verified publication event has invalid fields")
        return event

    def __getitem__(self, index):
        if isinstance(index, slice):
            first, stop, step = index.indices(len(self))
            if step != 1:
                return [self[i] for i in range(first, stop, step)]
            return JournalEvents(self, first, stop)
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        row = self.db.execute(f"SELECT {EVENT_FIELDS}, body FROM events WHERE seq=?", (index+1,)).fetchone()
        if row is None:
            raise InvalidWriterCache("A verified publication event is missing")
        return self.decode(row)

    def update_lessons(self, sequences, first, stop):
        rows = self.db.execute(f"SELECT {EVENT_FIELDS} FROM events "
                               "WHERE op='learn' AND seq > ? AND seq <= ? ORDER BY seq", (first, stop))
        for row in rows:
            seq, _, _, _, label, *_ = row
            if not isinstance(label, bytes) or not self.valid_event(row):
                raise InvalidWriterCache("A verified lesson receipt is damaged")
            try:
                sequences[label.decode("utf-8", "surrogatepass")] = seq
            except UnicodeError as error:
                raise InvalidWriterCache("A verified lesson ID cannot be decoded") from error

    def recent(self, count, byte_limit):
        """Return a contiguous trailing window, bounded before materializing event bodies."""
        rows = self.db.execute(f"SELECT {EVENT_FIELDS}, typeof(body), length(body) "
                               "FROM events ORDER BY seq DESC LIMIT ?", (count,))
        events = []
        expected = self.length
        for *fields, kind, size in rows:
            if fields[0] != expected or kind != "blob" or not self.valid_event(fields):
                raise InvalidWriterCache("A verified publication event is damaged")
            if size > byte_limit:
                break
            events.append(self[expected-1])
            expected -= 1
            byte_limit -= size
        events.reverse()
        return events

    def chronicle_events(self):
        for row in self.db.execute(
                f"SELECT {EVENT_FIELDS}, body FROM events WHERE op IN (?, ?, ?, ?) "
                "OR (op='life' AND label IN (?, ?, ?, ?)) ORDER BY seq", (*CHRONICLE_OPS, *ROOM_EVENTS)):
            yield {**self.decode(row), "sequence": row[0]}


class JournalEvents:
    """A bounded slice of the verified spool, read only when iterated."""
    def __init__(self, journal, first, stop):
        self.journal, self.first, self.stop = journal, first, stop

    def __len__(self):
        return max(0, self.stop-self.first)

    def __iter__(self):
        if self.first >= self.stop:
            return
        rows = self.journal.db.execute(
            f"SELECT {EVENT_FIELDS}, body FROM events WHERE seq > ? AND seq <= ? ORDER BY seq", (self.first, self.stop))
        count = self.first
        for row in rows:
            count += 1
            if row[0] != count:
                raise InvalidWriterCache("A verified publication event is missing")
            yield self.journal.decode(row)
        if count != self.stop:
            raise InvalidWriterCache("A verified publication event is missing")

    def __getitem__(self, index):
        if isinstance(index, slice):
            first, stop, step = index.indices(len(self))
            if step != 1:
                return [self[i] for i in range(first, stop, step)]
            return JournalEvents(self.journal, self.first+first, self.first+stop)
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        return self.journal[self.first+index]
