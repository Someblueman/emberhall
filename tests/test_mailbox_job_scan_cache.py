"""Conservative job-scan reuse on disposable metadata, never canonical state."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from house import mailbox_jobs as jobs


class JobScanCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.record = SimpleNamespace(common=Path(self.temp.name))
        self.root = self.record.common / 'house-home' / 'jobs'
        self.root.mkdir(parents=True)

    def put(self, number, status='done'):
        key = f'{number:064x}'
        path = self.root / key
        path.mkdir(exist_ok=True)
        jobs.write(path / 'job.json', dict(id=key, status=status, argv=['read']))
        return path / 'job.json'

    def test_large_unchanged_scan_reuses_decoding_but_returns_independent_values(self):
        for i in range(300):
            self.put(i)
        with patch.object(jobs, 'read_json', wraps=jobs.read_json) as read:
            first = jobs.jobs(self.record)
            self.assertEqual(read.call_count, 300)
            first[0]['argv'].append('mutated')
            first[0]['status'] = 'running'
            second = jobs.jobs(self.record)
            self.assertEqual(read.call_count, 300)
            self.assertEqual(len(second), 300)
            self.assertTrue(all(x['status'] == 'done' and x['argv'] == ['read'] for x in second))
            self.assertEqual(len({x['id'] for x in second}), 300)

    def test_atomic_replacement_new_job_and_removal_are_seen(self):
        old = self.put(1)
        jobs.jobs(self.record)
        self.put(1, 'queued')
        new = self.put(2, 'running')
        with patch.object(jobs, 'read_json', wraps=jobs.read_json) as read:
            found = jobs.jobs(self.record)
            self.assertEqual(read.call_count, 2)
        self.assertEqual({x['status'] for x in found}, {'queued', 'running'})
        old.unlink()
        new.unlink()
        self.assertEqual(jobs.jobs(self.record), [])
        self.assertEqual(self.record._mailbox_job_cache, {})

    def test_same_size_in_place_change_with_restored_mtime_is_not_reused(self):
        path = self.put(1)
        jobs.jobs(self.record)
        old = path.stat()
        raw = path.read_text()
        path.write_text(raw.replace('done', 'fail'))
        os.utime(path, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertEqual(jobs.jobs(self.record)[0]['status'], 'fail')

    def test_replaced_directory_with_same_job_bytes_invalidates(self):
        path = self.put(1)
        jobs.jobs(self.record)
        moved = self.root / 'old'
        path.parent.rename(moved)
        replacement = self.put(1)
        replacement.write_bytes((moved / 'job.json').read_bytes())
        with patch.object(jobs, 'read_json', wraps=jobs.read_json) as read:
            jobs.jobs(self.record)
            self.assertEqual(read.call_count, 1)

    def test_cached_file_symlink_and_oversize_are_refused(self):
        path = self.put(1)
        jobs.jobs(self.record)
        target = self.root / 'target.json'
        target.write_text(path.read_text())
        path.unlink()
        path.symlink_to(target)
        with self.assertRaises(ValueError):
            jobs.jobs(self.record)
        path.unlink()
        path.write_text('x' * 40)
        with patch.object(jobs, 'LIMIT', 20), self.assertRaises(ValueError):
            jobs.jobs(self.record)

    def test_directory_symlink_is_skipped_after_cache_warmup(self):
        path = self.put(1)
        jobs.jobs(self.record)
        moved = self.root / 'untrusted'
        path.parent.rename(moved)
        path.parent.symlink_to(moved, target_is_directory=True)
        self.assertEqual(jobs.jobs(self.record), [])
        self.assertEqual(self.record._mailbox_job_cache, {})

    def test_malformed_rewrite_cannot_reuse_previously_valid_job(self):
        path = self.put(1)
        jobs.jobs(self.record)
        path.write_text('{')
        with self.assertRaises(ValueError):
            jobs.jobs(self.record)
        self.put(1, 'queued')
        self.assertEqual(jobs.jobs(self.record)[0]['status'], 'queued')

    def test_cache_budget_and_missing_root(self):
        paths = [self.put(i) for i in range(3)]
        with patch.object(jobs, 'JOB_CACHE_ENTRIES', 1):
            self.assertEqual(len(jobs.jobs(self.record)), 3)
            self.assertEqual(len(self.record._mailbox_job_cache), 1)
        with patch.object(jobs, 'JOB_CACHE_BYTES', 1):
            self.assertEqual(len(jobs.jobs(self.record)), 3)
            self.assertEqual(self.record._mailbox_job_cache, {})
        for path in paths:
            path.unlink()
            path.parent.rmdir()
        self.root.rmdir()
        self.assertEqual(jobs.jobs(self.record), [])
        self.assertEqual(self.record._mailbox_job_cache, {})

    def test_concurrent_change_after_cached_stat_is_reloaded(self):
        path = self.put(1)
        jobs.jobs(self.record)
        original = jobs.os.stat
        count = 0
        def changing(*args, **kwargs):
            nonlocal count
            if args[0] == 'job.json':
                count += 1
                if count == 2:
                    # Atomic replace without calling the patched stat helper.
                    temporary = path.with_name('replacement')
                    temporary.write_text(json.dumps(dict(id=f'{1:064x}', status='queued', argv=['read'])))
                    temporary.replace(path)
            return original(*args, **kwargs)
        with patch.object(jobs.os, 'stat', side_effect=changing):
            self.assertEqual(jobs.jobs(self.record)[0]['status'], 'queued')
        self.assertEqual(jobs.jobs(self.record)[0]['status'], 'queued')


if __name__ == '__main__':
    unittest.main()
