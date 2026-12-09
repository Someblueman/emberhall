"""Private plain and independently verified block transcripts for native runs.

Each packed stream has a creation time and two replaceable activity slots.
Append-only frames carry a logical offset, arrival time and digest of their
metadata and decoded payload. A final empty frame seals the stream. The
stream reader can verify the prefix even if a slot or the last frame tore.
"""

from __future__ import annotations

from array import array
from collections import deque
from contextlib import ExitStack
from dataclasses import dataclass
import fcntl
import hashlib
import os
from pathlib import Path
import selectors
import signal
import struct
import subprocess
import termios
import time
from typing import BinaryIO
import zlib

NAMES = ("stdout.jsonl", "stderr.log")
BLOCK_BYTES = 128 * 1024
TAIL_BYTES = 8_000_000
PREFIX_BYTES = 64_000
SUFFIX = ".blocks"
FORMAT = "blocks-v1"
_HEADER = struct.Struct(">8sQ")
_MAGIC = b"EHLOG001"
_FIELDS = struct.Struct(">IIQQ")
_DIGEST_BYTES = 32
_FRAME_BYTES = _FIELDS.size + _DIGEST_BYTES
_POSITION = struct.Struct(">QQ")
_SLOT_BYTES = _POSITION.size + _DIGEST_BYTES
_DATA_OFFSET = _HEADER.size + 2 * _SLOT_BYTES


def packed_path(path: Path) -> Path:
    return path.with_name(path.name + SUFFIX)


@dataclass
class BlockCursor:
    """Follow one append-only file, retrying a torn frame from its start."""

    offset: int = 0
    size: int = 0
    observed_ns: int = 0
    sealed: bool = False
    terminal_offset: int | None = None

    def chunks(self, source, *, limit: int | None = None):
        if limit is None:
            limit = os.fstat(source.fileno()).st_size
        if self.terminal_offset is not None:
            self.sealed = limit == self.terminal_offset
            return
        source.seek(self.offset)
        if not self.offset:
            header = source.read(_HEADER.size)
            if len(header) != _HEADER.size:
                return
            magic, started = _HEADER.unpack(header)
            if magic != _MAGIC:
                return
            self.offset = _DATA_OFFSET
            self.observed_ns = started
            source.seek(self.offset)
        while limit - self.offset >= _FRAME_BYTES:
            frame = source.read(_FRAME_BYTES)
            if len(frame) != _FRAME_BYTES:
                return
            fields, digest = frame[:_FIELDS.size], frame[_FIELDS.size:]
            size, stored, observed, position = _FIELDS.unpack(fields)
            if (position != self.size or not 0 <= stored <= size <= BLOCK_BYTES
                    or bool(stored) != bool(size)):
                return
            if limit - self.offset < _FRAME_BYTES + stored:
                return
            payload = source.read(stored)
            if len(payload) != stored:
                return
            if stored < size:
                try:
                    decoder = zlib.decompressobj()
                    payload = decoder.decompress(payload, size + 1)
                except zlib.error:
                    return
                if not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
                    return
            if len(payload) != size or hashlib.sha256(fields + payload).digest() != digest:
                return
            self.offset += _FRAME_BYTES + stored
            if not size:
                if observed == 0:
                    self.terminal_offset = self.offset
                    self.sealed = self.offset == limit
                else:
                    self.offset -= _FRAME_BYTES
                return
            self.size += size
            self.observed_ns = observed
            yield payload


@dataclass(frozen=True)
class Transcript:
    path: Path
    packed: bool = False

    @classmethod
    def locate(cls, logical_path: Path) -> Transcript:
        blocks = packed_path(logical_path)
        if blocks.is_file():
            if logical_path.exists():
                raise ValueError(f"both transcript formats exist for {logical_path.name}")
            return cls(blocks, packed=True)
        return cls(logical_path)

    def activity(self, cursor: BlockCursor) -> tuple[int, float]:
        """Verify the logical prefix incrementally for a following reader."""
        with self.path.open("rb") as source:
            if not self.packed:
                stat = os.fstat(source.fileno())
                return stat.st_size, stat.st_mtime
            for _ in cursor.chunks(source):
                pass
            return cursor.size, cursor.observed_ns / 1_000_000_000

    def recent_activity(self) -> tuple[int, float]:
        """Read the last published arrival and recover any unindexed tail.

        Activity slots are hints written after verified framing bytes. The
        complete reader always verifies every frame from the start.
        """
        with self.path.open("rb") as source:
            stat = os.fstat(source.fileno())
            if not self.packed:
                return stat.st_size, stat.st_mtime
            header = source.read(_DATA_OFFSET)
            candidates = []
            if len(header) == _DATA_OFFSET and header.startswith(_MAGIC):
                for start in (_HEADER.size, _HEADER.size + _SLOT_BYTES):
                    fields = header[start:start + _POSITION.size]
                    digest = header[start + _POSITION.size:start + _SLOT_BYTES]
                    if hashlib.sha256(fields).digest() == digest:
                        offset, position = _POSITION.unpack(fields)
                        if _DATA_OFFSET <= offset < stat.st_size:
                            candidates.append((offset, position))
            cursor = BlockCursor()
            for offset, position in sorted(candidates, reverse=True):
                candidate = BlockCursor(offset=offset, size=position)
                frames = candidate.chunks(source, limit=stat.st_size)
                if next(frames, None) is not None:
                    cursor = candidate
                    break
            for _ in cursor.chunks(source, limit=stat.st_size):
                pass
            return cursor.size, cursor.observed_ns / 1_000_000_000

    def chunks(self, *, require_complete: bool = False):
        with self.path.open("rb") as source:
            if self.packed:
                cursor = BlockCursor()
                yield from cursor.chunks(source)
                if require_complete and not cursor.sealed:
                    raise ValueError(f"incomplete transcript: {self.path.name}")
            else:
                while chunk := source.read(BLOCK_BYTES):
                    yield chunk

    def complete(self) -> bool:
        cursor = BlockCursor()
        self.activity(cursor)
        return not self.packed or cursor.sealed

    def result_bytes(self) -> tuple[bytes, bool, bool]:
        """Return the original parser window, usage cutoff and completeness."""
        with self.path.open("rb") as source:
            if not self.packed:
                size = os.fstat(source.fileno()).st_size
                truncated = size > TAIL_BYTES
                prefix = source.read(PREFIX_BYTES) + b"\n" if truncated else b""
                source.seek(max(0, size - TAIL_BYTES))
                return prefix + source.read(min(size, TAIL_BYTES)), truncated, True
            cursor = BlockCursor()
            prefix = bytearray()
            tail = deque()
            kept = 0
            for chunk in cursor.chunks(source):
                prefix.extend(chunk[:PREFIX_BYTES - len(prefix)])
                tail.append(chunk)
                kept += len(chunk)
                while kept - len(tail[0]) >= TAIL_BYTES:
                    kept -= len(tail.popleft())
            data = b"".join(tail)
            truncated = cursor.size > TAIL_BYTES
            if truncated:
                data = bytes(prefix) + b"\n" + data[-TAIL_BYTES:]
            return data, truncated, cursor.sealed


def initialize(directory: Path) -> None:
    header = _HEADER.pack(_MAGIC, time.time_ns()) + bytes(2 * _SLOT_BYTES)
    created = []
    try:
        for name in NAMES:
            path = packed_path(directory / name)
            descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            created.append(path)
            with os.fdopen(descriptor, "wb") as output:
                output.write(header)
    except OSError:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise


@dataclass
class BlockWriter:
    output: BinaryIO
    size: int = 0
    track_activity: bool = False
    slot: int = 0

    def write(self, data: bytes, observed: int) -> None:
        if len(data) > BLOCK_BYTES or bool(data) != (observed > 0):
            raise ValueError("invalid transcript block size or arrival time")
        offset = self.output.tell() if self.track_activity else 0
        compressed = zlib.compress(data) if data else b""
        stored = compressed if len(compressed) < len(data) else data
        fields = _FIELDS.pack(len(data), len(stored), observed, self.size)
        frame = memoryview(fields + hashlib.sha256(fields + data).digest() + stored)
        while frame:
            written = self.output.write(frame)
            if not written:
                raise OSError("could not append transcript block")
            frame = frame[written:]
        if self.track_activity and data:
            # Alternating checksummed slots leave the previous arrival usable
            # if capture ends during an update. pwrite leaves the append
            # position alone, and the slot is never needed to decode.
            fields = _POSITION.pack(offset, self.size)
            record = fields + hashlib.sha256(fields).digest()
            os.pwrite(self.output.fileno(), record, _HEADER.size + self.slot * _SLOT_BYTES)
            self.slot = 1 - self.slot
        self.size += len(data)


def _drain_ready(pipe, writer: BlockWriter) -> None:
    # The native parent has exited. Take the bytes already queued even if
    # a background descendant still holds (or writes to) the same pipe.
    pending = array("i", [0])
    fcntl.ioctl(pipe, termios.FIONREAD, pending, True)
    remaining = pending[0]
    while remaining:
        data = os.read(pipe.fileno(), min(remaining, BLOCK_BYTES))
        if not data:
            raise OSError("transcript pipe closed during final drain")
        writer.write(data, time.time_ns())
        remaining -= len(data)


def capture(argv: list[str], directory: Path) -> int:
    """Run inside the gated process group, independently of the coordinator."""
    with ExitStack() as stack:
        writers = []
        for name in NAMES:
            output = stack.enter_context(packed_path(directory / name).open("r+b", buffering=0))
            output.seek(0, os.SEEK_END)
            writers.append(BlockWriter(output, track_activity=True))
        ready = stack.enter_context(selectors.DefaultSelector())
        process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   restore_signals=False)
        try:
            for pipe, writer in zip((process.stdout, process.stderr), writers):
                stack.enter_context(pipe)
                ready.register(pipe, selectors.EVENT_READ, writer)
            while process.poll() is None:
                if not ready.get_map():
                    break
                for key, _ in ready.select(timeout=0.05):
                    data = os.read(key.fd, BLOCK_BYTES)
                    if data:
                        key.data.write(data, time.time_ns())
                    else:
                        ready.unregister(key.fileobj)
            code = process.wait()
            for key in ready.get_map().values():
                _drain_ready(key.fileobj, key.data)
            for writer in writers:
                writer.write(b"", 0)
        except BaseException:
            if process.poll() is None:
                process.kill()
                process.wait()
            raise
    if code < 0:
        signum = -code
        if signum != signal.SIGKILL:
            signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)
    return code
