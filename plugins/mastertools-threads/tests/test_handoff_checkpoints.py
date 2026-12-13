"""Per-thread checkpoints: where a thread's CHECKPOINT.md lives and the digest block that opens with it.

A plain thread keeps its checkpoint in its handoff folder; a thread with no folder, a fenced thread and a private
thread keep it local, never under the shared handoff folder. Every test runs on a fake HOME and a fake handoff
folder (the Base harness in test_handoff.py).
Run from the plugin folder: python3 -I -m unittest discover -s tests -p 'test_handoff_checkpoints.py'
"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_handoff import ROOT, SCRIPTS, TID, TID2, Base, all_text, read, write
TID_A2 = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
A_LINE = '- A step: grade the bridge stills, next export the large set. Safe to compact: yes'
B_LINE = "- B step: edit 7 waits on the opener pick. Safe to compact: yes"

def now(*lines):
    return '# Checkpoint\n\n## Now\n' + ''.join((l + '\n' for l in lines))

class CheckpointBase(Base):

    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.home, 'Developer')
        write(os.path.join(self.proj, 'PROGRESS.md'), '# Progress\n\n## Now\n' + B_LINE + '\n- older shared line\n\n## Log\n')
        self.a = self.thread('ANT- Bridge stills', TID, 'Bridge stills', 'local_aaaa1111')
        self.b = self.thread('ANT- Edit pass', TID2, 'Edit pass', 'local_bbbb2222')

    def thread(self, name, tid, title, local, cwd=None):
        f = os.path.join(self.root, name)
        write(os.path.join(f, '.thread-id'), tid + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        self.record(tid, title, cwd=cwd or self.proj, local=local)
        return f

    def cp(self, *args):
        return self.run_script('handoff_checkpoint.py', *args)

    def path(self, tid, cwd=None):
        r = self.cp('path', tid, '--cwd', cwd or self.proj)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def start(self, tid, source='compact', cwd=None):
        """Run the SessionStart hook as hooks/hooks.json does. No return-code check: hook() exits 1 when it prints
        no checkpoint, and the hook line in hooks.json ends in `true`."""
        payload = json.dumps({'session_id': tid, 'source': source, 'cwd': cwd or self.proj})
        r = subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, 'handoff_checkpoint.py'), 'hook'], input=payload, capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(r.stderr, '')
        return r.stdout

class TestOwnCheckpointAfterCompact(CheckpointBase):
    """The SessionStart hook prints this thread's own checkpoint after a compaction or a resume, never another's."""

    def test_a_gets_its_line_never_bs(self):
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE))
        write(os.path.join(self.b, 'CHECKPOINT.md'), now(B_LINE))
        out = self.start(TID)
        self.assertIn(A_LINE, out)
        self.assertNotIn(B_LINE, out)
        out = self.start(TID2)
        self.assertIn(B_LINE, out)
        self.assertNotIn(A_LINE, out)

    def test_resumed_id_gets_as_line(self):
        write(os.path.join(self.a, '.thread-id'), TID + '\n' + TID_A2 + '\n')
        self.record(TID_A2, 'Bridge stills', cwd=self.proj, local='local_cccc3333')
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE))
        out = self.start(TID_A2)
        self.assertIn(A_LINE, out)
        self.assertNotIn(B_LINE, out)

    def test_resume_prints_it_too(self):
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE))
        self.assertIn(A_LINE, self.start(TID, source='resume'))

    def test_every_start_names_the_path(self):
        out = self.start(TID, source='startup')
        self.assertIn(f"This thread's own checkpoint: {os.path.join(self.a, 'CHECKPOINT.md')}", out)
        self.assertNotIn(B_LINE, out)

    def test_counter_check_plain_startup_quiet(self):
        """A plain start never prints a checkpoint's text, only the one path line."""
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE))
        self.assertNotIn(A_LINE, self.start(TID, source='startup'))

    def test_long_checkpoint_is_cut(self):
        lines = [A_LINE] + [f'- step {i}: ' + 'word ' * 40 for i in range(200)] + ['- newest line']
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(*lines))
        out = self.start(TID)
        self.assertIn(A_LINE, out)
        self.assertIn('- newest line', out)
        self.assertLess(len(out), 9001)

class TestWhereItLives(CheckpointBase):

    def test_plain_thread_in_its_folder(self):
        self.assertEqual(self.path(TID), os.path.join(self.a, 'CHECKPOINT.md'))

    def test_no_folder_stays_local(self):
        tid = '12345678-0000-0000-0000-000000000000'
        self.record(tid, 'New thread', cwd=self.proj, local='local_dddd4444')
        self.assertEqual(self.path(tid), os.path.join(self.home, '.claude', 'handoffs-private', tid[:8], 'CHECKPOINT.md'))

    def test_fenced_thread_stays_local(self):
        self.fence('Brindlewick')
        tid = '22222222-0000-0000-0000-000000000000'
        f = self.thread('private-22222222', tid, 'Brindlewick intake', 'local_eeee5555')
        write(os.path.join(f, 'POINTER.md'), '# private thread 22222222\n\nFenced thread: nothing is copied.\n')
        p = self.path(tid)
        self.assertEqual(p, os.path.join(self.home, '.claude', 'handoffs-private', '22222222', 'CHECKPOINT.md'))

    def test_private_thread_never_under_shared_root(self):
        named = os.path.join(self.home, 'quorvix-project', 'handoff-notes')
        proj = os.path.dirname(named)
        os.makedirs(proj)
        self.fence('private: Quorvix', f'handoff_path: {proj} = {named}')
        tid = '33333333-0000-0000-0000-000000000000'
        f = self.thread('private-33333333', tid, 'HOME: Quorvix 2026', 'local_ffff6666', cwd=proj)
        write(os.path.join(f, 'POINTER.md'), '# private thread 33333333\n\nPrivate thread: its full handoff stays elsewhere.\n')
        p = self.path(tid, proj)
        self.assertEqual(p, os.path.join(named, '33333333', 'CHECKPOINT.md'))
        self.assertFalse(os.path.realpath(p).startswith(os.path.realpath(self.root) + os.sep))

    def test_private_by_title_with_plain_folder_fails_closed(self):
        self.fence('private: Quorvix')
        tid = '44444444-0000-0000-0000-000000000000'
        self.thread('HOME- Quorvix taxes', tid, 'HOME: Quorvix taxes', 'local_abab7777')
        p = self.path(tid)
        self.assertFalse(os.path.realpath(p).startswith(os.path.realpath(self.root) + os.sep), p)

    def test_show(self):
        r = self.cp('show', TID)
        self.assertEqual(r.returncode, 1)
        self.assertIn('No checkpoint yet', r.stdout)
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE))
        r = self.cp('show', TID)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(A_LINE, r.stdout)

class TestDigestBlock(CheckpointBase):

    def test_plain_digest_opens_with_it_fence_words_hidden(self):
        self.fence('private: Zorbleck')
        self.transcript(TID)
        write(os.path.join(self.a, 'CHECKPOINT.md'), now(A_LINE, '- ask Zorbleck about the frame'))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        digest = read(os.path.join(self.a, 'AUTO-DIGEST.md'))
        self.assertIn('## Where it stands', digest)
        self.assertLess(digest.index('## Where it stands'), digest.index('---'))
        self.assertIn(A_LINE, digest)
        self.assertNotIn('Zorbleck', digest)
        self.assertNotIn(B_LINE, digest)

    def test_counter_check_no_checkpoint_no_block(self):
        self.transcript(TID)
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertNotIn('## Where it stands', read(os.path.join(self.a, 'AUTO-DIGEST.md')))
if __name__ == '__main__':
    unittest.main()
