"""Account-switch notice (handoff_account.py).

Silent on the first run and on the same account; one notice after a switch naming only the old account's live
top-level threads not resumed yet; silent after that; off without the opt-in file. The account comes from
HANDOFF_ACCOUNT, then CLAUDE_CODE_ACCOUNT_UUID, then the newest desktop session record. Only an attended desktop
session spends the notice; two sessions starting together show it once; a broken state file is replaced; account
groups limit what a switch offers; hidden titles print as their id.
Runs on a fake HOME (with a fake desktop-app records folder) and a fake handoff folder in temp dirs.
Run from the plugin folder: python3 -I -m unittest discover -s tests -p 'test_handoff_account.py'
"""
import json, os, shutil, subprocess, sys, tempfile, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, 'skills', 'handoff', 'scripts', 'handoff_account.py')
OLD, NEW, OTHER = ('aaaaaaaa-1111', 'bbbbbbbb-2222', 'cccccccc-3333')
HOST_VARS = ('HANDOFF_ACCOUNT', 'HANDOFF_CONFIG', 'HANDOFF_ATTENDED', 'HANDOFF_DIR', 'CLAUDE_CODE_ACCOUNT_UUID', 'CLAUDE_CODE_ENTRYPOINT', 'CLAUDE_CODE_SESSION_ATTENDED')

class AccountNudge(unittest.TestCase):

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.conf = os.path.join(self.home, '.config', 'handoff')
        self.root = os.path.join(self.home, 'handoffs')
        os.makedirs(self.conf)
        os.makedirs(self.root)
        open(os.path.join(self.conf, 'auto'), 'w').close()
        self.proj = os.path.join(self.home, 'Developer', 'proj')
        os.makedirs(self.proj)
        now = time.time() * 1000
        self.record(OLD, 'local_0001', 't-live', 'Live thread', now, cwd=self.proj)
        self.record(OLD, 'local_0002', 't-old', 'Stale thread', now - 40 * 86400 * 1000)
        self.record(OLD, 'local_0003', 't-arch', 'Archived thread', now, archived=True)
        self.record(NEW, 'local_0004', 't-new', 'New account thread', now)

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def record(self, acct, local, tid, title, last, archived=False, cwd='', parent=None):
        d = os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', acct, 'org')
        os.makedirs(d, exist_ok=True)
        rec = {'sessionId': local, 'cliSessionId': tid, 'title': title, 'lastActivityAt': last, 'isArchived': archived, 'cwd': cwd}
        if parent:
            rec['spawnedFrom'] = {'sessionId': parent}
        with open(os.path.join(d, local + '.json'), 'w') as f:
            json.dump(rec, f)

    def env(self, acct=None, **extra):
        env = dict(os.environ, HOME=self.home, HANDOFF_DIR=self.root)
        for k in HOST_VARS:
            if k != 'HANDOFF_DIR':
                env.pop(k, None)
        if acct:
            env['HANDOFF_ACCOUNT'] = acct
        env.update(extra)
        return env

    def run_hook(self, acct=None, session_id=None, source='startup', **extra):
        p = subprocess.run([sys.executable, '-I', SCRIPT], input=json.dumps({'source': source, 'session_id': session_id}), capture_output=True, text=True, env=self.env(acct, **extra), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def state(self):
        with open(os.path.join(self.conf, 'last-account')) as f:
            return json.load(f)

    def test_window_is_30_days(self):
        self.record(OLD, 'local_0005', 't-20', 'Twenty days ago', time.time() * 1000 - 20 * 86400 * 1000)
        self.run_hook(OLD)
        self.assertIn('Twenty days ago', self.run_hook(NEW))

    def test_compact_start_is_silent_and_keeps_offer(self):
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(NEW, source='compact'), '')
        self.assertIn('Live thread', self.run_hook(NEW))

    def test_off_without_opt_in(self):
        os.remove(os.path.join(self.conf, 'auto'))
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(NEW), '')

    def test_account_from_newest_record(self):
        os.utime(self.path(OLD, 'local_0001'), (time.time() + 5,) * 2)
        self.run_hook()
        self.assertEqual(self.state()['account'], OLD)
        os.utime(self.path(NEW, 'local_0004'), (time.time() + 10,) * 2)
        self.assertIn('Live thread', self.run_hook())

    def test_app_account_id_beats_the_newest_record(self):
        os.utime(self.path(NEW, 'local_0004'), (time.time() + 10,) * 2)
        self.run_hook(CLAUDE_CODE_ACCOUNT_UUID=OLD)
        self.assertEqual(self.state()['account'], OLD)
        self.assertIn('Live thread', self.run_hook(CLAUDE_CODE_ACCOUNT_UUID=NEW))
        self.run_hook(OTHER, CLAUDE_CODE_ACCOUNT_UUID=NEW)
        self.assertEqual(self.state()['account'], OTHER)

    def test_unattended_session_records_but_keeps_the_notice(self):
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(NEW, CLAUDE_CODE_ENTRYPOINT='sdk-cli', CLAUDE_CODE_SESSION_ATTENDED='0'), '')
        s = self.state()
        self.assertEqual((s['account'], s['from'], s['shown']), (NEW, OLD, False))
        self.assertEqual(self.run_hook(NEW, CLAUDE_CODE_ENTRYPOINT='claude-desktop', CLAUDE_CODE_SESSION_ATTENDED='0'), '')
        self.assertEqual(self.run_hook(NEW, HANDOFF_ATTENDED='0'), '')
        out = self.run_hook(NEW, CLAUDE_CODE_ENTRYPOINT='claude-desktop', CLAUDE_CODE_SESSION_ATTENDED='1')
        self.assertIn('Live thread', out)
        self.assertTrue(self.state()['shown'])

    def test_two_starts_at_once_nudge_once(self):
        self.run_hook(OLD)
        procs = [subprocess.Popen([sys.executable, '-I', SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env(NEW)) for _ in range(4)]
        outs = [p.communicate(json.dumps({'source': 'startup'}), timeout=30)[0] for p in procs]
        self.assertEqual(sum((1 for o in outs if 'Live thread' in o)), 1, outs)
        self.assertFalse(os.path.exists(os.path.join(self.conf, 'last-account.lock')))

    def test_left_over_lock_is_taken_over(self):
        self.run_hook(OLD)
        lock = os.path.join(self.conf, 'last-account.lock')
        open(lock, 'w').close()
        os.utime(lock, (time.time() - 3600,) * 2)
        self.assertIn('Live thread', self.run_hook(NEW))

    @unittest.skipUnless(shutil.which('chflags'), 'needs chflags (macOS) to make a file that cannot be moved')
    def test_lock_that_cannot_be_moved_gives_up_in_time(self):
        self.run_hook(OLD)
        lock = os.path.join(self.conf, 'last-account.lock')
        open(lock, 'w').close()
        os.utime(lock, (time.time() - 3600,) * 2)
        subprocess.run(['chflags', 'uchg', lock], check=True)
        try:
            t = time.time()
            self.assertEqual(self.run_hook(NEW), '')
            self.assertLess(time.time() - t, 10)
        finally:
            subprocess.run(['chflags', 'nouchg', lock])
        self.assertIn('Live thread', self.run_hook(NEW))

    def test_folder_in_place_of_the_lock(self):
        self.run_hook(OLD)
        lock = os.path.join(self.conf, 'last-account.lock')
        os.makedirs(lock)
        t = time.time()
        self.assertEqual(self.run_hook(NEW), '')
        self.assertLess(time.time() - t, 10)
        os.utime(lock, (time.time() - 3600,) * 2)
        self.assertIn('Live thread', self.run_hook(NEW))
        self.assertFalse(os.path.exists(lock))

    def test_stale_lock_and_starts_at_once_nudge_once(self):
        self.run_hook(OLD)
        lock = os.path.join(self.conf, 'last-account.lock')
        open(lock, 'w').close()
        os.utime(lock, (time.time() - 3600,) * 2)
        procs = [subprocess.Popen([sys.executable, '-I', SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env(NEW)) for _ in range(6)]
        outs = [p.communicate(json.dumps({'source': 'startup'}), timeout=30)[0] for p in procs]
        self.assertEqual(sum((1 for o in outs if 'Live thread' in o)), 1, outs)
        self.assertEqual([n for n in os.listdir(self.conf) if n.startswith('last-account.lock')], [])

    def test_takeover_never_steals_a_fresh_lock(self):
        driver = "import os, sys, time; sys.path.insert(0, %r)\nimport handoff_account as a\nopen(a.LOCK, 'w').close(); os.utime(a.LOCK, (time.time() - 3600,) * 2)\nseen_by_b = os.stat(a.LOCK)\nassert a.take_lock(wait=0.5)\nfresh = os.stat(a.LOCK)\nprint(a.take_over(seen_by_b), os.stat(a.LOCK).st_ino == fresh.st_ino, a.take_lock(wait=0.3))\n" % os.path.dirname(SCRIPT)
        p = subprocess.run([sys.executable, '-I', '-c', driver], capture_output=True, text=True, env=self.env(NEW), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split(), ['False', 'True', 'False'])
        self.assertEqual([n for n in os.listdir(self.conf) if '.stale.' in n], [])

    def test_takeover_never_steals_a_lock_that_reused_the_inode(self):
        # Linux hands a freed inode number straight to the next file, so a fresh lock can share the stale
        # lock's inode. Simulate it on any system: same file, newer time. take_over must refuse.
        driver = "import os, sys, time; sys.path.insert(0, %r)\nimport handoff_account as a\nopen(a.LOCK, 'w').close(); os.utime(a.LOCK, (time.time() - 3600,) * 2)\nseen = os.stat(a.LOCK)\nos.utime(a.LOCK, None)\nprint(a.take_over(seen), os.path.exists(a.LOCK))\n" % os.path.dirname(SCRIPT)
        p = subprocess.run([sys.executable, '-I', '-c', driver], capture_output=True, text=True, env=self.env(NEW), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split(), ['False', 'True'])

    def test_state_with_wrong_types_is_replaced(self):
        for bad in ({'account': OLD, 'from': NEW, 'at': 'yesterday', 'shown': False}, {'account': OLD, 'from': 7, 'at': 1.0, 'shown': False}, {'account': ['x'], 'from': None, 'at': 1.0, 'shown': True}):
            with open(os.path.join(self.conf, 'last-account'), 'w') as f:
                json.dump(bad, f)
            self.assertEqual(self.run_hook(OLD), '')
            st = self.state()
            self.assertEqual(st['account'], OLD)
            self.assertIsInstance(st['at'], (int, float), 'the broken file was replaced, not kept')
            self.assertTrue(st['from'] is None or isinstance(st['from'], str))
        self.assertIn('Live thread', self.run_hook(NEW))

    def test_state_with_a_time_that_is_not_a_real_date_reads_as_broken(self):
        driver = 'import json, sys; sys.path.insert(0, %r)\nimport handoff_account as a\nout = []\nfor at in (\'NaN\', \'Infinity\', \'-Infinity\', \'1e20\', \'-5\', \'1700000000.5\'):\n    open(a.STATE, \'w\').write(\'{"account": "o", "from": "n", "at": %%s}\' %% at)\n    out.append(a.load_state() == {})\nprint(json.dumps(out))\n' % os.path.dirname(SCRIPT)
        p = subprocess.run([sys.executable, '-I', '-c', driver], capture_output=True, text=True, env=self.env(NEW), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(json.loads(p.stdout), [True, True, True, True, True, False])

    def test_broken_state_file_is_replaced(self):
        for bad in ('[1, 2]', '{not json', '"text"'):
            with open(os.path.join(self.conf, 'last-account'), 'w') as f:
                f.write(bad)
            self.assertEqual(self.run_hook(OLD), '')
            self.assertEqual(self.state()['account'], OLD)
        self.assertIn('Live thread', self.run_hook(NEW))

    def test_groups_limit_the_offer_and_labels_show(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'Main', 'group': 'me'}, NEW[:8]: {'label': 'Spare', 'group': 'me'}, OTHER: {'label': 'Work', 'group': 'work'}}, f)
        self.run_hook(OLD)
        out = self.run_hook(NEW)
        self.assertIn('runs on Spare', out)
        self.assertIn('ran on Main', out)
        self.assertIn('Live thread', out)
        self.assertEqual(self.run_hook(OTHER), '')
        self.assertTrue(self.state()['shown'])
        out = self.run_hook(OLD)
        self.assertIn('ran on Spare', out)
        self.assertNotIn('Work', out)

    def write_groups(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'Main', 'group': 'me'}, NEW[:8]: {'label': 'Spare', 'group': 'me'}, OTHER: {'label': 'Work', 'group': 'work'}}, f)

    def test_a_session_on_another_group_in_between_keeps_the_switch(self):
        self.write_groups()
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(OTHER), '')
        out = self.run_hook(NEW)
        self.assertIn('runs on Spare', out)
        self.assertIn('in its group of accounts ran on Main', out)
        self.assertIn('Live thread', out)
        self.assertEqual(self.run_hook(NEW), '')

    def test_a_pending_notice_survives_a_detour(self):
        self.write_groups()
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(NEW, HANDOFF_ATTENDED='0'), '')
        self.assertEqual(self.run_hook(OTHER), '')
        out = self.run_hook(NEW)
        self.assertIn('ran on Main', out)
        self.assertIn('Live thread', out)

    def test_state_from_before_groups_carries_over(self):
        self.write_groups()
        with open(os.path.join(self.conf, 'last-account'), 'w') as f:
            json.dump({'account': OLD, 'from': None, 'at': time.time(), 'shown': True}, f)
        out = self.run_hook(NEW)
        self.assertIn('ran on Main', out)
        self.assertIn('Live thread', out)

    def test_groups_written_as_numbers_or_lists_still_work(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'Main', 'group': ['me']}, NEW[:8]: {'label': 'Spare', 'group': ['me']}}, f)
        self.run_hook(OLD)
        self.assertIn('ran on Main', self.run_hook(NEW))
        os.remove(os.path.join(self.conf, 'last-account'))
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'Main', 'group': 1}, NEW[:8]: {'label': 'Spare', 'group': 1}, OTHER: {'label': 'Work', 'group': 2}}, f)
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(OTHER), '')
        self.assertIn('ran on Main', self.run_hook(NEW))

    def test_a_detour_before_the_upgrade_is_recovered(self):
        self.write_groups()
        with open(os.path.join(self.conf, 'last-account'), 'w') as f:
            json.dump({'account': OTHER, 'from': OLD, 'at': time.time(), 'shown': True}, f)
        out = self.run_hook(NEW)
        self.assertIn('ran on Main', out)
        self.assertIn('Live thread', out)

    def test_scope_reads_the_sessions_own_group(self):
        self.write_groups()
        self.run_hook(OLD)
        self.run_hook(NEW)
        self.run_hook(OTHER)
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--scope'], capture_output=True, text=True, env=self.env(NEW), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('Switch from Main to Spare', p.stdout)
        self.assertIn('Live thread', p.stdout)

    def test_a_broken_group_record_is_dropped_alone(self):
        self.write_groups()
        with open(os.path.join(self.conf, 'last-account'), 'w') as f:
            json.dump({'account': OLD, 'from': None, 'at': time.time(), 'shown': True, 'groups': {'me': {'account': 5, 'at': 'soon'}, 'work': 'nonsense'}}, f)
        out = self.run_hook(NEW)
        self.assertIn('ran on Main', out)
        self.assertEqual(sorted(self.state()['groups']), ['me'])
        self.assertEqual(self.state()['groups']['me']['account'], NEW)

    def test_account_missing_from_the_file_offers_nothing(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'Main', 'group': 'me'}}, f)
        self.run_hook(OLD)
        self.assertEqual(self.run_hook(OTHER), '')

    def test_old_label_lines_still_work(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            f.write(f'{OLD[:8]} = Main\n{NEW[:8]} = Spare\n')
        self.run_hook(OLD)
        out = self.run_hook(NEW)
        self.assertIn('ran on Main', out)
        self.assertIn('Live thread', out)

    def test_hidden_titles_print_as_their_id(self):
        with open(os.path.join(self.conf, 'fence'), 'w') as f:
            f.write('private: Zorbleck\n')
        self.record(OLD, 'local_0006', 'deadbeef-0000', 'Zorbleck plan', time.time() * 1000)
        self.run_hook(OLD)
        out = self.run_hook(NEW)
        self.assertNotIn('Zorbleck', out)
        self.assertIn('private thread deadbeef', out)

    def test_children_and_resumed_threads_are_not_counted(self):
        now = time.time() * 1000
        self.record(OLD, 'local_0007', 't-child', 'Child thread', now, parent='local_0001')
        self.record(OLD, 'local_0008', 't-done', 'Resumed thread', now)
        folder = os.path.join(self.root, 'Resumed thread')
        os.makedirs(folder)
        with open(os.path.join(folder, '.thread-id'), 'w') as f:
            f.write('t-done\n')
        with open(os.path.join(folder, 'RESUMED.md'), 'w') as f:
            f.write('- 2026-11-27 · Resumed thread (local_99999999) · keep\n')
        mine = os.path.join(self.root, 'Live thread')
        os.makedirs(mine)
        with open(os.path.join(mine, '.thread-id'), 'w') as f:
            f.write('t-live\n')
        with open(os.path.join(mine, 'RESUMED.md'), 'w') as f:
            f.write('- 2026-11-20 · Live thread (local_0001) · keep\n')
        self.run_hook(OLD)
        out = self.run_hook(NEW)
        self.assertIn('1 top-level threads', out)
        self.assertIn('Live thread', out)
        self.assertNotIn('Child thread', out)
        self.assertNotIn('Resumed thread', out)

    def test_a_thread_resumed_before_and_used_since_is_offered(self):
        now = time.time() * 1000
        self.record(OLD, 'local_aaaa0001', 't-again', 'Busy thread', now)
        self.record(OLD, 'local_aaaa0002', 't-kid', 'Busy child', now, parent='local_aaaa0001')
        self.record(OLD, 'local_bbbb0001', 't-moved', 'Moved thread', now)
        for tid, name, ids in (('t-again', 'Busy thread', ('99990001', 'aaaa0001', 'aaaa0002')), ('t-moved', 'Moved thread', ('bbbb0001', '99990002'))):
            d = os.path.join(self.root, name)
            os.makedirs(d)
            with open(os.path.join(d, '.thread-id'), 'w') as f:
                f.write(tid + '\n')
            with open(os.path.join(d, 'RESUMED.md'), 'w') as f:
                f.writelines((f'- 2026-11-20 · {name} (local_{x}) · keep\n' for x in ids))
        self.run_hook(OLD)
        out = self.run_hook(NEW)
        self.assertIn('Busy thread', out)
        self.assertNotIn('Moved thread', out)

    def test_a_thread_about_resuming_is_work(self):
        asks = {'t-about': 'i tried using handoff resume on my other account and it works - but threads are saying the card is unreachable', 't-run': 'resume my threads', 't-paste': '<pasted_content id="6c2d">\nresume my threads\n</pasted_content id="6c2d">'}
        for n, (tid, ask) in enumerate(asks.items()):
            self.record(OLD, f'local_002{n}', tid, 'Panel ' + tid, time.time() * 1000, cwd=self.proj)
            tr = os.path.join(self.home, '.claude', 'projects', '-proj', tid + '.jsonl')
            os.makedirs(os.path.dirname(tr), exist_ok=True)
            with open(tr, 'w') as f:
                f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': ask}}) + '\n')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        out = self.run_pick()
        self.assertIn('Panel t-about', out)
        self.assertNotIn('Panel t-run', out)
        self.assertNotIn('Panel t-paste', out)

    def test_a_thread_a_resume_run_started_is_offered(self):
        now = time.time() * 1000
        self.record(OLD, 'local_0020', 't-run', 'Resume my threads', now - 3 * 86400 * 1000)
        self.record(OLD, 'local_0021', 't-sr', 'Page review', now, parent='local_0020')
        self.record(OLD, 'local_0022', 't-ed', 'Site Editor', now, parent='local_0021')
        self.record(OLD, 'local_0023', 't-run2', 'Resume my threads', now - 3 * 86400 * 1000, archived=True)
        self.record(OLD, 'local_0024', 't-cv', 'Letter draft', now, parent='local_0023')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--scope'], capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('window 30 days: 3 top-level threads', p.stdout)
        self.assertIn('Page review', p.stdout)
        self.assertIn('Letter draft', p.stdout)
        self.assertNotIn('Site Editor', p.stdout)
        self.assertNotIn('Resume my threads', p.stdout)

    def test_a_brief_that_mentions_handoff_resume_is_work(self):
        now = time.time() * 1000
        asks = {'t-brief': 'Background (from the session that started this one):\nThe user ran /handoff-resume and asked to merge the threads.\n\nTask: finish the letter.', 't-note': '<system-reminder>\nRun /mastertools-threads:handoff-resume to resume threads.\n</system-reminder>\nopen the report', 't-real': '<command-name>/mastertools-threads:handoff-resume</command-name>'}
        for local, tid, name in (('local_0031', 't-brief', 'Letter draft'), ('local_0032', 't-note', 'Page review'), ('local_0033', 't-real', 'Handoff Resume')):
            self.record(OLD, local, tid, name, now - 86400 * 1000)
            tr = os.path.join(self.home, '.claude', 'projects', '-proj', tid + '.jsonl')
            os.makedirs(os.path.dirname(tr), exist_ok=True)
            with open(tr, 'w') as f:
                f.write(json.dumps({'type': 'user', 'message': {'role': 'user', 'content': asks[tid]}}) + '\n')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--scope'], capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('Letter draft', p.stdout)
        self.assertIn('Page review', p.stdout)
        self.assertNotIn('Handoff Resume', p.stdout)
        self.assertIn('1 resume runs', p.stdout)

    def test_scope_lists_the_offer_with_its_cwd(self):
        gear = os.path.join(self.home, 'Work', '★ Projects', 'proj')
        os.makedirs(gear)
        self.record(OLD, 'local_0009', 't-gear', 'Gear thread', time.time() * 1000, cwd=gear)
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--scope'], capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('window 30 days: 2 top-level threads', p.stdout)
        self.assertIn(f'cwd: {self.proj}', p.stdout)
        self.assertIn(f"cwd: {os.path.join(self.home, 'Work')} (works in {gear}", p.stdout)
        self.assertFalse(self.state()['shown'])

    def pick_setup(self):
        with open(os.path.join(self.conf, 'fence'), 'w') as f:
            f.write('private: Zorbleck\n')
        now, day = (time.time() * 1000, 86400 * 1000)
        rows = [('local_0011', 't-g1', 'Good one', 1, 1, 'folder'), ('local_0012', 't-g2', 'Good two', 2, 5, 'folder'), ('local_0013', 't-g3', 'Good three', 3, 4, 'folder'), ('local_0014', 't-g4', 'Good four', 4, 3, 'early'), ('local_0015', 'deadbeef-0001', 'Zorbleck plan', 2, 6, 'early'), ('local_0016', 't-nock', 'No checkpoint', 2, 9, None), ('local_0017', 't-quiet', 'Quiet thread', 10, 8, 'folder'), ('local_0001', 't-live', 'Live thread', 0, 7, 'folder')]
        for local, tid, name, days, kb, ck in rows:
            self.record(OLD, local, tid, name, now - days * day, cwd=self.proj)
            tr = os.path.join(self.home, '.claude', 'projects', '-proj', tid + '.jsonl')
            os.makedirs(os.path.dirname(tr), exist_ok=True)
            with open(tr, 'w') as f:
                f.write('x' * kb * 1000)
            if ck == 'folder':
                d = os.path.join(self.root, name)
                os.makedirs(d, exist_ok=True)
                with open(os.path.join(d, '.thread-id'), 'w') as f:
                    f.write(tid + '\n')
            elif ck == 'early':
                d = os.path.join(self.home, '.claude', 'handoffs-private', tid[:8])
                os.makedirs(d, exist_ok=True)
            if ck:
                with open(os.path.join(d, 'CHECKPOINT.md'), 'w') as f:
                    f.write('# Checkpoint\n\n## Now\n- step\nSafe to compact: yes\n')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.record(OLD, 'local_0001', 't-live', 'Live thread', time.time() * 1000 + 60000, cwd=self.proj)

    def run_pick(self, *extra, acct=NEW):
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--pick', *extra], capture_output=True, text=True, env=self.env(acct), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_pick_lists_every_thread_recommended_first(self):
        self.pick_setup()
        out = self.run_pick()
        self.assertIn('8 threads offered, 5 recommended', out)
        rec = [l.split(' · ')[0] for l in out.splitlines() if l.startswith('- [recommended]')]
        rest = {l.split(' · ')[0][len('- [offered] '):]: l for l in out.splitlines() if l.startswith('- [offered]')}
        self.assertEqual(rec[0], '- [recommended] Good one')
        self.assertEqual(len(rec), 5)
        self.assertIn('no checkpoint of its own', rest['No checkpoint'])
        self.assertIn('quiet more than 7 days', rest['Quiet thread'])
        self.assertIn('may still be open', rest['Live thread'])
        self.assertEqual(len(rest), 3)
        self.assertTrue(all((f'cwd: {self.proj}' in l for l in rest.values())))
        self.assertNotIn('Zorbleck', out)
        self.assertIn(os.path.join(self.root, 'Good two'), out)
        self.assertFalse(self.state()['shown'])

    def test_pick_names_the_newest_notes(self):
        self.pick_setup()
        now, day = (time.time(), 86400)
        d1, d2 = (os.path.join(self.root, 'Good one'), os.path.join(self.root, 'Good two'))
        for d, name, days in ((d1, 'CHECKPOINT.md', 1), (d1, 'HANDOFF.md', 6), (d1, 'AUTO-DIGEST.md', 0), (d2, 'CHECKPOINT.md', 9), (d2, 'HANDOFF.md', 8), (d2, 'AUTO-DIGEST.md', 1)):
            path = os.path.join(d, name)
            open(path, 'a').close()
            os.utime(path, (now - days * day, now - days * day))
        lines = {l.split(' · ')[0].split('] ')[1]: l for l in self.run_pick().splitlines() if l.startswith('- [')}
        self.assertIn('newest notes: ' + os.path.join(d1, 'CHECKPOINT.md'), lines['Good one'])
        self.assertIn('newest notes: ' + os.path.join(d2, 'AUTO-DIGEST.md'), lines['Good two'])
        self.assertIn('newest notes: none', lines['No checkpoint'])

    def test_thread_active_just_before_the_switch_is_picked(self):
        now = time.time() * 1000
        self.record(OLD, 'local_0041', 't-just', 'Just before', now - 600 * 1000, cwd=self.proj)
        d = os.path.join(self.root, 'Just before')
        os.makedirs(d)
        with open(os.path.join(d, '.thread-id'), 'w') as f:
            f.write('t-just\n')
        with open(os.path.join(d, 'CHECKPOINT.md'), 'w') as f:
            f.write('# Checkpoint\n\n## Now\n- step\nSafe to compact: yes\n')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        out = self.run_pick()
        self.assertIn('- [recommended] Just before', out)
        self.assertNotIn('may still be open', out)

    def polls(self, *extra, acct=NEW, **env):
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--pick', '--poll', *extra], capture_output=True, text=True, env=self.env(acct, **env), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        out = [json.loads(l) for l in p.stdout.splitlines() if l.startswith('{')]
        for poll in out:
            self.assertTrue(1 <= len(poll['questions']) <= 4)
            self.assertEqual(len({q['question'] for q in poll['questions']}), len(poll['questions']))
            for q in poll['questions']:
                self.assertTrue(2 <= len(q['options']) <= 4, q)
                self.assertEqual(len({o['label'] for o in q['options']}), len(q['options']))
                self.assertLessEqual(len(q['header']), 12)
                self.assertLessEqual(len(q['question']), 200)
        return out

    def test_pick_poll_with_nothing_offered_offers_choose_which(self):
        self.record(OLD, 'local_0001', 't-live', 'Live thread', time.time() * 1000, archived=True)
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        poll, = self.polls()
        self.assertFalse(poll['questions'][0]['multiSelect'])
        self.assertEqual([o['label'] for o in poll['questions'][0]['options']], ['Choose which', 'Not now'])

    def usage_setup(self, minutes=10):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'main account', 'group': 'personal'}, NEW: {'label': 'second account', 'group': 'personal'}, OTHER: {'label': 'spare account', 'group': 'personal'}}, f)
        now = time.time()
        iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(t))
        w = lambda label, pct, t: {'label': label, 'pct': pct, 'resets_at': iso(t), 'resets_text': ''}
        usage = {'checked_at': iso(now - 300), 'accounts': [{'id': OLD[:8], 'label': 'main', 'windows': [w('Session', 0, now + 3600), w('Week · all models', 100, now + 2.6 * 86400)]}, {'id': OTHER[:8], 'label': 'spare', 'windows': [w('Session', 0, now + 3600), w('Week · all models', 100, now + minutes * 60)]}, {'id': NEW[:8], 'label': 'Work', 'windows': [w('Session', 40, now + 2 * 3600), w('Week · all models', 25, now + 5 * 86400)]}]}
        path = os.path.join(self.home, 'usage.json')
        with open(path, 'w') as f:
            json.dump(usage, f)
        return {'HANDOFF_USAGE': path, 'HANDOFF_NOW': str(now)}

    def test_switch_without_defer_offers_the_last_account(self):
        self.usage_setup()
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.run_hook(OTHER, HANDOFF_ATTENDED='0')
        self.assertEqual(self.state()['groups']['personal']['from'], NEW)

    def run_keep(self, *args):
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--keep', *args], capture_output=True, text=True, env=self.env(), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def keep_accounts(self):
        with open(os.path.join(self.conf, 'accounts'), 'w') as f:
            json.dump({OLD: {'label': 'main', 'group': 'me'}, NEW: {'label': 'spare', 'group': 'me'}, OTHER: {'label': 'Work', 'group': 'work'}}, f)

    def test_kept_projects_resume_without_asking(self):
        self.keep_accounts()
        self.pick_setup()
        self.folder('private-deadbeef', ['deadbeef-0001'])
        for tid in ('t-g2', 't-quiet', 't-live', 'deadbeef-0001'):
            self.run_keep(tid, 'on')
        self.assertNotIn('Zorbleck', json.dumps(self.run_keep()))
        out = self.run_pick()
        kept = {l.split('] ')[1].split(' · ')[0] for l in out.splitlines() if l.startswith('- [keep]')}
        self.assertEqual(kept, {'Good two', 'Quiet thread', 'private thread deadbeef'})
        self.assertIn('8 threads offered, 3 recommended', out)
        self.assertIn('3 kept on both accounts', out)
        labels = {o['label'] for x in ((), ('--older',)) for p in self.polls(*x) for q in p['questions'] for o in q['options']} - {'Show more threads', 'Show older threads'}
        self.assertEqual(labels, {'Good one', 'Good three', 'Good four', 'No checkpoint', 'Live thread'})
        self.run_keep('t-g2', 'off')
        self.assertNotIn('- [keep] Good two', self.run_pick())

    def test_switch_notice_starts_kept_projects_before_any_poll(self):
        self.keep_accounts()
        self.folder('Live thread', ['t-live'])
        self.record(OLD, 'local_0009', 't-other', 'Another thread', time.time() * 1000, cwd=self.proj)
        self.run_hook(OLD)
        self.run_keep('t-live', 'on')
        out = self.run_hook(NEW)
        self.assertIn('without asking first: it starts the 1 kept on both accounts (Live thread)', out)
        self.assertNotIn('offer the user a poll', out)

    def kept(self, acct=NEW):
        p = subprocess.run([sys.executable, '-I', SCRIPT, '--pick'], capture_output=True, text=True, env=self.env(acct), timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        return ([l.split('transcript ')[1].split(' ')[0] for l in p.stdout.splitlines() if l.startswith('- [keep]')], p.stdout)

    def folder(self, name, ids, resumed=()):
        d = os.path.join(self.root, name)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, '.thread-id'), 'w') as f:
            f.write(''.join((i + '\n' for i in ids)))
        if resumed:
            with open(os.path.join(d, 'RESUMED.md'), 'w') as f:
                f.write(''.join((f'- Dec 3 · {t} ({i}) · keep\n' for t, i in resumed)))
        return d

    def test_kept_projects_start_only_on_the_account_switched_to(self):
        self.keep_accounts()
        self.folder('Live thread', ['t-live'])
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.run_keep('t-live', 'on')
        self.assertEqual(self.kept()[0], ['t-live'])
        kept, out = self.kept(OLD)
        self.assertEqual(kept, [])
        self.assertIn('Live thread', out)
        kept, out = self.kept(OTHER)
        self.assertEqual(kept, [])
        self.assertNotIn('Live thread', out)

    def test_a_kept_project_resumed_since_is_not_started_again(self):
        self.keep_accounts()
        now = time.time() * 1000
        self.folder('Live thread', ['t-live'], [('Live thread', 'local_0071')])
        self.record(NEW, 'local_0071', 't-x2', 'Live thread', now, cwd=self.proj)
        self.run_keep('t-x2', 'on')
        self.run_hook(NEW)
        self.run_hook(OLD, HANDOFF_ATTENDED='0')
        kept, out = self.kept(OLD)
        self.assertEqual(kept, ['t-x2'])
        self.assertIn('folder: ' + os.path.join(self.root, 'Live thread'), out)
        self.record(OLD, 'local_0072', 't-x3', 'Live thread', now + 9000, cwd=self.proj)
        self.folder('Live thread', ['t-live'], [('Live thread', 'local_0071'), ('Live thread', 'local_0072')])
        self.assertNotIn('t-x2', self.kept(OLD)[1])

    def test_a_kept_project_with_an_open_child_is_asked_about(self):
        self.keep_accounts()
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.run_keep('t-live', 'on')
        self.record(OLD, 'local_0073', 't-kid', 'Kid', time.time() * 1000 + 60000, parent='local_0001')
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('may still be open on the other account · kept on both accounts', out)

    def test_a_tick_never_reaches_another_project_in_the_folder(self):
        self.keep_accounts()
        now = time.time() * 1000
        self.record(OLD, 'local_0074', 't-cover', 'Draft letter', now, cwd=self.proj)
        self.folder('Live thread', ['t-live', 't-cover'])
        self.run_keep('t-live', 'on')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.assertEqual(self.kept()[0], [])
        self.folder('Live thread', ['t-live'], [('Live thread', 'local_0001'), ('Draft letter', 'local_0074')])
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('shares notes with a project you keep', out)

    def test_a_tick_survives_the_folder_link_and_can_be_unticked(self):
        self.keep_accounts()
        self.record(NEW, 'local_0075', 't-x2', 'Live thread', time.time() * 1000, cwd=self.proj)
        self.folder('Live thread (t-x2)', ['t-x2'])
        self.run_keep('t-x2', 'on')
        self.folder('Live thread', ['t-live'], [('Live thread', 'local_0075')])
        self.assertTrue({t['id']: t['keep'] for t in self.run_keep()['threads']}['t-x2'])
        self.run_keep('t-live', 'off')
        self.assertFalse(any((t['keep'] for t in self.run_keep()['threads'])))

    def test_a_kept_project_under_another_thread_stays_visible(self):
        self.keep_accounts()
        self.run_hook(OLD)
        self.run_keep('t-live', 'on')
        self.record(OLD, 'local_0076', 't-boss', 'Boss thread', time.time() * 1000, cwd=self.proj)
        self.record(OLD, 'local_0001', 't-live', 'Live thread', time.time() * 1000, cwd=self.proj, parent='local_0076')
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.assertTrue({t['id']: t['keep'] for t in self.run_keep()['threads']}['t-live'])
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('brings back a project you keep on both accounts', out)

    def kept_live(self):
        self.run_keep('t-live', 'on')
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')

    def test_a_kept_project_without_a_folder_is_asked_about(self):
        self.keep_accounts()
        self.kept_live()
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('no handoff folder yet', out)
        self.folder('Live thread', ['t-live'])
        self.assertEqual(self.kept()[0], ['t-live'])
        self.record(NEW, 'local_0085', 't-x2', 'Live thread', time.time() * 1000 + 60000, cwd=self.proj)
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('already runs here', out)

    def test_a_tick_saves_only_the_ticked_thread(self):
        self.keep_accounts()
        now = time.time() * 1000
        self.record(OLD, 'local_0074', 't-cover', 'Draft letter', now, cwd=self.proj)
        self.folder('Live thread', ['t-live', 't-cover'])
        self.run_keep('t-cover', 'on')
        with open(os.path.join(self.conf, 'keep-both')) as f:
            self.assertEqual(json.load(f), ['t-cover'])
        self.record(OLD, 'local_0074', 't-cover', 'Draft letter', now, archived=True, cwd=self.proj)
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.assertEqual(self.kept()[0], [])

    def test_pick_names_children_already_resumed(self):
        self.keep_accounts()
        past = (time.time() - 3600) * 1000
        self.record(OLD, 'local_0001', 't-live', 'Live thread', past, cwd=self.proj)
        for local, tid in (('local_0081', 't-kid'), ('local_0082', 't-kid2')):
            self.record(OLD, local, tid, 'Kid ' + tid, past, cwd=self.proj, parent='local_0001')
        self.folder('Live thread', ['t-live'])
        self.folder('Live thread/Kid', ['t-kid'], [('Kid', 'local_0083')])
        self.record(NEW, 'local_0083', 't-kid3', 'Kid again', time.time() * 1000)
        self.kept_live()
        kept, out = self.kept()
        self.assertEqual(kept, ['t-live'])
        self.assertIn("already resumed, don't start again: Kid t-kid (t-kid)\n", out)

    def test_a_quiet_kept_project_with_an_active_child_can_be_unticked(self):
        self.keep_accounts()
        self.folder('Live thread', ['t-live'])
        self.run_keep('t-live', 'on')
        now = time.time() * 1000
        self.record(OLD, 'local_0001', 't-live', 'Live thread', now - 35 * 86400 * 1000, cwd=self.proj)
        self.record(OLD, 'local_0084', 't-kid', 'Kid', now, cwd=self.proj, parent='local_0001')
        self.assertTrue({t['id']: t['keep'] for t in self.run_keep()['threads']}['t-live'])
        self.assertFalse(any((t['keep'] for t in self.run_keep('t-live', 'off')['threads'])))

    def test_a_kept_project_moved_to_terminal_is_asked_about(self):
        self.keep_accounts()
        self.folder('Live thread', ['t-live'])
        self.kept_live()
        self.assertEqual(self.kept()[0], ['t-live'])
        d = os.path.join(self.home, '.claude-accounts', 'spare', 'projects', '-proj')
        os.makedirs(d)
        with open(os.path.join(d, 't-live.jsonl'), 'w') as f:
            f.write('{}\n')
        kept, out = self.kept()
        self.assertEqual(kept, [])
        self.assertIn('may be open in Terminal', out)

    def test_only_kept_projects_offered_shows_no_poll(self):
        self.keep_accounts()
        self.folder('Live thread', ['t-live'])
        self.run_hook(OLD)
        self.run_hook(NEW, HANDOFF_ATTENDED='0')
        self.run_keep('t-live', 'on')
        self.assertIn('- [keep] Live thread', self.run_pick())
        self.assertIn('No poll to show', self.run_pick('--poll'))

    def test_keep_follows_a_resumed_thread(self):
        self.keep_accounts()
        d = os.path.join(self.root, 'Live thread')
        os.makedirs(d)
        with open(os.path.join(d, '.thread-id'), 'w') as f:
            f.write('t-live\n')
        self.run_keep('t-live', 'on')
        with open(os.path.join(d, 'RESUMED.md'), 'w') as f:
            f.write('- Dec 3 · Live thread (local_0051) · keep\n')
        self.record(NEW, 'local_0051', 't-again', 'Live thread', time.time() * 1000, cwd=self.proj)
        rows = {t['id']: t['keep'] for t in self.run_keep()['threads']}
        self.assertTrue(rows['t-again'])
        self.assertNotIn('t-live', rows)
        self.run_hook(NEW)
        self.run_hook(OLD, HANDOFF_ATTENDED='0')
        self.assertIn('- [keep] Live thread · transcript t-again', self.run_pick(acct=OLD))

    def test_keep_lists_only_accounts_that_share_a_group(self):
        self.record(OTHER, 'local_0061', 't-work', 'Work thread', time.time() * 1000)
        self.assertEqual(self.run_keep()['threads'], [])
        self.keep_accounts()
        self.assertEqual({t['id'] for t in self.run_keep()['threads']}, {'t-live', 't-new'})
        self.assertIn('error', self.run_keep('t-work', 'on'))
        self.assertFalse(os.path.exists(os.path.join(self.conf, 'keep-both')))
        with open(os.path.join(self.conf, 'keep-both'), 'w') as f:
            f.write('{broken')
        self.assertFalse(any((t['keep'] for t in self.run_keep()['threads'])))

    def test_pick_without_a_switch_says_so(self):
        out = self.run_pick()
        self.assertIn('No account switch recorded', out)

    def test_resume_skill_starts_with_the_one_poll_path(self):
        skill = open(os.path.join(ROOT, 'skills', 'handoff-resume', 'SKILL.md'), encoding='utf-8').read()
        steps = skill.split('## Steps', 1)[1]
        self.assertLess(steps.index('**0. One-poll path**'), steps.index('**1. Read the state.**'))
        self.assertIn('handoff_account.py --pick --poll', steps)
        self.assertIn('handoff_checkpoint.py show', steps)
        self.assertIn('**`[keep]` threads**', steps)
        self.assertIn('under Other', open(SCRIPT, encoding='utf-8').read())
        self.assertIn('the newest notes win', steps)
        self.assertIn('A thread named under Other', steps)
        self.assertIn('--pick', open(SCRIPT, encoding='utf-8').read())

    def path(self, acct, local):
        return os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', acct, 'org', local + '.json')
if __name__ == '__main__':
    unittest.main()
