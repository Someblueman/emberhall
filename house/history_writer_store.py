"""Incremental publisher-owned node storage. The journal remains the authority."""
from collections import OrderedDict
import hashlib
import json
import marshal
import os
import sqlite3

from .public_history import sealed_node_bytes
from .history_cache import cache_key, seal, valid


class InvalidWriterCache(ValueError):
    pass


def fingerprint(key):
    return hashlib.sha256(key.encode()).digest()


CHECKPOINT_CHUNK = 1024*1024


class CheckpointReader:
    """Give marshal a checked stream without allocating a second state image."""
    def __init__(self, rows, key, purpose):
        self.key, self.purpose = key, purpose
        self.rows = iter(rows)
        self.buffer = memoryview(b"")
        self.digest = hashlib.sha256()
        self.next = 1

    def read(self, size):
        result = bytearray(size)
        count = self.readinto(result)
        return bytes(result[:count])

    def readinto(self, buffer):
        written = 0
        while written < len(buffer):
            if not self.buffer:
                row = next(self.rows, None)
                if row is None:
                    break
                index, digest, chunk = row
                if (index != self.next or not isinstance(chunk, bytes) or not 0 < len(chunk) <= CHECKPOINT_CHUNK
                        or not valid(chunk, digest, self.key, self.purpose+index.to_bytes(8, "big"))):
                    raise InvalidWriterCache("A checkpoint chunk is missing or damaged")
                self.next += 1
                self.digest.update(chunk)
                self.buffer = memoryview(chunk)
            count = min(len(buffer)-written, len(self.buffer))
            buffer[written:written+count] = self.buffer[:count]
            self.buffer = self.buffer[count:]
            written += count
        return written


def read_checkpoint(db, table, *, key=None, context=b""):
    row = db.execute(f"SELECT digest FROM {table} WHERE id=0").fetchone()
    if row is None:
        return None
    purpose = b"checkpoint:"+table.encode()+b":"+context
    reader = CheckpointReader(db.execute(f"SELECT id, digest, body FROM {table} WHERE id>0 ORDER BY id"), key, purpose)
    value = marshal.load(reader)
    combined = reader.digest.digest()
    expected = combined if key is None else seal(combined, key, purpose)
    if reader.read(1) or expected != row[0]:
        raise InvalidWriterCache("A checkpoint does not match its seal")
    return value


def write_checkpoint(db, table, payload, *, key=None, context=b""):
    purpose = b"checkpoint:"+table.encode()+b":"+context
    digest = hashlib.sha256(payload).digest()
    if key is not None:
        digest = seal(digest, key, purpose)
    db.execute(f"DELETE FROM {table}")
    db.execute(f"INSERT INTO {table} VALUES (0, ?, NULL)", (digest,))
    view = memoryview(payload)
    def chunks():
        for index, start in enumerate(range(0, len(view), CHECKPOINT_CHUNK), 1):
            chunk = view[start:start+CHECKPOINT_CHUNK]
            yield index, seal(chunk, key, purpose+index.to_bytes(8, "big")), chunk

    db.executemany(f"INSERT INTO {table} VALUES (?, ?, ?)", chunks())


class WriterStore:
    NAME = "history-writer-v1.sqlite3"
    REBUILD_NAME = "history-writer-v1.rebuild.sqlite3"

    def __init__(self, folder, legacy, *, name=NAME):
        self.path = folder / name
        self.legacy = legacy
        self.key = cache_key(folder)
        self.db = None
        self.nodes = StoredNodes(self)
        self.seen = StoredKeys(self)
        self.size = 0
        self.generation = None
        self.pending = None

    def __enter__(self):
        try:
            self.open()
        except sqlite3.DatabaseError:
            if self.db is not None:
                self.db.close()
            self.path.unlink(missing_ok=True)
            self.open()
        return self

    def open(self):
        self.db = sqlite3.connect(self.path, cached_statements=16)
        self.path.chmod(0o600)
        self.db.execute("PRAGMA cache_size=-32768")
        self.db.execute("CREATE TABLE IF NOT EXISTS nodes (id INTEGER PRIMARY KEY, key BLOB UNIQUE, digest BLOB, body BLOB)")
        self.db.execute("CREATE TABLE IF NOT EXISTS state (id INTEGER PRIMARY KEY, digest BLOB, body BLOB)")

    def __exit__(self, *error):
        self.db.close()

    def reset(self):
        self.db.close()
        self.path.unlink(missing_ok=True)
        self.open()

    def row(self, index, digest, node):
        body = sealed_node_bytes(node)
        return index, digest, seal(body, self.key, self.node_purpose(index, digest)), body

    def node_purpose(self, index, digest):
        return b"writer-node:"+self.generation+index.to_bytes(8, "big")+digest

    def legacy_stamp(self):
        try:
            stat = self.legacy.stat()
            return stat.st_ino, stat.st_size, stat.st_mtime_ns
        except FileNotFoundError:
            return None

    def load(self):
        try:
            checkpoint = read_checkpoint(self.db, "state", key=self.key)
            if checkpoint is None:
                return None
            cache, size, legacy, generation = checkpoint
            last, = self.db.execute("SELECT MAX(id) FROM nodes").fetchone()
            if (legacy != self.legacy_stamp() or size != (0 if last is None else last+1)
                    or not isinstance(generation, bytes) or len(generation) != 32):
                return None
            self.size = size
            self.generation = generation
            return {**cache, "nodes": self.nodes, "seen": self.seen}
        except (EOFError, TypeError, ValueError, sqlite3.DatabaseError):
            return None

    def initialize(self, cache):
        self.db.execute("DELETE FROM state")
        self.db.execute("DELETE FROM nodes")
        self.generation = os.urandom(32)
        original = cache["nodes"]
        if original:
            self.db.executemany("INSERT INTO nodes VALUES (?, ?, ?, ?)", (
                self.row(index, fingerprint(key), original[index])
                for key, index in cache["seen"].items()))
        self.size = len(original)
        cache.update(nodes=self.nodes, seen=self.seen)

    def save(self, cache):
        body = marshal.dumps(({key: value for key, value in cache.items() if key not in ("nodes", "seen")},
                              self.size, self.legacy_stamp(), self.generation))
        write_checkpoint(self.db, "state", body, key=self.key)
        self.db.commit()


class StoredNodes:
    def __init__(self, store):
        self.store = store
        self.recent = OrderedDict()

    def __len__(self):
        return self.store.size

    def checked(self, row, expected=None):
        if row is not None:
            index, digest, mac, body = row
            if ((expected is None or expected == digest) and isinstance(body, bytes)
                    and valid(body, mac, self.store.key, self.store.node_purpose(index, digest))):
                return json.loads(body)
        raise InvalidWriterCache("A publisher node is missing or damaged")

    def __getitem__(self, index):
        if isinstance(index, slice):
            start, stop, step = index.indices(len(self))
            if step != 1:
                return [self[i] for i in range(start, stop, step)]
            nodes = [self.checked(row) for row in self.store.db.execute(
                "SELECT id, key, digest, body FROM nodes WHERE id >= ? AND id < ? ORDER BY id", (start, stop))]
            if len(nodes) != stop-start:
                raise InvalidWriterCache("Publisher node range is incomplete")
            return nodes
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError(index)
        if index in self.recent:
            self.recent.move_to_end(index)
            return self.recent[index]
        row = self.store.db.execute("SELECT id, key, digest, body FROM nodes WHERE id=?", (index,)).fetchone()
        node = self.checked(row)
        self.recent[index] = node
        if len(self.recent) > 4096:
            self.recent.popitem(last=False)
        return node

    def append(self, node):
        self.store.db.execute("INSERT INTO nodes VALUES (?, ?, ?, ?)",
                              self.store.row(len(self), self.store.pending, node))
        self.store.pending = None
        self.store.size += 1

    def __delitem__(self, suffix):
        if suffix.step is not None or suffix.stop is not None or not 0 <= suffix.start <= len(self):
            raise ValueError("Cannot replace the publisher's sealed prefix")
        self.store.db.execute("DELETE FROM nodes WHERE id >= ?", (suffix.start,))
        for index in list(self.recent):
            if index >= suffix.start:
                del self.recent[index]
        self.store.size = suffix.start


class StoredKeys:
    def __init__(self, store):
        self.store = store
        self.recent = OrderedDict()
        self.bytes = 0

    def remember(self, key, index):
        self.recent[key] = index
        self.bytes += len(key)
        while len(self.recent) > 100_000 or self.bytes > 24_000_000:
            old, _ = self.recent.popitem(last=False)
            self.bytes -= len(old)

    def get(self, key):
        if key in self.recent:
            self.recent.move_to_end(key)
            return self.recent[key]
        digest = fingerprint(key)
        row = self.store.db.execute("SELECT id, key, digest, body FROM nodes WHERE key=?", (digest,)).fetchone()
        if row is None:
            return None
        index, stored, mac, body = row
        if stored != digest or not valid(body, mac, self.store.key, self.store.node_purpose(index, stored)):
            raise InvalidWriterCache("A publisher node key is damaged")
        self.remember(key, row[0])
        return row[0]

    def __setitem__(self, key, index):
        if index != self.store.size or self.store.pending is not None:
            raise ValueError("Invalid publisher node append")
        self.remember(key, index)
        self.store.pending = fingerprint(key)

    def __delitem__(self, key):
        # Encoder.forget retires the whole temporary suffix in one transaction.
        if self.recent.pop(key, None) is not None:
            self.bytes -= len(key)
