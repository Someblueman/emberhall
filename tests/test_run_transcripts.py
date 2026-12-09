"""Checks for transcript framing, exact parser windows and archive streaming."""
import io
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from house import home, mailbox_archive as archive, run_transcripts as transcripts


class TranscriptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.run = self.root / "run"
        self.run.mkdir()
        transcripts.initialize(self.run)

    def log(self, name="stdout.jsonl"):
        return transcripts.Transcript.locate(self.run / name)

    def write(self, name, chunks):
        with self.log(name).path.open("ab") as output:
            writer = transcripts.BlockWriter(output)
            for chunk in chunks:
                writer.write(chunk, 123_000_000_000)
            writer.write(b"", 0)

    def test_torn_frame_can_be_retried_without_double_counting_activity(self):
        log = self.log()
        cursor = transcripts.BlockCursor()
        compressed = b"native message\n" * 85
        raw = random.Random(24).randbytes(4096)
        frame = io.BytesIO()
        writer = transcripts.BlockWriter(frame)
        writer.write(compressed, 82_000_000_000)
        boundary = frame.tell()
        writer.write(raw, 84_000_000_000)
        writer.write(b"", 0)
        data = frame.getvalue()
        with log.path.open("ab") as output:
            output.write(data[:boundary + 77])
        self.assertEqual(log.activity(cursor), (len(compressed), 82))
        self.assertEqual(log.result_bytes(), (compressed, False, False))
        with self.assertRaisesRegex(ValueError, "incomplete transcript"):
            list(log.chunks(require_complete=True))

        with log.path.open("ab") as output:
            output.write(data[boundary + 77:])
        self.assertEqual(log.activity(cursor), (len(compressed) + len(raw), 84))
        self.assertTrue(cursor.sealed)
        self.assertEqual(log.result_bytes(), (compressed + raw, False, True))
        with log.path.open("ab") as output:
            output.write(data[boundary:])
        self.assertEqual(log.activity(cursor), (len(compressed) + len(raw), 84))
        self.assertFalse(cursor.sealed)

    def test_corrupt_frame_and_wrong_offset_cannot_extend_verified_prefix(self):
        self.write("stdout.jsonl", [b"intact"] + [b"maybe " * 100])
        log = self.log()
        data = bytearray(log.path.read_bytes())
        header_size = transcripts._DATA_OFFSET
        frame_size = transcripts._FRAME_BYTES
        second = header_size + frame_size + len(b"intact")
        corrupt = bytearray(data)
        corrupt[second + frame_size] ^= 1
        log.path.write_bytes(corrupt)
        self.assertEqual(log.result_bytes(), (b"intact", False, False))
        log.path.write_bytes(data[:header_size] + data[second:])
        self.assertEqual(log.result_bytes(), (b"", False, False))

    def test_activity_index_recovers_without_latest_slot_and_ignores_seal(self):
        log = self.log()
        with log.path.open("r+b", buffering=0) as output:
            output.seek(0, os.SEEK_END)
            writer = transcripts.BlockWriter(output, track_activity=True)
            writer.write(b"first", 82_000_000_000)
            writer.write(b"second", 84_000_000_000)
            writer.write(b"", 0)
            os.pwrite(output.fileno(), b"\xff", transcripts._HEADER.size + transcripts._SLOT_BYTES)
        self.assertEqual(log.recent_activity(), (11, 84))
        self.assertEqual(log.result_bytes(), (b"firstsecond", False, True))

    def test_plain_and_packed_parser_windows_agree_at_and_above_cutoff(self):
        stdout = ('{"type":"turn.completed","usage":{"input_tokens":17}}\n'
                  .encode())
        other = self.root / "plain"
        other.mkdir()
        coordinator = object.__new__(home.Coordinator)
        coordinator.private = self.root
        item = {"agent": "codex", "model": "fixture", "started_at": time.time()}
        for size in (transcripts.TAIL_BYTES, transcripts.TAIL_BYTES + 1):
            contents = b"prefix\xff\n" + b"x" * (size - len(stdout) - 9) + b"\n" + stdout
            for name, data in zip(transcripts.NAMES, (contents, b"stderr\x00")):
                (other / name).write_bytes(data)
                log = self.log(name)
                if log.packed:
                    log.path.unlink()
            transcripts.initialize(self.run)
            for name, data in zip(transcripts.NAMES, (contents, b"stderr\x00")):
                slices = (data[start:start + transcripts.BLOCK_BYTES]
                          for start in range(0, len(data), transcripts.BLOCK_BYTES))
                self.write(name, slices)
                self.assertEqual(self.log(name).result_bytes(),
                                 transcripts.Transcript.locate(other / name).result_bytes())
            plain = coordinator.run_result("plain", item, 0)
            packed = coordinator.run_result("run", item, 0)
            for key in ("outcome", "exit_code", "usage"):
                self.assertEqual(plain[key], packed[key])
            self.assertEqual(packed["usage"],
                             {} if size > transcripts.TAIL_BYTES else {"input_tokens": 17})

    def test_archive_uses_original_log_names_and_never_stages_plain_sources(self):
        contents = (b"codex stdout\n" * 1011, b"\x00stderr\xff\n")
        for name, data in zip(transcripts.NAMES, contents):
            self.write(name, [data])
        destination = self.root / "archive"
        archive.pack_closed_run(self.run, destination)
        self.assertEqual(archive.verify_archive_matches_source(self.run, destination), {"entries": 2})
        for name, data in zip(transcripts.NAMES, contents):
            self.assertEqual(archive.read_entry(destination, "logs/" + name), data)
            self.assertFalse((self.run / name).exists())
            self.assertEqual(self.log(name).path.stat().st_mode & 0o777, 0o600)
        log = self.log()
        with log.path.open("r+b") as output:
            output.truncate(log.path.stat().st_size - 1)
        with self.assertRaisesRegex(archive.ArchiveCorruptionError, "incomplete transcript"):
            archive.verify_archive_matches_source(self.run, destination)

    def test_capture_drains_both_streams_and_preserves_signal_exit(self):
        fixture = ("import os, signal, subprocess, sys; "
                   "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)']); "
                   "os.write(1, b'out' * 30000); os.write(2, b'err' * 30000); "
                   "os.kill(os.getpid(), signal.SIGTERM)")
        argv = [sys.executable, "-c", "from pathlib import Path; from house.run_transcripts "
                "import capture; import sys; raise SystemExit(capture(sys.argv[2:], Path(sys.argv[1])))",
                str(self.run), sys.executable, "-c", fixture]
        process = subprocess.Popen(argv, start_new_session=True)
        try:
            self.assertEqual(process.wait(timeout=6), -signal.SIGTERM)
        finally:
            home.kill_group(process.pid)
            process.wait(timeout=6)
        for name, repeated in zip(transcripts.NAMES, (b"out", b"err")):
            output, truncated, sealed = self.log(name).result_bytes()
            self.assertEqual(len(output), 90000)
            self.assertTrue(output == repeated * 30000)
            self.assertFalse(truncated)
            self.assertTrue(sealed)


if __name__ == "__main__":
    unittest.main()
