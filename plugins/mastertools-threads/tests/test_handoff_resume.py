"""Resume fixes: private text stays out of START-HERE and printed output, scope labels, live warnings.

Every test runs on a fake HOME and a fake handoff folder in a temp dir, through the Base harness in test_handoff.py.
Each fix has a counter-check that proves the test can fail.
Run from the plugin folder: python3 -I -m unittest discover -s tests -p 'test_handoff_resume.py'
"""
import json, os, subprocess, sys, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_handoff import TID, TID2, Base, read, write
import test_handoff_account as acct_tests
SECRET_WORD = 'Zarnfeld'

class TestRollupHidesPrivateText(Base):

    def thread(self, name, tid, hidden):
        f = os.path.join(self.root, name)
        write(os.path.join(f, '.thread-id'), tid + '\n')
        write(os.path.join(f, 'SUMMARY.md'), f'# t\n\n- Next: file the {SECRET_WORD} return\n- Red flags: 🔴 {SECRET_WORD} payment due Friday\n')
        write(os.path.join(f, 'HANDOFF.md'), f'# t\n\n## Open decisions\n\n- Pay {SECRET_WORD} now or later?\n')
        if hidden:
            write(os.path.join(f, 'POINTER.md'), f'# private thread {tid[:8]}\n\nPrivate thread: its full handoff stays elsewhere.\n')
        return f

    def rollup(self):
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        return (r.stdout + r.stderr, read(os.path.join(self.root, 'START-HERE.md')))

    def test_private_flag_text_stays_out(self):
        self.fence('private: Quorvix')
        self.thread(f'private-{TID[:8]}', TID, hidden=True)
        printed, text = self.rollup()
        self.assertNotIn(SECRET_WORD, text)
        self.assertNotIn(SECRET_WORD, printed)
        red = text.split('## Red flags')[1].split('## Threads')[0]
        self.assertIn('🔴 a flag in its private handoff', red)

    def test_counter_check_plain_thread_keeps_its_text(self):
        self.thread('Plain', TID2, hidden=False)
        _, text = self.rollup()
        self.assertIn(f'{SECRET_WORD} payment due Friday', text)
        self.assertIn(f'file the {SECRET_WORD} return', text)

    def test_child_of_private_parent_hidden_too(self):
        parent = self.thread(f'private-{TID[:8]}', TID, hidden=True)
        child = os.path.join(parent, 'HOME- Child')
        write(os.path.join(child, '.thread-id'), TID2 + '\n')
        write(os.path.join(child, 'SUMMARY.md'), f'# c\n\n- Red flags: 🔴 {SECRET_WORD} letter unsigned\n')
        printed, text = self.rollup()
        self.assertNotIn(SECRET_WORD, text + printed)

class ScopeBase(unittest.TestCase):
    setUp, tearDown, env, run_hook, state = (acct_tests.AccountNudge.setUp, acct_tests.AccountNudge.tearDown, acct_tests.AccountNudge.env, acct_tests.AccountNudge.run_hook, acct_tests.AccountNudge.state)
    record = acct_tests.AccountNudge.record

    def rec(self, local, tid, title, hours_ago, **extra):
        d = os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', acct_tests.OLD, 'org')
        os.makedirs(d, exist_ok=True)
        rec = {'sessionId': local, 'cliSessionId': tid, 'title': title, 'isArchived': False, 'cwd': self.proj, 'lastActivityAt': (time.time() - hours_ago * 3600) * 1000, **extra}
        with open(os.path.join(d, local + '.json'), 'w') as f:
            json.dump(rec, f)

    def first_ask(self, tid, text):
        write(os.path.join(self.home, '.claude', 'projects', 'p', tid + '.jsonl'), json.dumps({'type': 'user', 'message': {'content': text}}) + '\n')

    def scope(self, *args):
        self.run_hook(acct_tests.OLD)
        self.run_hook(acct_tests.NEW, HANDOFF_ATTENDED='0')
        p = subprocess.run([sys.executable, '-I', acct_tests.SCRIPT, '--scope', *args], capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

class TestScopeLabels(ScopeBase):

    def setUp(self):
        ScopeBase.setUp(self)
        self.rec('local_0101', 't-sched', 'Daily backup check', 10, scheduledTaskId='backup-check')
        self.rec('local_0102', 't-resume1', 'Resume main account threads', 10)
        self.rec('local_0103', 't-resume2', 'Pickup', 10)
        self.first_ask('t-resume2', 'resume my threads from the other account')
        self.rec('local_0104', 't-work', 'Site copy pass', 10)
        self.first_ask('t-work', 'tighten the about page')

    def test_runs_left_out_and_counted(self):
        out = self.scope()
        self.assertIn('[work] Site copy pass', out)
        self.assertIn('transcript t-work', out)
        for gone in ('Daily backup check', 'Resume main account threads', 'Pickup'):
            self.assertNotIn(gone, out)
        self.assertIn('Left out (--all lists them): 1 scheduled runs, 2 resume runs.', out)

    def test_all_lists_them_labelled(self):
        out = self.scope('--all')
        self.assertIn('[scheduled run] Daily backup check', out)
        self.assertIn('[resume run] Resume main account threads', out)
        self.assertIn('[resume run] Pickup', out)

    def test_nudge_counts_work_only(self):
        self.run_hook(acct_tests.OLD)
        out = self.run_hook(acct_tests.NEW)
        self.assertIn('2 top-level threads', out)
        self.assertNotIn('Daily backup check', out)

class TestScopeLiveWarning(ScopeBase):

    def test_thread_active_after_the_switch_warned_before_not(self):
        self.rec('local_0201', 't-recent', 'Access app report', -0.1)
        self.rec('local_0202', 't-older', 'Reel notes', 1)
        lines = {l.split(' · ')[0]: l for l in self.scope().splitlines() if l.startswith('- [')}
        self.assertIn('after the switch: may still be open on', lines['- [work] Access app report'])
        self.assertIn('ask before resuming', lines['- [work] Access app report'])
        self.assertNotIn('may still be open', lines['- [work] Reel notes'])

class TestSameMacNewName(Base):
    MINE = 'a1b2c3d4e5f6'

    def env(self):
        return dict(Base.env(self), HANDOFF_MAC_ID=self.MINE)

    def check(self, stamp):
        self.record(TID, 'Shared', local='local_parent01')
        f = os.path.join(self.root, 'Shared')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        write(os.path.join(f, '.written-by'), stamp + '\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def test_same_hash_other_name_no_warning(self):
        out = self.check(f'StudioHost\t/elsewhere\t2026-11-27 09:00\tmac:{self.MINE}')
        self.assertNotIn('written by another Mac', out)

    def test_other_hash_warns(self):
        import socket
        me = socket.gethostname().split('.')[0]
        out = self.check(f'{me}\t/elsewhere\t2026-11-27 09:00\tmac:ffffffffffff')
        self.assertIn('written by another Mac', out)

    def test_old_stamp_remembered_name_no_warning(self):
        write(os.path.join(self.home, '.config', 'handoff', 'host-names'), 'StudioHost\n')
        out = self.check('studiohost\t/elsewhere\t2026-11-03 09:00')
        self.assertNotIn('written by another Mac', out)

    def test_old_stamp_unknown_name_warns(self):
        out = self.check('Other-Mac-Studio\t/elsewhere\t2026-11-03 09:00')
        self.assertIn('written by another Mac', out)

    def test_stamp_carries_hash_and_name_is_remembered(self):
        self.check('Other-Mac-Studio\t/elsewhere\t2026-11-03 09:00')
        self.run_script('handoff_tree.py', TID, '--dir', self.root, '--create')
        stamp = read(os.path.join(self.root, 'Shared', '.written-by'))
        self.assertIn(f'\tmac:{self.MINE}', stamp)
        self.assertNotIn('IOPlatformUUID', stamp)
        import socket
        names = read(os.path.join(self.home, '.config', 'handoff', 'host-names'))
        self.assertIn(socket.gethostname().split('.')[0], names)

class TestTreeLookupByTitle(Base):

    def tree(self, key):
        return self.run_script('handoff_tree.py', key, '--dir', self.root)

    def test_shared_title_lists_ids(self):
        self.record(TID, 'Site copy pass', local='local_0301')
        self.record(TID2, 'Site copy pass', local='local_0302')
        r = self.tree('site copy')
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn('2 threads match', r.stdout)
        self.assertIn(f'transcript {TID}', r.stdout)
        self.assertIn(f'transcript {TID2}', r.stdout)
        self.assertNotIn('No desktop session record', r.stdout + r.stderr)

    def test_whole_title_wins(self):
        self.record(TID, 'Reel', local='local_0303')
        self.record(TID2, 'Reel notes', local='local_0304')
        r = self.tree('reel')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('Reel notes', r.stdout)

    def test_counter_check_id_always_resolves(self):
        self.record(TID, 'Site copy pass', local='local_0305')
        self.record(TID2, 'Site copy pass', local='local_0306')
        r = self.tree(TID2)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('threads match', r.stdout)

    def test_private_match_listed_by_id_only(self):
        self.record(TID, f'{SECRET_WORD} plan', local='local_0307')
        self.record(TID2, 'Launch plan', local='local_0308')
        f = os.path.join(self.root, f'private-{TID[:8]}')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'POINTER.md'), f'# private thread {TID[:8]}\n')
        r = self.tree('plan')
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertNotIn(SECRET_WORD, r.stdout + r.stderr)
        self.assertIn(f'transcript {TID}', r.stdout)
        self.assertIn('Launch plan', r.stdout)
if __name__ == '__main__':
    unittest.main()
