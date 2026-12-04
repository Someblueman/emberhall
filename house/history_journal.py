"""A publication-only spool for events already checked by Record's replay."""
import hashlib
import marshal
import sqlite3

from .record import ANCHOR, REF, record_work, require
from .history_writer_store import InvalidWriterCache, read_checkpoint, write_checkpoint


VERIFY_BATCH = 96
CHRONICLE_OPS = ("shelf", "council-propose", "council-enact", "owner-migrate")


class VerifiedJournal:
    """Keep validated state and events under the publisher's private lock."""
    def __init__(self, path, record, revision):
        self.path, self.record, self.revision = path, record, revision
        self.length = 0

    def __enter__(self):
        self.db = sqlite3.connect(self.path)
        self.path.chmod(0o600)
        self.db.execute("PRAGMA cache_size=-8192")
        self.db.execute("CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, op TEXT, label TEXT, digest BLOB, body BLOB)")
        self.db.execute("CREATE INDEX IF NOT EXISTS events_by_op ON events (op, seq)")
        self.db.execute("CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY, digest BLOB, body BLOB)")
        return self

    def __exit__(self, *args):
        self.db.close()

    def reset(self):
        self.db.execute("DELETE FROM checkpoint")
        self.db.execute("DELETE FROM events")
        self.length = 0

    def checkpoint(self, anchor):
        try:
            value = read_checkpoint(self.db, "checkpoint")
            if value is None:
                return None
            previous_anchor, head, revision, state = value
            last, = self.db.execute("SELECT MAX(seq) FROM events").fetchone()
            if (previous_anchor == anchor and revision == self.revision
                    and isinstance(head, str) and type(last) is int and state["sequence"] == last):
                self.length = last
                return head, state
        except (EOFError, KeyError, TypeError, ValueError):
            pass
        return None

    def read(self):
        record = self.record
        record_work.bump(record, 0)
        head, anchor = record.ref(REF), record.ref(ANCHOR)
        require(bool(head and anchor), "house not founded/restored; read AGENTS.md")
        saved = self.checkpoint(anchor)
        if saved is not None:
            previous, state = saved
            del saved
            if previous == head:
                return self.public_state(state), self, head
            try:
                suffix = record.git("rev-list", "--reverse", "--first-parent", previous+".."+head).decode().splitlines()
                if suffix:
                    return self.verify(head, anchor, suffix, previous, state)
            except (ValueError, sqlite3.DatabaseError):
                self.db.rollback()
            del state
        self.reset()
        commits = record.git("rev-list", "--reverse", "--first-parent", head).decode().splitlines()
        require(bool(commits) and commits[0] == anchor, "foundation anchor mismatch")
        return self.verify(head, anchor, commits, None, None)

    def verify(self, head, anchor, commits, previous, state):
        for first in range(0, len(commits), VERIFY_BATCH):
            batch = commits[first:first+VERIFY_BATCH]
            if previous is None:
                state, _ = self.record._replay_from(batch, 0, state, self)
            else:
                state, _ = self.record._replay_from([previous, *batch], 1, state, self)
            previous = batch[-1]
        require(previous == head and state is not None and state["sequence"] == self.length,
                "publication journal head mismatch")
        if commits:
            payload = marshal.dumps((anchor, head, self.revision, state))
            write_checkpoint(self.db, "checkpoint", payload)
            self.db.commit()
        return self.public_state(state), self, head

    @staticmethod
    def public_state(state):
        # Projection metadata and the Chronicle need no other reducer state.
        return {key: state[key] for key in ("house_id", "name", "at", "sequence")}

    def append(self, event):
        self.length += 1
        op = event["op"]
        label = None
        if op == "learn":
            label = event["data"]["lesson"]
        elif op == "life":
            label = event["data"].get("kind")
        raw = marshal.dumps(event)
        self.db.execute("INSERT INTO events VALUES (?, ?, ?, ?, ?)",
                        (self.length, op, label, hashlib.sha256(raw).digest(), raw))

    def __len__(self):
        return self.length

    @staticmethod
    def decode(digest, body):
        if hashlib.sha256(body).digest() != digest:
            raise InvalidWriterCache("A verified publication event is damaged")
        return marshal.loads(body)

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
        row = self.db.execute("SELECT digest, body FROM events WHERE seq=?", (index+1,)).fetchone()
        if row is None:
            raise InvalidWriterCache("A verified publication event is missing")
        return self.decode(*row)

    def lessons(self, stop):
        return {label: seq for label, seq in self.db.execute(
            'SELECT label, seq FROM events WHERE op="learn" AND seq <= ? ORDER BY seq', (stop,))}

    def chronicle_events(self):
        for seq, digest, body in self.db.execute(
                """SELECT seq, digest, body FROM events WHERE op IN (?, ?, ?, ?)
                   OR (op='life' AND label IN ('room-plan','room-repurpose','room-close','room-open'))
                   ORDER BY seq""", CHRONICLE_OPS):
            yield {**self.decode(digest, body), "sequence": seq}


class JournalEvents:
    """A bounded slice of the verified spool, read only when iterated."""
    def __init__(self, journal, first, stop):
        self.journal, self.first, self.stop = journal, first, stop

    def __len__(self):
        return max(0, self.stop-self.first)

    def __iter__(self):
        rows = self.journal.db.execute(
            "SELECT seq, digest, body FROM events WHERE seq > ? AND seq <= ? ORDER BY seq", (self.first, self.stop))
        count = self.first
        for seq, digest, body in rows:
            count += 1
            if seq != count:
                raise InvalidWriterCache("A verified publication event is missing")
            yield self.journal.decode(digest, body)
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
