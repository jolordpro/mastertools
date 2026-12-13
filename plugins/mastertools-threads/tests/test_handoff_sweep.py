"""handoff_sweep.py: the daily sweep backs up live threads with no fresh auto-backup.

A thread whose only turn ended on an interrupt never ran the Stop hook, so it was never backed up; the sweep
catches it. Fake HOME and handoff folder, as in test_handoff.py.
Run from the plugin folder: python3 -I -m unittest discover -s tests -p 'test_handoff_sweep.py'
"""
import datetime as dt, json, os, shutil, subprocess, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_handoff import SCRIPTS, TID, TID2, Base, all_text, read, write
FILLER = 'notes on the plan ' * 9000

def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')

def interrupted(ts):
    rows = [{'type': 'user', 'uuid': 'u1', 'timestamp': ts, 'message': {'content': 'Plan the banner pass. ' + FILLER}}, {'type': 'assistant', 'uuid': 'a1', 'timestamp': ts, 'message': {'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': 't1', 'name': 'AskUserQuestion', 'input': {'questions': []}}]}}, {'type': 'user', 'uuid': 'u2', 'timestamp': ts, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content': 'interrupted'}]}}, {'type': 'user', 'uuid': 'u3', 'timestamp': ts, 'message': {'content': [{'type': 'text', 'text': '[Request interrupted by user for tool use]'}]}}]
    return '\n'.join((json.dumps(r) for r in rows)) + '\n'

class TestSweep(Base):

    def setUp(self):
        super().setUp()
        write(os.path.join(self.home, '.config', 'handoff', 'auto'), '')
        self.proj = os.path.join(self.home, 'proj')
        os.makedirs(self.proj)
        self.hours_ago = time.time() - 2 * 3600

    def stamp(self, tid):
        return os.path.join(self.home, '.cache', 'handoff', 'stamps', tid)

    def old_transcript(self, tid, mtime=None, touched=None):
        m = mtime or self.hours_ago
        p = self.transcript(tid, interrupted(iso(m)))
        t = touched or m
        os.utime(p, (t, t))
        return p

    def digests(self):
        return [p for p, _ in all_text(self.root) if os.path.basename(p) == 'AUTO-DIGEST.md']

    def test_thread_with_no_finished_turn_is_backed_up(self):
        self.record(TID, 'HOME: Banner pass', cwd=self.proj)
        self.old_transcript(TID)
        self.assertFalse(os.path.exists(self.stamp(TID)))
        r = self.run_script('handoff_sweep.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('1 with no fresh backup, 1 backed up, 0 not', r.stdout)
        self.assertTrue(os.path.exists(self.stamp(TID)))
        self.assertTrue(self.digests(), 'sweep wrote no digest')
        self.assertNotIn('Banner pass', r.stdout)

    def test_fresh_archived_active_and_small_are_left_alone(self):
        self.record(TID, 'HOME: Fresh', cwd=self.proj)
        self.old_transcript(TID)
        write(self.stamp(TID), '')
        os.utime(self.stamp(TID), (self.hours_ago + 60, self.hours_ago + 60))
        d = {'cliSessionId': TID2, 'sessionId': 'local_bbbb2222', 'title': 'HOME: Archived', 'cwd': self.proj, 'lastActivityAt': time.time() * 1000, 'isArchived': True}
        write(os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', 'acct1234', 'org1', 'local_bbbb2222.json'), json.dumps(d))
        self.old_transcript(TID2)
        active, small = ('33333333-0000-0000-0000-000000000003', '44444444-0000-0000-0000-000000000004')
        self.record(active, 'HOME: Running now', cwd=self.proj, local='local_cccc3333')
        self.old_transcript(active, mtime=time.time() - 60)
        self.record(small, 'HOME: Small', cwd=self.proj, local='local_dddd4444')
        p = self.transcript(small, '{"type": "user", "message": {"content": "hi"}}\n')
        os.utime(p, (self.hours_ago, self.hours_ago))
        r = self.run_script('handoff_sweep.py')
        self.assertIn('0 with no fresh backup', r.stdout)
        self.assertEqual(self.digests(), [])

    def test_stale_stamp_is_refreshed(self):
        self.record(TID, 'HOME: Long turn', cwd=self.proj)
        self.old_transcript(TID)
        write(self.stamp(TID), '')
        os.utime(self.stamp(TID), (self.hours_ago - 5 * 3600, self.hours_ago - 5 * 3600))
        r = self.run_script('handoff_sweep.py')
        self.assertIn('1 backed up', r.stdout)
        self.assertGreaterEqual(os.path.getmtime(self.stamp(TID)), int(self.hours_ago))

    def test_fenced_thread_gets_the_pointer_only(self):
        self.fence('Quorvix')
        self.record(TID, 'HOME: Quorvix 2026', cwd=self.proj)
        self.old_transcript(TID)
        r = self.run_script('handoff_sweep.py')
        self.assertIn('1 backed up', r.stdout)
        names = [os.path.basename(p) for p, _ in all_text(self.root)]
        self.assertIn('POINTER.md', names)
        self.assertEqual(self.digests(), [])
        self.assertNotIn('Quorvix', r.stdout)

    def test_a_touched_file_is_not_activity(self):
        self.record(TID, 'HOME: Old thread', cwd=self.proj)
        self.old_transcript(TID, mtime=time.time() - 40 * 86400, touched=time.time() - 3600)
        r = self.run_script('handoff_sweep.py')
        self.assertIn('0 with no fresh backup', r.stdout)

    def test_off_without_opt_in(self):
        os.remove(os.path.join(self.home, '.config', 'handoff', 'auto'))
        self.record(TID, 'HOME: Banner pass', cwd=self.proj)
        self.old_transcript(TID)
        r = self.run_script('handoff_sweep.py')
        self.assertEqual((r.stdout, r.returncode), ('', 0))
        self.assertFalse(os.path.exists(self.stamp(TID)))

    def test_dry_run_lists_without_writing(self):
        self.record(TID, 'HOME: Banner pass', cwd=self.proj)
        self.old_transcript(TID)
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn('%s listed' % TID[:8], r.stdout)
        self.assertFalse(os.path.exists(self.stamp(TID)))

    def test_window_is_30_days(self):
        self.record(TID, 'HOME: Quiet thread', cwd=self.proj)
        self.old_transcript(TID, mtime=time.time() - 20 * 86400)
        r = self.run_script('handoff_sweep.py')
        self.assertIn('1 with no fresh backup, 1 backed up, 0 not', r.stdout)

    def test_last_turn_soon_after_a_backup_is_not_dropped(self):
        self.record(TID, 'HOME: Quick follow-up', cwd=self.proj)
        self.old_transcript(TID)
        write(self.stamp(TID), '')
        os.utime(self.stamp(TID), (self.hours_ago - 300, self.hours_ago - 300))
        r = self.run_script('handoff_sweep.py')
        self.assertIn('1 backed up, 0 not', r.stdout)

    def test_turn_soon_after_a_backup_is_caught(self):
        self.record(TID, 'HOME: Two quick turns', cwd=self.proj)
        p = self.old_transcript(TID)
        r = self.run_script('handoff_auto.py', TID)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(abs(os.path.getmtime(self.stamp(TID)) - int(self.hours_ago)), 2, 'stamp = last line covered')
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn(' 0 with no fresh backup', r.stdout)
        with open(p, 'a') as f:
            f.write(json.dumps({'type': 'user', 'uuid': 'u9', 'timestamp': iso(self.hours_ago + 45), 'message': {'content': 'One more thing.'}}) + '\n')
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn(' 1 with no fresh backup', r.stdout)
        r = self.run_script('handoff_sweep.py')
        self.assertIn('1 backed up, 0 not', r.stdout, r.stdout + r.stderr)
        self.assertLess(abs(os.path.getmtime(self.stamp(TID)) - int(self.hours_ago + 45)), 2)
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn(' 0 with no fresh backup', r.stdout)

    def test_stop_hook_summary_line_is_not_a_new_turn(self):
        self.record(TID, 'HOME: Hook summary', cwd=self.proj)
        p = self.old_transcript(TID)
        r = self.run_script('handoff_auto.py', TID)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(p, 'a') as f:
            f.write(json.dumps({'type': 'system', 'subtype': 'stop_hook_summary', 'timestamp': iso(self.hours_ago + 4)}) + '\n')
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn(' 0 with no fresh backup', r.stdout)
        with open(p, 'a') as f:
            f.write(json.dumps({'type': 'assistant', 'uuid': 'a9', 'timestamp': iso(self.hours_ago + 60), 'message': {'content': 'Done.'}}) + '\n')
        r = self.run_script('handoff_sweep.py', '--dry-run')
        self.assertIn(' 1 with no fresh backup', r.stdout)

    def test_throttled_thread_runs_with_force(self):
        self.record(TID, 'HOME: Busy thread', cwd=self.proj)
        self.old_transcript(TID, mtime=time.time() - 10 * 60)
        write(self.stamp(TID), '')
        os.utime(self.stamp(TID), (time.time() - 20 * 60,) * 2)
        r = self.run_script('handoff_sweep.py', '--idle', '5')
        self.assertIn('1 backed up, 0 not', r.stdout, r.stdout + r.stderr)

    def test_timeout_counts_as_failed_and_the_sweep_goes_on(self):
        self.record(TID, 'HOME: Slow one', cwd=self.proj)
        self.old_transcript(TID)
        self.record(TID2, 'HOME: Next one', cwd=self.proj, local='local_bbbb2222')
        self.old_transcript(TID2)
        driver = "import subprocess, sys; sys.argv = ['handoff_sweep.py']; sys.path.insert(0, %r)\nimport handoff_sweep\nreal = subprocess.run\ndef fake(cmd, **kw):\n    if %r in cmd:\n        raise subprocess.TimeoutExpired(cmd, kw.get('timeout'))\n    return real(cmd, **kw)\nhandoff_sweep.subprocess.run = fake\nsys.exit(handoff_sweep.main())\n" % (SCRIPTS, TID)
        r = subprocess.run([sys.executable, '-I', '-c', driver], capture_output=True, text=True, env=self.env(), timeout=300)
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertNotIn('Traceback', r.stderr)
        self.assertIn('2 with no fresh backup, 1 backed up, 1 not', r.stdout)
        self.assertIn('%s NOT backed up' % TID[:8], r.stdout)
        self.assertIn('%s backed up' % TID2[:8], r.stdout)

class TestAutoFailure(Base):

    def setUp(self):
        super().setUp()
        write(os.path.join(self.home, '.config', 'handoff', 'auto'), '')
        self.scripts = os.path.join(self.tmp, 'scripts')
        shutil.copytree(SCRIPTS, self.scripts)
        write(os.path.join(self.scripts, 'handoff_extract.py'), "import sys\nsys.exit('extract broke')\n")
        self.record(TID, 'HOME: Banner pass', cwd=self.tmp)
        self.transcript(TID, interrupted(iso(time.time() - 7200)))
        self.folder = os.path.join(self.root, 'HOME- Banner pass')
        write(os.path.join(self.folder, '.thread-id'), TID + '\n')
        self.good = '# Auto-backup: good one\n\nthe real digest\n'
        write(os.path.join(self.folder, 'AUTO-DIGEST.md'), self.good)
        self.stamp = os.path.join(self.home, '.cache', 'handoff', 'stamps', TID)

    def run_broken(self, *args, stdin=None):
        return subprocess.run([sys.executable, '-I', os.path.join(self.scripts, 'handoff_auto.py'), *args], input=stdin, capture_output=True, text=True, env=self.env(), timeout=120)

    def test_failed_digest_keeps_the_good_one_and_no_stamp(self):
        r = self.run_broken(TID, '--force')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(read(os.path.join(self.folder, 'AUTO-DIGEST.md')), self.good)
        self.assertFalse(os.path.exists(self.stamp))
        self.assertFalse(os.path.exists(self.stamp + '.run'))

    def test_stop_hook_never_fails_the_session(self):
        r = self.run_broken(stdin=json.dumps({'session_id': TID, 'cwd': self.tmp}))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(read(os.path.join(self.folder, 'AUTO-DIGEST.md')), self.good)
        self.assertFalse(os.path.exists(self.stamp))

    def test_a_running_backup_is_not_doubled(self):
        os.makedirs(os.path.dirname(self.stamp), exist_ok=True)
        write(self.stamp + '.run', '')
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(self.stamp))
        os.utime(self.stamp + '.run', (time.time() - 3600,) * 2)
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(self.stamp))
        self.assertNotEqual(read(os.path.join(self.folder, 'AUTO-DIGEST.md')), self.good)
if __name__ == '__main__':
    unittest.main()
