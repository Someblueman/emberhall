"""Private portions of compact run facts, separate from immutable public files."""
import hashlib
import marshal
import re

from .history_companion_publish import read_private_state, save_private_state
from .history_portions import MAX_FRAMES
from .public_history import sealed_node_bytes


BLOCK_BYTES = 64_000_000
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


class Overlay:
    """Append temporary encoder nodes without copying the source node table."""
    def __init__(self, nodes):
        self.base = nodes
        self.tail = []
        self.start = len(nodes)

    def __len__(self):
        return self.start+len(self.tail)

    def __getitem__(self, index):
        if index < 0:
            index += len(self)
        if index < self.start:
            return self.base[index]
        return self.tail[index-self.start]

    def append(self, node):
        self.tail.append(node)

    def __delitem__(self, suffix):
        if suffix.step is not None or suffix.stop is not None or suffix.start < self.start:
            raise ValueError("Cannot change source nodes")
        del self.tail[suffix.start-self.start:]


class InvalidRunBlock(ValueError):
    pass


class RunBlocks:
    def __init__(self, folder, view):
        self.folder = folder
        self.view = view
        self.closed = []
        self.tail = []
        self.loaded = None

    def restore(self, state):
        closed, tail = state["blocks"], state["tail"]
        count = state["count"]
        if (not isinstance(closed, list) or not all(isinstance(key, str) and DIGEST.fullmatch(key) for key in closed)
                or not isinstance(tail, list) or len(tail) >= MAX_FRAMES
                or len(closed)*MAX_FRAMES+len(tail) != count):
            raise ValueError("Invalid run block checkpoint")
        self.closed, self.tail = closed, tail

    def _key(self, first, stop, payload):
        refs = self.view.frame_refs[first:stop]
        return hashlib.sha256(self.view.nodes.mark(max(refs)+1)+sealed_node_bytes(refs.tolist())+
                              hashlib.sha256(payload).digest()).hexdigest()

    def add(self, selected, totals, context):
        self.tail.append((selected, totals, context) if totals is not None else None)
        if len(self.tail) == MAX_FRAMES:
            first = len(self.closed)*MAX_FRAMES
            payload = marshal.dumps(self.tail)
            if len(payload) > BLOCK_BYTES:
                raise ValueError("Run fact block exceeds its byte ceiling")
            key = self._key(first, first+MAX_FRAMES, payload)
            path = self.folder / key
            if read_private_state(path, BLOCK_BYTES, key=self.view.key) != payload:
                save_private_state(path, payload, key=self.view.key)
            if not path.is_file():
                raise OSError("Could not save run fact block")
            self.closed.append(key)
            self.tail = []

    def key(self, first, stop):
        if stop <= len(self.closed)*MAX_FRAMES:
            return self.closed[first//MAX_FRAMES]
        return None

    def rows(self, first, stop):
        block = first//MAX_FRAMES
        assert (stop-1)//MAX_FRAMES == block
        if block == len(self.closed):
            rows = self.tail
        elif self.loaded is not None and self.loaded[0] == block:
            rows = self.loaded[1]
        else:
            key = self.closed[block]
            payload = read_private_state(self.folder/key, BLOCK_BYTES, key=self.view.key)
            start = block*MAX_FRAMES
            if payload is None or self._key(start, start+MAX_FRAMES, payload) != key:
                raise InvalidRunBlock("Missing or invalid run fact block")
            try:
                rows = marshal.loads(payload)
                if not isinstance(rows, list) or len(rows) != MAX_FRAMES:
                    raise ValueError
            except (EOFError, TypeError, ValueError) as error:
                raise InvalidRunBlock("Malformed run fact block") from error
            self.loaded = block, rows
        start = block*MAX_FRAMES
        return rows[first-start:stop-start]

    def prune(self):
        keep = set(self.closed)
        try:
            for path in self.folder.iterdir():
                if DIGEST.fullmatch(path.name) and path.name not in keep:
                    path.unlink(missing_ok=True)
        except OSError:
            pass
