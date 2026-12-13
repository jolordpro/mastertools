"""Handoff scripts: secret redaction, the private fence tier, roll-up truth, live-check ownership,
online-only files, shell-made files, nested folders and the host stamp.

Every test runs on a fake HOME (with a fake desktop-app records folder) and a fake handoff folder in a temp dir.
Secrets are fake and built at run time, so no secret-shaped literal sits in this file.
Set HANDOFF_TEST_SCRIPTS to run the tests on another copy of the scripts.
Run from the plugin folder: python3 -I -m unittest discover -s tests -p 'test_handoff.py'
"""
import glob, json, os, shutil, signal, subprocess, sys, tempfile, time, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get('HANDOFF_TEST_SCRIPTS') or os.path.join(ROOT, 'skills', 'handoff', 'scripts')
FAKE_PW = 'Hunter2' + '-FAKE-pw9'
FAKE_SUMMARY_PW = 'Fake' + 'Summary-pw7'
FAKE_GH = 'ghp' + '_' + 'FAKE0123456789abcdefFAKE0123456789ab'
FAKE_SK = 'sk' + '-ant-' + 'FAKEfakeFAKEfake0123456789'
FAKE_SLACK = 'xox' + 'b-' + '1111-2222-FAKEfakeFAKE'
FAKE_AWS = 'AK' + 'IA' + 'FAKEFAKEFAKEFAKE'
FAKE_BEARER = 'FAKEbearer' + '0123456789abcdefXYZ'
FAKE_HEX = 'deadbeef' * 5
FAKE_KEY_BODY = 'MIIEFAKEkeyBODYfake' + '0123456789'
KEY_BLOCK = '-----BEGIN ' + 'RSA PRIVATE KEY-----\n' + FAKE_KEY_BODY + '\n-----END ' + 'RSA PRIVATE KEY-----'
FAKE_LISTED = 'MyDogsName' + '1987'
GATE = {'bold': 'BoldFake' + 'pw11', 'is_colon': 'IsColon' + 'Fake22', 'pass': 'PassFake' + '33x', 'api_space': 'ApiSpace' + 'Fake44', 'secret': 'SecretF' + 'ake55', 'short_key': 'sk' + '15charsFAKE1234', 'url': 'UrlFake' + 'pw66', 'mysql': 'MyFake' + 'pw77', 'flag_space': 'FlagSp' + 'Fake88', 'flag_eq': 'FlagEq' + 'Fake99', 'sshpass': 'SshFake' + 'pw10', 'curl': 'CurlFake' + 'pw12', 'jwt': 'eyJ' + 'hbGciOiJIUzI1NiJ9.eyJ' + 'zdWIiOiJmYWtlIn0.FAKEsigFAKEsig123', 'basic': 'QmFzaWNG' + 'YWtlOnB3MTM=', 'openssh': 'b3BlbnNzaC1' + 'rZXktdjEFAKEbody'}
GATE_TEXT = f"- **Password:** {GATE['bold']}\nthe password is: {GATE['is_colon']}\npass: {GATE['pass']}\napi key: {GATE['api_space']}\nsecret: {GATE['secret']}\nOPENAI_API_KEY={GATE['short_key']}\ngit clone https://user:{GATE['url']}@example.com/r.git\nmysql -u root -p{GATE['mysql']} db\ntool --password {GATE['flag_space']} --x\ntool --password={GATE['flag_eq']}\nsshpass -p {GATE['sshpass']} ssh host\ncurl -u user:{GATE['curl']} https://example.com\ntoken {GATE['jwt']}\nAuthorization: Basic {GATE['basic']}\n-----BEGIN " + 'OPENSSH PRIVATE KEY-----\n' + GATE['openssh'] + '\n\nafter the key\n'
ALL_FAKES = list(GATE.values()) + [FAKE_PW, FAKE_SUMMARY_PW, FAKE_GH, FAKE_SK, FAKE_SLACK, FAKE_AWS, FAKE_BEARER, FAKE_HEX, FAKE_KEY_BODY, FAKE_LISTED]
TID = '11111111-2222-3333-4444-555555555555'
TID2 = '66666666-7777-8888-9999-000000000000'

def write(p, text, mtime=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    if mtime:
        os.utime(p, (mtime, mtime))

def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()

def all_text(folder):
    out = []
    for d, _, files in os.walk(folder):
        for n in files:
            try:
                out.append((os.path.join(d, n), read(os.path.join(d, n))))
            except (OSError, UnicodeDecodeError):
                pass
    return out

def transcript_lines(ts='2026-11-04T10:00:00Z'):
    rows = [{'type': 'user', 'uuid': 'u1', 'timestamp': ts, 'message': {'content': f"the vault password: {FAKE_PW} and token {FAKE_GH}, slack {FAKE_SLACK}, aws {FAKE_AWS}\ncurl -H 'Authorization: Bearer {FAKE_BEARER}'\nsecret = {FAKE_HEX}\nmy dog {FAKE_LISTED}\n{KEY_BLOCK}"}}, {'type': 'user', 'uuid': 'u2', 'timestamp': ts, 'message': {'content': GATE_TEXT}}, {'type': 'assistant', 'uuid': 'a1', 'timestamp': ts, 'message': {'content': [{'type': 'tool_use', 'id': 't1', 'name': 'Bash', 'input': {'command': f"export ANTHROPIC_API_KEY={FAKE_SK}\ncat > /srv/proj/notes.md <<'EOF'\nhello\nEOF"}}, {'type': 'tool_use', 'id': 't2', 'name': 'Bash', 'input': {'command': 'echo hi | tee /srv/proj/log.txt'}}, {'type': 'tool_use', 'id': 't3', 'name': 'Bash', 'input': {'command': "echo '{}' > /srv/proj/b.json 2>/dev/null"}}, {'type': 'tool_use', 'id': 't4', 'name': 'Write', 'input': {'file_path': '/srv/proj/w.md', 'content': 'x'}}]}}, {'type': 'user', 'uuid': 's1', 'timestamp': ts, 'isCompactSummary': True, 'message': {'content': f'Summary. Password: {FAKE_SUMMARY_PW}. Next: ship.'}}]
    return '\n'.join((json.dumps(r) for r in rows)) + '\n'

class Base(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='handoff-test-')
        self.home = os.path.join(self.tmp, 'home')
        self.root = os.path.join(self.tmp, 'handoffs')
        os.makedirs(self.root)
        os.makedirs(os.path.join(self.home, '.config', 'handoff'))
        write(os.path.join(self.home, '.config', 'handoff', 'redact'), f'# my own words\n{FAKE_LISTED}\n')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def env(self):
        e = dict(os.environ, HOME=self.home, HANDOFF_DIR=self.root)
        return e

    def run_script(self, name, *args, timeout=120):
        return subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, name), *args], capture_output=True, text=True, env=self.env(), timeout=timeout)

    def record(self, tid, title, cwd='', local='local_aaaa1111', parent_local=None):
        d = {'cliSessionId': tid, 'sessionId': local, 'title': title, 'cwd': cwd, 'lastActivityAt': time.time() * 1000}
        if parent_local:
            d['spawnedFrom'] = {'sessionId': parent_local}
        write(os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', 'acct1234', 'org1', f'{local}.json'), json.dumps(d))

    def transcript(self, tid, text=None, mtime=None):
        p = os.path.join(self.home, '.claude', 'projects', 'proj', tid + '.jsonl')
        write(p, text if text is not None else transcript_lines(), mtime)
        return p

    def fence(self, *lines):
        write(os.path.join(self.home, '.config', 'handoff', 'fence'), '\n'.join(lines) + '\n')

    def resume(self, key=TID[:8]):
        return read(os.path.join(self.home, '.claude', 'handoffs-private', key, 'RESUME.md'))

    def assert_no_fakes(self, folder):
        for path, text in all_text(folder):
            for fake in ALL_FAKES:
                self.assertNotIn(fake, text, f'a fake secret reached {os.path.relpath(path, self.tmp)}')

class TestRedaction(Base):

    def test_extract_redacts(self):
        tr = self.transcript(TID)
        out = os.path.join(self.root, 'digest.md')
        r = self.run_script('handoff_extract.py', tr, '--out', out, '--summaries', '4')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assert_no_fakes(self.root)
        self.assertIn('[REDACTED]', read(out))
        for fake in ALL_FAKES:
            self.assertNotIn(fake, r.stdout)

    def test_auto_backup_redacts(self):
        proj = os.path.join(self.home, 'proj')
        os.makedirs(proj)
        self.record(TID, 'HOME: Plain thread', cwd=proj)
        self.transcript(TID)
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.stderr.strip(), '')
        digests = [p for p, _ in all_text(self.root) if os.path.basename(p).startswith('AUTO-DIGEST')]
        self.assertTrue(digests, 'auto-backup wrote no digest')
        self.assert_no_fakes(self.root)

    def test_rollup_redacts(self):
        f = os.path.join(self.root, 'T')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'SUMMARY.md'), f'# T\nStopped: x\nNext: y\nWaiting on you: none\nRed flags: 🔴 rotate the password: {FAKE_PW}\nFolder: {f}\n')
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        text = read(os.path.join(self.root, 'START-HERE.md'))
        self.assertIn('rotate the password', text)
        self.assertNotIn(FAKE_PW, text)

    def test_secret_check_script(self):
        f = os.path.join(self.root, 'T')
        write(os.path.join(f, 'AUTO-DIGEST.md'), f'line one\nnote: password={FAKE_PW}\n')
        write(os.path.join(f, 'HANDOFF.md'), 'clean\n')
        r = self.run_script('handoff_secrets.py', f)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('AUTO-DIGEST.md:2', r.stdout)
        self.assertNotIn(FAKE_PW, r.stdout)
        r = self.run_script('handoff_secrets.py', f, '--fix')
        r = self.run_script('handoff_secrets.py', f)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assert_no_fakes(self.root)

class TestRedactionWords(unittest.TestCase):

    def test_no_over_redaction(self):
        sys.path.insert(0, SCRIPTS)
        import handoff_common as h
        conf = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, conf, True)
        old_conf, h.CONFIG = (h.CONFIG, conf)
        self.addCleanup(setattr, h, 'CONFIG', old_conf)
        path = '/Us' + 'ers/x'
        for text in ('the password is wrong', 'pwd: ' + path, 'Password: in Keychain', 'pass: true'):
            self.assertEqual(h.redact(text), text)
        self.assertIn('after the key', h.redact(GATE_TEXT))

class TestFence(Base):

    def setUp(self):
        super().setUp()
        self.proj = os.path.join(self.home, 'quorvix-project')
        os.makedirs(self.proj)
        self.record(TID, 'HOME: Quorvix 2026', cwd=self.proj)
        self.transcript(TID)

    def test_private_tier(self):
        named = os.path.join(self.proj, 'handoff-notes')
        self.fence('# tiers', 'private: Quorvix', f'handoff_path: {self.proj} = {named}')
        self.run_script('handoff_auto.py', TID, '--force')
        names = [os.path.relpath(p, self.root) for p, _ in all_text(self.root)]
        self.assertFalse([n for n in names if 'AUTO-DIGEST' in n], names)
        self.assertIn(os.path.join('private-11111111', 'POINTER.md'), names)
        self.assertTrue(os.path.isfile(os.path.join(named, TID[:8], 'AUTO-DIGEST.md')), 'no private digest in the named folder')
        self.assertEqual(read(os.path.join(named, '.gitignore')), '*\n')
        self.assertFalse(os.path.exists(os.path.join(self.proj, '.handoff-private')))
        self.assert_no_fakes(self.proj)
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn('PRIVATE', r.stdout)
        self.assertIn('the folder a handoff_path line names', r.stdout)

    def test_private_warns_about_shared_files(self):
        write(os.path.join(self.home, '.config', 'handoff', 'fence'), 'private: Quorvix\n')
        old = os.path.join(self.root, 'HOME- Quorvix 2026')
        write(os.path.join(old, '.thread-id'), TID + '\n')
        write(os.path.join(old, 'SUMMARY.md'), '# old\n')
        write(os.path.join(old, 'AUTO-DIGEST.md'), '# old digest\n')
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertFalse(os.path.exists(old))
        old = os.path.join(self.root, 'private-11111111')
        self.assertTrue(os.path.isfile(os.path.join(old, 'SUMMARY.md')))
        self.assertTrue(os.path.isfile(os.path.join(old, 'AUTO-DIGEST.md')))
        self.assertIn('private thread has files in _HANDOFF', read(os.path.join(old, 'POINTER.md')))
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn('private thread has files in _HANDOFF: move them to', r.stdout)

    def test_plain_fence_still_strict(self):
        write(os.path.join(self.home, '.config', 'handoff', 'fence'), 'Quorvix\n')
        self.run_script('handoff_auto.py', TID, '--force')
        names = [os.path.basename(p) for p, _ in all_text(self.root)] + [os.path.basename(p) for p, _ in all_text(self.proj)]
        self.assertIn('POINTER.md', names)
        self.assertNotIn('AUTO-DIGEST.md', names)

class TestRollup(Base):

    def folder(self, name, tid, summary, mtime=None):
        f = os.path.join(self.root, name)
        write(os.path.join(f, '.thread-id'), tid + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n', mtime)
        write(os.path.join(f, 'SUMMARY.md'), summary, mtime)
        return f

    def page(self):
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        return read(os.path.join(self.root, 'START-HERE.md'))

    def start_here(self):
        return self.page().split('## Threads')[0]

    def test_one_line_red_flags(self):
        self.folder('T', TID, '# T\nNext: y\nRed flags: 🔴 push the branch 🔴 re-render shot 4\n')
        red = self.start_here()
        self.assertIn('push the branch', red)
        self.assertIn('re-render shot 4', red)
        self.assertEqual(red.count('🔴'), 2, red)

    def test_red_flags_none(self):
        self.folder('T', TID, '# T\nNext: y\nRed flags: none\n')
        self.assertIn('None found', self.start_here())

    def test_different_pids_never_merge(self):
        a, b = (subprocess.Popen(['sleep', '30']), subprocess.Popen(['sleep', '30']))
        try:
            self.folder('Alpha', TID, f'# Alpha\nNext: y\nRed flags: 🔴 dev server, pid {a.pid}, still running\n')
            self.folder('Beta', TID2, f'# Beta\nNext: y\nRed flags: 🔴 dev server, pid {b.pid}, still running\n')
            red = self.start_here()
        finally:
            for x in (a, b):
                x.kill()
                x.wait()
        self.assertIn(f'pid {a.pid}', red)
        self.assertIn(f'pid {b.pid}', red)

    def test_dead_pid_keeps_its_level(self):
        p = subprocess.Popen(['sleep', '30'])
        p.kill()
        p.wait()
        self.folder('T', TID, f'# T\nNext: y\nRed flags: 🔴 render pid {p.pid} died at frame 40; re-run frames 40-80 before delivery\n')
        red = self.start_here().split('Checked and gone')[0]
        line = next((l for l in red.splitlines() if f'pid {p.pid}' in l), '')
        self.assertIn('🔴', line)
        self.assertIn('(pid gone, checked', line)

    def test_resume_prompt_older_is_orange(self):
        old = time.time() - 3 * 86400
        f = self.folder('T', TID, '# T\nNext: y\nRed flags: none\n')
        write(os.path.join(f, 'RESUME-PROMPT.md'), 'resume\n', old)
        write(os.path.join(f, 'CHANGELOG.md'), '## 2026-11-01 10:00 · P · T · transcript 11111111\n- Red flags: none\n', time.time() - 86400)
        red = self.start_here()
        line = next((l for l in red.splitlines() if 'newer than RESUME-PROMPT.md' in l), '')
        self.assertIn('🟠', line)
        self.assertNotIn('🔴', line)

    def test_newest_changelog_wins(self):
        old = time.time() - 2 * 86400
        f = self.folder('T', TID, '# T\nNext: y\nRed flags: 🔴 old stale flag\n', mtime=old)
        stamp = time.strftime('%Y-%m-%d %H:%M')
        write(os.path.join(f, 'CHANGELOG.md'), f'## {stamp} · Personal · T · transcript {TID[:8]}\n- Changed: x\n- Red flags: 🔴 fresh flag from changelog\n')
        red = self.start_here()
        self.assertNotIn('old stale flag', red)
        self.assertIn('fresh flag from changelog', red)

    def test_unresumed(self):
        self.folder('Waiting', TID, '# W\nNext: y\nRed flags: none\n')
        f = self.folder('Done', TID2, '# D\nNext: y\nRed flags: none\n')
        write(os.path.join(f, 'RESUMED.md'), '- 2026-11-04 · Done (local_abcd1234) · keep\n')
        r = self.run_script('handoff_rollup.py', '--unresumed')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('- Waiting · handoff', r.stdout)
        self.assertNotIn('Done', r.stdout)

    def test_unresumed_lists_backups_and_pointers_with_their_kind(self):
        self.fence('Quorvix', 'private: Zorbleck')
        tid3, tid4, tid5 = ('33333333-0000-0000-0000-000000000003', '44444444-0000-0000-0000-000000000004', '55555555-0000-0000-0000-000000000005')
        a = os.path.join(self.root, 'Backup only')
        write(os.path.join(a, '.thread-id'), TID + '\n')
        write(os.path.join(a, 'AUTO-DIGEST-11111111.md'), '# Auto-backup\n')
        p = os.path.join(self.root, 'private-' + TID2[:8])
        write(os.path.join(p, '.thread-id'), TID2 + '\n')
        write(os.path.join(p, 'POINTER.md'), '# private thread ' + TID2[:8] + '\n\nPrivate thread: its full handoff stays in the local fallback folder.\n')
        q = os.path.join(self.root, 'Quorvix review')
        write(os.path.join(q, '.thread-id'), tid3 + '\n')
        write(os.path.join(q, 'AUTO-DIGEST.md'), '# Auto-backup\n')
        self.record(tid4, 'Zorbleck notes', local='local_dddd4444')
        z = os.path.join(self.root, 'Notes')
        write(os.path.join(z, '.thread-id'), tid4 + '\n')
        write(os.path.join(z, 'SUMMARY.md'), '# S\n')
        e = os.path.join(self.root, 'Empty')
        write(os.path.join(e, '.thread-id'), tid5 + '\n')
        r = self.run_script('handoff_rollup.py', '--unresumed')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('4 folders', r.stdout)
        self.assertIn('- Backup only · auto-backup only', r.stdout)
        self.assertIn(f'- private thread {TID2[:8]} · private pointer', r.stdout)
        self.assertIn(f'- private thread {tid3[:8]} · auto-backup only', r.stdout)
        self.assertIn(f'- private thread {tid4[:8]} · summary only', r.stdout)
        for word in ('Quorvix', 'Zorbleck', 'Notes', 'Empty'):
            self.assertNotIn(word, r.stdout)

    def test_worked_past_handoff(self):
        old = time.time() - 5 * 3600
        f = self.folder('T', TID, '# T\nNext: y\nRed flags: none\n', mtime=old)
        write(os.path.join(f, 'RESUME-PROMPT.md'), 'resume\n', old)
        self.transcript(TID)
        red = self.start_here()
        self.assertIn('worked past its handoff', red)
        write(os.path.join(f, 'CHANGELOG.md'), '## 2026-11-04 10:00 · P · T · transcript 11111111\n- Red flags: none\n')
        os.utime(os.path.join(self.home, '.claude', 'projects', 'proj', TID + '.jsonl'), (old, old))
        red = self.start_here()
        self.assertIn('CHANGELOG.md is newer than SUMMARY.md', red)

class TestTree(Base):

    def test_nested_folder_counts_as_child(self):
        self.record(TID, 'Money', local='local_parent01')
        parent = os.path.join(self.root, 'Money')
        write(os.path.join(parent, '.thread-id'), TID + '\n')
        write(os.path.join(parent, 'Other thread', '.thread-id'), TID2 + '\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('1 children', r.stdout)
        self.assertIn('Other thread', r.stdout)

    def test_other_host_warning(self):
        self.record(TID, 'Shared', local='local_parent01')
        f = os.path.join(self.root, 'Shared')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        write(os.path.join(f, '.written-by'), 'Other-Mac-Studio\t/elsewhere/handoffs\t2026-11-03 09:00\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn('written by another Mac', r.stdout)
        self.assertIn('Other-Mac-Studio', r.stdout)
        self.run_script('handoff_tree.py', TID, '--dir', self.root, '--create')
        self.assertNotIn('Other-Mac-Studio', read(os.path.join(f, '.written-by')))

    def test_tree_prints_the_cwd_to_resume_in(self):
        proj = os.path.join(self.tmp, 'Developer', 'proj')
        gear = os.path.join(self.home, 'Work', '★ Projects', 'site')
        os.makedirs(proj)
        os.makedirs(gear)
        self.record(TID, 'Plain project', cwd=proj, local='local_parent01')
        self.record(TID2, 'Gear project', cwd=gear, local='local_child002', parent_local='local_parent01')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f'working folder: {proj} · start_session cwd: {proj}\n', r.stdout)
        self.assertIn(f"working folder: {gear} · start_session cwd: {os.path.join(self.home, 'Work')} (not its own folder", r.stdout)

    def test_hidden_thread_prints_no_working_folder(self):
        self.fence('private: Zorbleck')
        proj = os.path.join(self.tmp, 'Zorbleck-work')
        os.makedirs(proj)
        self.record(TID, 'Zorbleck plan', cwd=proj)
        self.transcript(TID)
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root, '--create')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('working folder:', r.stdout)
        self.assertNotIn('Zorbleck', r.stdout)
        self.assertIn(f'Working folder (start a resumed session there', self.resume())
        self.assertIn(proj, self.resume())

class TestExtractShellFiles(Base):

    def test_heredoc_redirect_tee_listed(self):
        tr = self.transcript(TID)
        r = self.run_script('handoff_extract.py', tr)
        written = r.stdout.split('## Files written')[1].split('\n## ')[0]
        for p in ('/srv/proj/notes.md', '/srv/proj/log.txt', '/srv/proj/b.json', '/srv/proj/w.md'):
            self.assertIn(p, written)
        self.assertNotIn('/dev/null', written)

@unittest.skipUnless(sys.platform == 'darwin', 'the live check reads macOS process and file data')
class TestLive(Base):

    def test_online_only_files_flagged(self):
        d = os.path.join(self.tmp, 'Dropbox', 'work')
        write(os.path.join(d, 'a.psd'), '')
        write(os.path.join(d, 'b.txt'), 'real')
        subprocess.run(['xattr', '-w', 'com.dropbox.placeholder', '1', os.path.join(d, 'b.txt')], check=True)
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', d)
        line = next((l for l in r.stdout.splitlines() if 'online-only' in l), '')
        self.assertTrue(line.startswith('🟠'), r.stdout)
        self.assertIn('2 ', line)

    def test_online_only_scan_steps_around_privacy_folders(self):
        files = [os.path.join(self.home, *x) for x in (('Music', 'Music', 'a.txt'), ('Pictures', 'b.txt'), ('Library', 'Calendars', 'c.txt'), ('Developer', 'proj', 'd.txt'))]
        for f in files:
            write(f, 'real')
            subprocess.run(['xattr', '-w', 'com.dropbox.placeholder', '1', f], check=True)

        def count(path):
            r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', path)
            line = next((l for l in r.stdout.splitlines() if 'online-only' in l), '')
            return int(line.split()[1]) if line.startswith('🟠') else 0
        self.assertEqual(count(self.home), 1, "only the project's file counts; the privacy folders stay unread")
        self.assertEqual(count(os.path.join(self.home, 'Music')), 1, 'a folder named inside Music is still checked')

    def test_owner_needs_evidence(self):
        bindir = os.path.join(self.tmp, 'bin')
        work = os.path.join(self.tmp, 'work')
        mine = os.path.join(self.tmp, 'mine')
        os.makedirs(work)
        os.makedirs(mine)
        fake = os.path.join(bindir, 'claude')
        write(fake, f'#!/bin/bash\ncd "$1"\nexec 3>&-\n"{sys.executable}" -m http.server 0 --bind 127.0.0.1 >/dev/null 2>&1\n')
        os.chmod(fake, 493)
        p1 = subprocess.Popen([fake, work], start_new_session=True)
        p2 = subprocess.Popen([fake, mine], start_new_session=True)
        try:
            kids = []
            for _ in range(50):
                kids = [subprocess.run(['pgrep', '-P', str(p.pid)], capture_output=True, text=True).stdout.split() for p in (p1, p2)]
                if all(kids):
                    break
                time.sleep(0.2)
            kids = [k[0] for k in kids]
            time.sleep(2.0)
            r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', mine)
        finally:
            for p in (p1, p2):
                os.killpg(p.pid, signal.SIGTERM)
                p.wait()
        work_line = next((l for l in r.stdout.splitlines() if f'pid {kids[0]},' in l), '')
        mine_line = next((l for l in r.stdout.splitlines() if f'pid {kids[1]},' in l), '')
        self.assertTrue(work_line.startswith('🟠') and 'owner unknown' in work_line, r.stdout)
        self.assertTrue(mine_line.startswith('🔴'), r.stdout)
        head = r.stdout.split('## Elsewhere')[0]
        self.assertIn(work_line, head)

    def test_nearest_claude_owns(self):
        bindir = os.path.join(self.tmp, 'bin')
        outer_dir = os.path.join(self.tmp, 'outer')
        work = os.path.join(self.tmp, 'work')
        mine = os.path.join(self.tmp, 'mine')
        os.makedirs(work)
        os.makedirs(mine)
        inner = os.path.join(bindir, 'claude')
        write(inner, f'#!/bin/bash\ncd "$1"\nexec 3>&-\n"{sys.executable}" -m http.server 0 --bind 127.0.0.1 >/dev/null 2>&1\n')
        os.chmod(inner, 493)
        outer = os.path.join(outer_dir, 'claude')
        write(outer, f'#!/bin/bash\n"{inner}" "$1"\n')
        os.chmod(outer, 493)
        p1 = subprocess.Popen([outer, work, '--resume=' + '1' * 8 + '-1111-1111-1111-' + '1' * 12], start_new_session=True)
        try:
            server = ''
            for _ in range(50):
                server = subprocess.run(['pgrep', '-f', f'http.server 0 --bind 127.0.0.1$'], capture_output=True, text=True).stdout.split()
                server = [s for s in server if p1.pid in self.ancestors(int(s))]
                if server:
                    break
                time.sleep(0.2)
            time.sleep(2.0)
            r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', mine)
        finally:
            os.killpg(p1.pid, signal.SIGTERM)
            p1.wait()
        line = next((l for l in r.stdout.splitlines() if f'pid {server[0]},' in l), '')
        self.assertTrue(line.startswith('🟠') and 'owner unknown' in line, r.stdout)

    @staticmethod
    def ancestors(pid):
        out = []
        while pid > 1:
            pid = int(subprocess.run(['ps', '-o', 'ppid=', '-p', str(pid)], capture_output=True, text=True).stdout or 1)
            out.append(pid)
        return out

    def test_paths_in_args_is_evidence(self):
        bindir = os.path.join(self.tmp, 'bin')
        mine = os.path.join(self.tmp, 'served')
        os.makedirs(mine)
        os.makedirs(self.home, exist_ok=True)
        fake = os.path.join(bindir, 'claude')
        write(fake, f'#!/bin/bash\ncd "$1"\n"{sys.executable}" -m http.server 0 --bind 127.0.0.1 --directory "$2" >/dev/null 2>&1\n')
        os.chmod(fake, 493)
        p1 = subprocess.Popen([fake, self.home, mine], start_new_session=True)
        try:
            kid = ''
            for _ in range(50):
                kid = subprocess.run(['pgrep', '-P', str(p1.pid)], capture_output=True, text=True).stdout.split()
                if kid:
                    break
                time.sleep(0.2)
            time.sleep(2.0)
            r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', mine)
        finally:
            os.killpg(p1.pid, signal.SIGTERM)
            p1.wait()
        line = next((l for l in r.stdout.splitlines() if f'pid {kid[0]},' in l), '')
        self.assertTrue(line.startswith('🔴'), r.stdout)

    def test_headline_counts_items_to_check(self):
        d = os.path.join(self.tmp, 'Dropbox', 'w')
        write(os.path.join(d, 'a.psd'), '')
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', d)
        self.assertRegex(r.stdout, '🟢 .* · \\d+ to check by hand')

class TestDeployedAndGitState(Base):

    def rollup_folder(self, name, summary, retired=None):
        f = os.path.join(self.root, name)
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        write(os.path.join(f, 'SUMMARY.md'), summary)
        if retired is not None:
            write(os.path.join(f, 'RETIRED-FLAGS.md'), retired)
        return f

    def test_same_mac_other_case_no_warning(self):
        import socket
        me = socket.gethostname().split('.')[0]
        other = me.swapcase()
        self.assertNotEqual(me, other, 'this test needs a host name with letters')
        self.record(TID, 'Shared', local='local_parent01')
        f = os.path.join(self.root, 'Shared')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        write(os.path.join(f, '.written-by'), f'{other}\t{self.root}\t2026-11-10 09:00\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('written by another Mac', r.stdout)

    def test_rollup_unknown_option_writes_nothing(self):
        self.rollup_folder('T', '# T\nNext: y\nRed flags: 🔴 push it\n')
        dest = os.path.join(self.root, 'START-HERE.md')
        r = self.run_script('handoff_rollup.py', '--unresumd')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('Nothing was written', r.stderr)
        self.assertFalse(os.path.exists(dest))
        r = self.run_script('handoff_rollup.py', '--help')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('Usage', r.stdout)
        self.assertFalse(os.path.exists(dest))

    def start_here(self):
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        return read(os.path.join(self.root, 'START-HERE.md')).split('## Threads')[0]

    def test_inline_retired_flag_leaves_red(self):
        self.rollup_folder('T', '# T\nNext: y\nRed flags: 🔴 re-render shot 4 [retired 2026-11-12: shot 4 cut] 🔴 push the branch\n')
        text = self.start_here()
        red, rest = text.split('Retired (no action')
        self.assertIn('push the branch', red)
        self.assertNotIn('re-render shot 4', red)
        self.assertIn('re-render shot 4', rest)
        self.assertIn('shot 4 cut', rest)

    def test_retired_file_moves_flag_with_reason(self):
        self.rollup_folder('T', '# T\nNext: y\nRed flags: 🔴 merge PR 39 first 🔴 push the branch\n', retired=f"- {time.strftime('%Y-%m-%d')} · merge PR 39 · merged Nov 12, release thread\n- x · ab · too short to match\n")
        text = self.start_here()
        red, rest = text.split('Retired (no action')
        self.assertNotIn('merge PR 39', red)
        self.assertIn('push the branch', red)
        self.assertIn(f"retired {time.strftime('%Y-%m-%d')}: merged Nov 12, release thread", rest)

    def test_deployed_compare(self):
        src, dst = (os.path.join(self.tmp, 'src'), os.path.join(self.tmp, 'dst'))
        write(os.path.join(src, 'a.txt'), 'one')
        write(os.path.join(src, 'sub', 'b.txt'), 'two')
        shutil.copytree(src, dst)
        r = self.run_script('handoff_live.py', '--deployed', src, dst)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(r.stdout.startswith('⚪ same'), r.stdout)
        write(os.path.join(dst, 'sub', 'b.txt'), 'TWO')
        write(os.path.join(dst, 'extra.txt'), 'x')
        r = self.run_script('handoff_live.py', '--deployed', src, dst, os.path.join(src, 'a.txt'), os.path.join(dst, 'a.txt'), src, os.path.join(self.tmp, 'nowhere'))
        lines = r.stdout.splitlines()
        self.assertTrue(lines[0].startswith('🟠 differs (2 files)'), r.stdout)
        self.assertIn('changed: sub/b.txt', r.stdout)
        self.assertIn('only in copy: extra.txt', r.stdout)
        self.assertTrue(any((l.startswith('⚪ same') and l.endswith('a.txt') for l in lines)), r.stdout)
        self.assertIn('does not exist', r.stdout)
        r = self.run_script('handoff_live.py', '--deployed', src)
        self.assertNotEqual(r.returncode, 0)

    def test_retired_file_matches_whole_words_and_spares_never(self):
        self.rollup_folder('T', '# T\nNext: y\nRed flags: 🔴 merge PR 39 first 🔴 never re-run migrate.py (it deletes the backups) 🔴 push the branch\n', retired='- 2026-11-12 · PR 3 · PR 3 merged\n- 2026-11-12 · re-run migrate.py · ran it Nov 12\nFormat: - date · push the branch · why\n')
        red = self.start_here().split('Retired (no action')[0]
        for words in ('merge PR 39', 'never re-run migrate.py', 'push the branch'):
            self.assertIn(words, red)

    def test_retired_file_line_expires_and_spares_do_not(self):
        today = time.strftime('%Y-%m-%d')
        self.rollup_folder('T', '# T\nNext: y\nRed flags: 🔴 push the branch (3 new commits) 🔴 do not re-run migrate.py 🔴 close issue 7\n', retired=f'- 2026-01-01 · push the branch · pushed Jan 1\n- {today} · re-run migrate.py · ran\n- {today} · close issue 7 · closed\n')
        red, rest = self.start_here().split('Retired (no action')
        self.assertIn('push the branch', red)
        self.assertIn('do not re-run migrate.py', red)
        self.assertNotIn('close issue 7', red)
        self.assertIn('close issue 7', rest)

    def test_deployed_same_folder_by_two_names(self):
        src, dst = (os.path.join(self.tmp, 's9'), os.path.join(self.tmp, 'd9'))
        write(os.path.join(src, 'b', 'f'), 'x')
        os.symlink(os.path.join(src, 'b'), os.path.join(src, 'alias'))
        write(os.path.join(dst, 'b', 'f'), 'x')
        write(os.path.join(dst, 'alias', 'f'), 'x')
        r = self.run_script('handoff_live.py', '--deployed', src, dst)
        self.assertTrue(r.stdout.startswith('⚪ same'), r.stdout)

    def test_deployed_follows_folder_links_and_survives_bad_files(self):
        real, src, dst = (os.path.join(self.tmp, n) for n in ('real', 'src1', 'dst1'))
        write(os.path.join(real, 'lib', 'x.py'), 'new')
        os.makedirs(src)
        os.symlink(os.path.join(real, 'lib'), os.path.join(src, 'lib'))
        write(os.path.join(dst, 'lib', 'x.py'), 'OLD')
        bad_src, bad_dst = (os.path.join(self.tmp, 'src2'), os.path.join(self.tmp, 'dst2'))
        os.makedirs(bad_src)
        os.symlink(os.path.join(self.tmp, 'gone'), os.path.join(bad_src, 'f'))
        write(os.path.join(bad_dst, 'f'), 'x')
        r = self.run_script('handoff_live.py', '--deployed', bad_src, bad_dst, src, dst)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('changed: lib/x.py', r.stdout)
        self.assertNotIn('⚪ same', r.stdout)
        self.assertEqual(r.stdout.count('🟠 differs'), 2, r.stdout)

    def test_live_names_dirty_files_and_last_commit(self):
        repo = os.path.join(self.tmp, 'repo')
        os.makedirs(repo)
        g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True)
        g('init', '-q')
        g('config', 'user.email', 't@example.com')
        g('config', 'user.name', 't')
        write(os.path.join(repo, 'kept.txt'), 'x')
        g('add', '.')
        g('commit', '-qm', 'first commit')
        write(os.path.join(repo, 'edited.txt'), 'y')
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', repo)
        line = next((l for l in r.stdout.splitlines() if 'uncommitted' in l), '')
        self.assertIn('edited.txt', line, r.stdout)
        self.assertRegex(r.stdout, 'last commit: [0-9a-f]{7,} .* first commit')

class TestResumeLinks(Base):

    def folder_line(self, out, title_tail):
        return next((l for l in out.splitlines() if l.strip().startswith('folder:') and title_tail in l), '')

    def test_fold_and_parent_ids_do_not_link(self):
        self.record(TID, 'Big', local='local_big0000001')
        absorbed = os.path.join(self.root, 'Absorbed')
        write(os.path.join(absorbed, '.thread-id'), TID2 + '\n')
        write(os.path.join(absorbed, 'RESUMED.md'), '- 2026-11-07 · folded into Big (local_big0000001) · user: merge both\n- 2026-11-07 · Absorbed thing · fold into Big (local_big0000001)\n- 2026-11-07 · Other (local_oth0000001) · child of Big (local_big0000001)\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root, '--create')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(TID, read(os.path.join(absorbed, '.thread-id')))
        self.assertIn(os.path.join(self.root, 'Big'), r.stdout)

    def test_title_with_a_dot_separator_still_links(self):
        self.record(TID, 'Studio · System Case', local='local_ab00000001')
        old = os.path.join(self.root, 'Old')
        write(os.path.join(old, '.thread-id'), TID2 + '\n')
        write(os.path.join(old, 'RESUMED.md'), '- 2026-11-07 · Studio · System Case (local_ab00000001) · make independent\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn(f'folder: {old}\n', r.stdout + '\n')

    def test_resume_link_beats_a_stray_auto_folder(self):
        self.record(TID, 'New', local='local_new0000001')
        self.transcript(TID)
        old = os.path.join(self.root, 'Old')
        write(os.path.join(old, '.thread-id'), TID2 + '\n')
        write(os.path.join(old, 'HANDOFF.md'), '# old\n')
        write(os.path.join(old, 'RESUMED.md'), '- 2026-11-07 · New (local_new0000001) · keep as top\n')
        strayf = os.path.join(self.root, 'New')
        write(os.path.join(strayf, '.thread-id'), TID + '\n')
        write(os.path.join(strayf, 'AUTO-DIGEST.md'), '# stray\n')
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn(f'folder: {old}', r.stdout)
        self.run_script('handoff_auto.py', TID, '--force', timeout=400)
        self.assertTrue(os.path.isfile(os.path.join(old, f'AUTO-DIGEST-{TID[:8]}.md')), os.listdir(old))
        self.assertIn(TID, read(os.path.join(old, '.thread-id')))
        self.assertEqual(read(os.path.join(strayf, 'AUTO-DIGEST.md')), '# stray\n', 'the stray folder must be left alone')

    def test_one_folder_in_subtree_and_direct_lookup(self):
        tp = '77777777-8888-9999-aaaa-bbbbbbbbbbbb'
        self.record(tp, 'Parent', local='local_par0000001')
        self.record(TID, 'Child', local='local_chi0000001', parent_local='local_par0000001')
        parent = os.path.join(self.root, 'Parent')
        child = os.path.join(parent, 'Child')
        write(os.path.join(parent, '.thread-id'), tp + '\n')
        write(os.path.join(child, '.thread-id'), TID + '\n')
        for name in ('Aaa', 'Zzz', 'Mmm'):
            write(os.path.join(self.root, name, '.thread-id'), TID2 + '\n' + TID + '\n')
        sub = self.run_script('handoff_tree.py', tp, '--dir', self.root)
        one = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        for r in (sub, one):
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(f'folder: {child}', r.stdout)
            self.assertIn('also in the .thread-id of', r.stdout)

    def test_live_checks_only_this_branch(self):
        bare, repo = (os.path.join(self.tmp, 'remote.git'), os.path.join(self.tmp, 'repo'))
        subprocess.run(['git', 'init', '-q', '--bare', bare], check=True)
        g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True)
        os.makedirs(repo)
        g('init', '-q')
        g('checkout', '-q', '-b', 'main')
        g('config', 'user.email', 't@example.com')
        g('config', 'user.name', 't')
        write(os.path.join(repo, 'a.txt'), 'a')
        g('add', '.')
        g('commit', '-qm', 'first')
        g('remote', 'add', 'origin', bare)
        g('push', '-q', '-u', 'origin', 'main')
        g('checkout', '-q', '-b', 'other')
        write(os.path.join(repo, 'b.txt'), 'b')
        g('add', '.')
        g('commit', '-qm', 'theirs')
        g('checkout', '-q', 'main')
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', repo)
        self.assertNotIn("aren't", r.stdout, r.stdout)
        self.assertIn('other (1)', r.stdout)
        write(os.path.join(repo, 'c.txt'), 'c')
        g('add', '.')
        g('commit', '-qm', 'mine')
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', repo)
        self.assertRegex(r.stdout, "🔴 1 commits on branch main .* aren't on any remote")

    def test_live_reds_a_branch_whose_upstream_was_deleted(self):
        bare, repo = (os.path.join(self.tmp, 'remote.git'), os.path.join(self.tmp, 'repo'))
        subprocess.run(['git', 'init', '-q', '--bare', bare], check=True)
        g = lambda *a: subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True)
        os.makedirs(repo)
        g('init', '-q')
        g('checkout', '-q', '-b', 'main')
        g('config', 'user.email', 't@example.com')
        g('config', 'user.name', 't')
        write(os.path.join(repo, 'a.txt'), 'a')
        g('add', '.')
        g('commit', '-qm', 'first')
        g('remote', 'add', 'origin', bare)
        g('push', '-q', 'origin', 'main')
        g('checkout', '-q', '-b', 'feat')
        g('push', '-q', '-u', 'origin', 'feat')
        write(os.path.join(repo, 'b.txt'), 'b')
        g('add', '.')
        g('commit', '-qm', 'feat1')
        g('push', '-q', 'origin', '--delete', 'feat')
        g('fetch', '-q', '--prune')
        r = self.run_script('handoff_live.py', '--no-apps', '--thread', TID, '--paths', repo)
        self.assertRegex(r.stdout, "🔴 1 commits on branch feat .* aren't on any remote", r.stdout)
        self.assertNotIn('clean and pushed', r.stdout)

    def test_folder_lookups_agree_after_a_stray_redirect(self):
        sys.path.insert(0, SCRIPTS)
        try:
            import handoff_common as hc
        finally:
            sys.path.remove(SCRIPTS)
        old_conf, hc.CONFIG = (hc.CONFIG, os.path.join(self.home, '.config', 'handoff'))
        self.addCleanup(setattr, hc, 'CONFIG', old_conf)
        old = os.path.join(self.root, 'Old')
        write(os.path.join(old, '.thread-id'), TID2 + '\n')
        write(os.path.join(old, 'HANDOFF.md'), '# old\n')
        write(os.path.join(old, 'RESUMED.md'), '- 2026-11-07 · New (local_new0000001) · keep as top\n')
        strayf = os.path.join(self.root, 'New')
        write(os.path.join(strayf, '.thread-id'), TID + '\n')
        threads = {TID: {'local': 'local_new0000001-aaaa', 'title': 'New', 'parent': None}}
        self.assertEqual(hc.folder_for(self.root, threads, TID), old)
        self.assertEqual(hc.id_folders(self.root)[TID], old)

    def test_notice_follows_a_resume_link_before_any_backup(self):
        self.record(TID, 'New', local='local_new0000001')
        old = os.path.join(self.root, 'Old')
        write(os.path.join(old, '.thread-id'), TID2 + '\n')
        write(os.path.join(old, 'HANDOFF.md'), '# old\n')
        write(os.path.join(old, 'RESUMED.md'), '- 2026-11-07 · New (local_new0000001) · keep as top\n')
        write(os.path.join(old, 'CHANGELOG.md'), '## 2099-01-01 10:00 · other · Old · transcript 66666666\n- Did a thing\n')
        write(os.path.join(self.root, 'New', '.thread-id'), TID + '\n')
        r = self.run_script('handoff_notice.py', TID)
        self.assertIn('Handoff notice: 1 newer changelog entry', r.stdout, r.stderr)
        self.assertIn(os.path.join(old, 'CHANGELOG.md'), r.stdout)
        self.assertNotIn(TID, read(os.path.join(old, '.thread-id')), 'the notice must not write')

    def test_a_parent_id_does_not_link(self):
        sys.path.insert(0, SCRIPTS)
        try:
            import handoff_common as hc
        finally:
            sys.path.remove(SCRIPTS)
        old_conf, hc.CONFIG = (hc.CONFIG, os.path.join(self.home, '.config', 'handoff'))
        self.addCleanup(setattr, hc, 'CONFIG', old_conf)
        self.assertEqual(hc.resumed_ids('- 2026-11-07 · Lane B · Not started. Parent: Build lane (local_bb12910800)\n'), [])
        self.assertEqual(hc.resumed_ids('- 2026-11-07 · Folder fixes (local_ff00000001) · keep\n'), ['local_ff00000001'])

def edits(*paths):
    rows = [{'type': 'assistant', 'uuid': f'e{i}', 'timestamp': '2026-11-18T10:00:00Z', 'message': {'content': [{'type': 'tool_use', 'id': f'w{i}', 'name': 'Write', 'input': {'file_path': p, 'content': 'x'}}]}} for i, p in enumerate(paths)]
    return '\n'.join((json.dumps(r) for r in rows)) + '\n'

class TestPrivateFolder(Base):
    TITLE = 'HOME: Brindlewick notes'

    def setUp(self):
        super().setUp()
        self.fence('private: Brindlewick')
        self.scratch = os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'workspaces', 'scratch-2026-11-18-ab12cd')
        os.makedirs(self.scratch)
        self.local = os.path.join(self.home, '.claude', 'handoffs-private', TID[:8])

    def project(self, *parts):
        p = os.path.join(self.home, *parts)
        write(os.path.join(p, 'PROGRESS.md'), '# Progress\n\n## Now\n- Next: keep going\n')
        return p

    def private_digests(self, folder):
        return [p for p, _ in all_text(folder) if os.path.basename(p) == 'AUTO-DIGEST.md']

    def pointer(self):
        return read(os.path.join(self.root, 'private-11111111', 'POINTER.md'))

    def test_edited_project_uses_only_its_named_folder(self):
        proj = self.project('work', 'site-a')
        other = self.project('work', 'site-b')
        named = os.path.join(proj, 'handoff-notes')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {named}')
        self.record(TID, self.TITLE, cwd=self.scratch)
        self.transcript(TID, edits(*(os.path.join(proj, f'n{i}.md') for i in range(3)), os.path.join(other, 'x.md'), os.path.join(self.scratch, 'tmp.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.private_digests(os.path.join(named, TID[:8])), 'digest not in the named folder')
        for p in (self.scratch, proj, other):
            self.assertFalse(os.path.exists(os.path.join(p, '.handoff-private')))
        resume = self.resume()
        self.assertLess(resume.index(os.path.join(os.path.realpath(proj), 'PROGRESS.md')), resume.index('Transcript:'))
        self.assertIn(os.path.join(SCRIPTS, 'handoff_extract.py'), resume)
        self.assertNotIn('/work/', self.pointer())
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn(os.path.join(self.local, 'RESUME.md'), r.stdout)

    def test_no_named_folder_stays_on_this_mac(self):
        proj = self.project('work', 'site-a')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertIn('no handoff_path line names a folder', r.stderr)
        self.assertEqual([p for p in os.listdir(proj)], ['PROGRESS.md'])
        self.assertTrue(self.private_digests(self.local))
        self.assertIn('local fallback folder, on this Mac only (not synced)', self.pointer())

    def test_paths_option_finds_the_named_folder(self):
        proj = self.project('work', 'site-a')
        other = self.project('work', 'site-c')
        named = os.path.join(self.home, 'private-notes', 'c')
        self.fence('private: Brindlewick', f'handoff_path: {other} = {named}')
        self.record(TID, self.TITLE, cwd=self.scratch)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root, '--create', '--paths', os.path.join(other, 'sub'))
        self.assertIn('the folder a handoff_path line names', r.stdout)
        self.assertIn(os.path.join(named, TID[:8]), self.resume())

    def test_refuses_named_folder_a_site_build_names(self):
        site = os.path.join(self.home, 'site-d')
        write(os.path.join(site, 'build.sh'), '#!/bin/sh\ncp -r pages public/\ncp -r work public/work\n')
        proj = self.project('site-d', 'work')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/private')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(proj, 'private')), 'wrote into a published folder')
        self.assertTrue(self.private_digests(self.local))
        self.assertIn('🔴 the folder a handoff_path line names was refused', self.pointer())
        self.assertIn('build.sh:3', self.resume())

    def test_refuses_named_folder_published_whole(self):
        proj = self.project('work', 'site-e')
        write(os.path.join(proj, 'netlify.toml'), '[build]\n  publish = "."\n')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/private')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertFalse(os.path.exists(os.path.join(proj, 'private')))

    def test_refuses_named_folder_through_a_symlink(self):
        site = os.path.join(self.home, 'work', 'site')
        write(os.path.join(site, 'wrangler.toml'), 'pages_build_output_dir = "."\n')
        os.makedirs(os.path.join(site, 'notes'))
        proj = self.project('work', 'p')
        os.symlink(os.path.join(site, 'notes'), os.path.join(proj, 'notes-link'))
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/notes-link')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(os.listdir(os.path.join(site, 'notes')), [])
        self.assertTrue(self.private_digests(self.local))

    def test_recorded_folder_needs_its_line(self):
        proj = self.project('work', 'p')
        named = os.path.join(proj, 'handoff-notes')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {named}')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertTrue(self.private_digests(os.path.join(named, TID[:8])))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'private-11111111', '.private-folder')))
        self.fence('private: Brindlewick')
        os.remove(os.path.join(named, TID[:8], 'AUTO-DIGEST.md'))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertFalse(self.private_digests(named))
        self.assertTrue(self.private_digests(self.local))

    def test_unrelated_build_file_is_fine(self):
        site = os.path.join(self.home, 'site-f')
        write(os.path.join(site, 'build.sh'), '#!/bin/sh\ncp -r pages public/\n')
        write(os.path.join(site, 'package.json'), '{"scripts": {"test": "pytest -q", "build-voice": "python tools/voice.py", "build": "tsc -p ."}}\n')
        write(os.path.join(site, 'oxygen.py'), "OUT = 'work'\n")
        proj = self.project('site-f', 'work')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/private')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertTrue(self.private_digests(os.path.join(proj, 'private')))

    def test_fenced_tree_names_the_named_folder(self):
        proj = self.project('work', 'site-a')
        self.fence('Brindlewick', f'handoff_path: {proj} = {proj}/private')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_tree.py', TID, '--dir', self.root)
        self.assertIn('FENCED: the full handoff goes in the folder a handoff_path line names', r.stdout)
        self.run_script('handoff_auto.py', TID, '--force')
        names = [os.path.basename(p) for p, _ in all_text(self.root)] + [os.path.basename(p) for p, _ in all_text(proj)]
        self.assertNotIn('AUTO-DIGEST.md', names)
        self.assertIn('Fenced thread', self.pointer())
        resume = self.resume()
        self.assertLess(resume.index('PROGRESS.md'), resume.index('Transcript:'))

class TestLiveOwnership(Base):

    def live(self, *a, env=None):
        return subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, 'handoff_live.py'), '--no-apps', *a], capture_output=True, text=True, env=env or self.env(), timeout=120)

    def test_mcp_server_is_not_a_render(self):
        mine = os.path.join(self.tmp, 'mine')
        os.makedirs(mine)
        fake = os.path.join(self.tmp, 'bin', 'claude')
        write(fake, f'#!/bin/bash\ncd "$1"\nexec 3>&-\n"{sys.executable}" $JOB >/dev/null 2>&1\n')
        os.chmod(fake, 493)
        server = os.path.join(self.tmp, 'opt', 'ffmpeg-mcp-server', 'server.py')
        job = os.path.join(self.tmp, 'jobs', 'ffmpeg_encode.py')
        for f in (server, job):
            write(f, 'import time\ntime.sleep(30)\n')
        procs = [subprocess.Popen([fake, mine], start_new_session=True, env=dict(os.environ, JOB=a)) for a in (server, job + ' --label mcp notes')]
        try:
            for _ in range(50):
                if all((subprocess.run(['pgrep', '-P', str(p.pid)], capture_output=True, text=True).stdout for p in procs)):
                    break
                time.sleep(0.2)
            time.sleep(2.0)
            r = self.live('--thread', TID, '--paths', mine)
        finally:
            for p in procs:
                os.killpg(p.pid, signal.SIGTERM)
                p.wait()
        mine_real = os.path.realpath(mine)
        jobs = [l for l in r.stdout.splitlines() if 'render/encode' in l and (f'(in {mine_real})' in l or f'(in {mine})' in l)]
        self.assertEqual(len(jobs), 1, r.stdout)
        self.assertTrue(jobs[0].startswith('🔴'), r.stdout)
        self.assertIn('parent pid', jobs[0])

    def test_armed_markers(self):
        d = os.path.join(self.tmp, 'jobs')
        for n in ('a.ready', 'b.ready', 'b.done', 'c.cmd', 'd.release', 'e.held.json'):
            write(os.path.join(d, n), 'x')
        r = self.live('--paths', d)
        lines = [l for l in r.stdout.splitlines() if l.startswith('🟠 Armed job marker')]
        got = sorted((os.path.basename(l.split(': ', 1)[1].split('. ')[0]) for l in lines))
        self.assertEqual(got, ['a.ready', 'c.cmd', 'd.release', 'e.held.json'], r.stdout)

    def test_no_git_reads_files_only(self):
        repo = os.path.join(self.tmp, 'repo')
        write(os.path.join(repo, '.git', 'HEAD'), 'ref: refs/heads/topic-x\n')
        env = dict(self.env(), PATH='/usr/sbin:/sbin')
        r = self.live('--paths', repo, '--no-git', repo, env=env)
        line = next((l for l in r.stdout.splitlines() if 'git state unverified' in l), '')
        self.assertTrue(line.startswith('⚪'), r.stdout)
        self.assertIn('topic-x', line)

    def test_scratch_files_listed_scripts_first(self):
        sc = os.path.join(self.tmp, 'scratchpad')
        write(os.path.join(sc, 'a-notes.txt'), 'x')
        write(os.path.join(sc, 'z-build.py'), 'x')
        r = self.live('--scratch', sc)
        lines = [l for l in r.stdout.splitlines() if 'Scratchpad file' in l]
        self.assertEqual(len(lines), 2, r.stdout)
        self.assertIn('z-build.py', lines[0])

    def test_memory_and_app_workspace(self):
        ws = os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'w', 'scratch-2026-11-18-ab12cd')
        os.makedirs(ws)
        self.record(TID, 'Work thread', cwd=ws)
        tr = self.transcript(TID)
        write(os.path.join(os.path.dirname(tr), 'memory', 'style.md'), '---\nname: style\ntype: feedback\n---\nx\n')
        write(os.path.join(os.path.dirname(tr), 'memory', 'proj.md'), '---\nname: p\ntype: project\n---\nx\n')
        r = self.live('--thread', TID)
        self.assertTrue(any((l.startswith('🔴') and 'app workspace' in l for l in r.stdout.splitlines())), r.stdout)
        style = next((l for l in r.stdout.splitlines() if 'style.md' in l), '')
        self.assertIn('user-wide', style)
        proj = next((l for l in r.stdout.splitlines() if 'proj.md' in l), '')
        self.assertNotIn('user-wide', proj)

    def test_allow_list(self):
        proj = os.path.join(self.home, 'work', 'p')
        write(os.path.join(proj, '.claude', 'settings.json'), json.dumps({'permissions': {'allow': ['Bash(rm -rf build:*)', 'Read', 'Bash(git status:*)']}}))
        write(os.path.join(self.home, '.claude', 'settings.json'), json.dumps({'permissions': {'allow': ['Read']}}))
        r = self.live('--paths', proj)
        risky = [l for l in r.stdout.splitlines() if 'allows without asking' in l]
        self.assertEqual(len(risky), 1, r.stdout)
        self.assertIn('rm -rf build', risky[0])
        self.assertIn('2 other allow-list entries', r.stdout)

class TestExtractDigest(Base):

    def rows(self):
        ts = '2026-11-18T10:00:00Z'
        rows = [{'type': 'user', 'uuid': 'u1', 'timestamp': ts, 'message': {'content': 'Build the page.\n\nDone looks like:\n- the page loads on a phone\n- every link resolves\n\nThanks.'}}, {'type': 'assistant', 'uuid': 'a1', 'timestamp': ts, 'message': {'content': [{'type': 'tool_use', 'id': 'q1', 'name': 'AskUserQuestion', 'input': {'questions': [{'question': 'Which layout first?', 'options': []}]}}, {'type': 'tool_use', 'id': 'q2', 'name': 'AskUserQuestion', 'input': {'questions': [{'question': 'Ship tonight?', 'options': []}]}}, {'type': 'tool_use', 'id': 'd1', 'name': 'mcp__abc__update', 'input': {'container': {'kind': 'doc', 'id': 'doc-123', 'version': 'v7'}, 'payload': 'x'}}, {'type': 'tool_use', 'id': 'd2', 'name': 'mcp__abc__read', 'input': {'container': {'kind': 'doc', 'id': 'doc-999'}}}]}}, {'type': 'user', 'uuid': 'r1', 'timestamp': ts, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'q1', 'content': 'User answered: Two columns'}, {'type': 'tool_result', 'tool_use_id': 'q2', 'is_error': True, 'content': 'dismissed'}, {'type': 'tool_result', 'tool_use_id': 'd1', 'content': '{"ok": true, "version": "v8"}'}]}}, {'type': 'user', 'uuid': 's1', 'timestamp': ts, 'isCompactSummary': True, 'message': {'content': '1. Primary Request: build.\n7. Pending Tasks:\n- finish the footer\n- check links\n8. Current Work: footer'}}, {'type': 'user', 'uuid': 'u2', 'timestamp': ts, 'message': {'content': 'second note from the user'}}]
        return self.transcript(TID, '\n'.join((json.dumps(r) for r in rows)) + '\n')

    def test_digest_sections(self):
        r = self.run_script('handoff_extract.py', self.rows())
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout
        self.assertIn('· line 1**', out)
        done = out.split('## Done criteria as stated')[1].split('## ')[0]
        self.assertIn('- every link resolves', done)
        self.assertNotIn('Thanks', done)
        q = out.split('## Questions put to the user')[1].split('## ')[0]
        self.assertIn('Which layout first? · answered: User answered: Two columns', q)
        self.assertIn('Ship tonight? · NOT answered', q)
        d = out.split('## Shared docs written through connectors')[1].split('## ')[0]
        self.assertIn('doc-123 via mcp__abc__update · version read: v7 · version written: v8', d)
        self.assertNotIn('doc-999', d)

    def test_user_only_and_pending(self):
        tr = self.rows()
        r = self.run_script('handoff_extract.py', tr, '--user-only')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('**line 5 ·', r.stdout)
        self.assertIn('second note from the user', r.stdout)
        self.assertNotIn('Compaction summaries', r.stdout)
        r = self.run_script('handoff_extract.py', tr, '--pending')
        self.assertIn('- finish the footer', r.stdout)
        self.assertNotIn('Current Work', r.stdout)
        self.assertNotIn('second note', r.stdout)

class TestRollupSupersedes(Base):

    def folder(self, name, tid, summary, mtime=None):
        f = os.path.join(self.root, name)
        write(os.path.join(f, '.thread-id'), tid + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n', mtime)
        write(os.path.join(f, 'SUMMARY.md'), summary, mtime)
        return f

    def rollup(self):
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        return (r, read(os.path.join(self.root, 'START-HERE.md')))

    def test_supersedes_line_retires_flag_and_next(self):
        now = time.time()
        f = self.folder('A', TID, '# A\n\n- Next: rebuild the old queue\n- Red flags: 🔴 render queue held for review\n', now)
        write(os.path.join(f, 'CHANGELOG.md'), '# Changelog\n\n## 2026-11-18 10:00 · acct · A · transcript 11111111\n\n- SUPERSEDES 2026-11-17 09:00 "queue held for review": review passed, queue released\n- SUPERSEDES 2026-11-17 09:00 "rebuild the old queue": ship the new build\n', now - 600)
        _, text = self.rollup()
        red = text.split('## Red flags')[1].split('## Threads')[0]
        self.assertIn('🟢 None found.', red)
        self.assertIn('superseded 2026-11-17 09:00: review passed, queue released', red)
        self.assertIn('next: ship the new build', text)

    def test_fenced_folder_checked_by_dates(self):
        now = time.time()
        cp = os.path.join(self.home, 'work', 'p', 'PROGRESS.md')
        write(cp, '# p\n', now)
        f = os.path.join(self.root, 'private-11111111')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'SUMMARY.md'), 'Red flags: 0, in the project\n', now - 7200)
        write(os.path.join(f, 'POINTER.md'), '# private thread 11111111\n\nFenced thread: nothing from it is copied here.\n')
        write(os.path.join(self.home, '.claude', 'handoffs-private', TID[:8], 'RESUME.md'), f'1. Checkpoint first: `{cp}`\n')
        _, text = self.rollup()
        self.assertIn('worked past its handoff', text.split('## Threads')[0])
        os.utime(cp, (now - 9000, now - 9000))
        _, text = self.rollup()
        self.assertNotIn('worked past its handoff', text.split('## Threads')[0])

    def test_new_since_last_rollup(self):
        self.folder('A', TID, '# A\n- Red flags: 🔴 old flag one, 3 files\n')
        self.rollup()
        self.folder('A', TID, '# A\n- Red flags: 🔴 old flag one, 4 files\n')
        self.folder('B', TID2, '# B\n- Red flags: 🔴 brand new flag\n')
        r, text = self.rollup()
        new = text.split('New since the last roll-up:')[1].split('All:')[0]
        self.assertIn('brand new flag', new)
        self.assertNotIn('old flag one', new)
        self.assertIn('brand new flag', r.stdout)

class TestLintNowLines(Base):
    SHARED = '# Progress\n\n## Now\n\n- Thread A · NEXT: send the cut\n- Thread B · Next: check links\n- Thread C: export running in the background (task id b7x)\n- 11-15 Thread D · Next (after review): ship\n- 11-18 Thread E done\n'

    def lint(self, *a):
        return self.run_script('handoff_lint.py', *a)

    def test_shared_now_is_known_negative(self):
        cp = os.path.join(self.tmp, 'PROGRESS.md')
        write(cp, self.SHARED)
        r = self.lint('--checkpoint', cp, '--section', 'Build thread')
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('🔴', r.stdout)
        self.assertNotIn('🟠', r.stdout)

    def test_lines_naming_thread_in_shared_now(self):
        cp = os.path.join(self.tmp, 'PROGRESS.md')
        write(cp, self.SHARED)
        r = self.lint('--checkpoint', cp, '--section', 'Thread C')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(r.stdout.count('🔴'), 1, r.stdout)

    def test_own_section_known_positive(self):
        cp = os.path.join(self.tmp, 'PROGRESS.md')
        write(cp, self.SHARED + '\n## Build thread\n\n- 11-15 transcription running (task id b7x, pid 999999)\n- 11-15 Next: when both finish, stop card for review\n- 11-18 paused; review passed\n- Next: ship v2\n- [old] Next: retired line\n\n## Other thread\n\n- Next: not ours\n')
        r = self.lint('--checkpoint', cp, '--section', 'Build thread')
        self.assertEqual(r.returncode, 1)
        red = [l for l in r.stdout.splitlines() if l.startswith('🔴')]
        self.assertEqual(len(red), 3, r.stdout)
        self.assertTrue(any(('running' in l and '999999 gone' in l for l in red)), r.stdout)
        self.assertTrue(any(('second Next' in l and 'ship v2' in l for l in red)), r.stdout)
        self.assertTrue(any(('dated before' in l and 'stop card' in l for l in red)), r.stdout)
        self.assertNotIn('not ours', r.stdout)
        self.assertNotIn('retired line', r.stdout)

    def handoff_folder(self, prompt, handoff, log=''):
        f = os.path.join(self.root, 'T')
        write(os.path.join(f, '.thread-id'), TID + '\n' + TID2 + '\n')
        write(os.path.join(f, 'RESUME-PROMPT.md'), prompt)
        write(os.path.join(f, 'HANDOFF.md'), handoff)
        if log:
            write(os.path.join(f, 'CHANGELOG.md'), log)
        return f

    def test_folder_lint_positive_and_clean(self):
        log = '# Changelog\n\n## 2026-11-18 10:00 · acct · T · transcript 66666666\n\n- Now: wiring the footer\n'
        f = self.handoff_folder('Resume 11111111. Next: build.\n', '# H\n\n- Safe to re-run: yes\n| cut 3 | final |\n- See PROGRESS.md:212 for the rule\n- per Q-12, ship; notes in RF/notes.md\n\n## Glossary\n\n- **cut**: a version\n- **cut**: a folder\n', log)
        plan = os.path.join(self.tmp, 'PLAN.md')
        write(plan, '- 2099-01-05 review with the client\n- [ ] pick the font\n')
        r = self.lint(f, '--plans', plan)
        self.assertEqual(r.returncode, 1, r.stdout)
        out = r.stdout
        for want in ('newest session (66666666)', 'newest CHANGELOG "Now"', 'safe to re-run: yes" with no test', '"final" with no quote', 'PROGRESS.md line 212', 'no "Standing rules" block', 'defines "cut" more than once', 'ids like Q-n', 'shorthand RF/', '⏰', '2099-01-05', 'open in PLAN.md line 2'):
            self.assertIn(want, out)
        clean = self.handoff_folder('Resume 66666666. Now: wiring the footer.\n\n## Standing rules\n\n- Write to the user in short plain lines.\n', '# H\n\n- Safe to re-run: yes, dry run 2026-11-18 10:05\n| cut 3 | approved: "ship it" (user, 11-18) |\n- per Q-12 and 2099-01-05, in RF/notes.md\n\n## Glossary\n\n- **Q-**: a ruling id\n- **RF/**: the render folder\n- **cut**: a version\n', log)
        r = self.lint(clean, '--plans', plan)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('🟠', r.stdout)

    def test_project_files_newer_than_handoff(self):
        f = self.handoff_folder('Resume 66666666.\n', '# H\n\nnamed.md is covered.\n')
        old = time.time() - 3600
        for n in ('HANDOFF.md', 'RESUME-PROMPT.md'):
            os.utime(os.path.join(f, n), (old, old))
        proj = os.path.join(self.tmp, 'proj')
        write(os.path.join(proj, 'named.md'), 'x')
        write(os.path.join(proj, '_INBOX', 'drop.pdf'), 'x')
        r = self.lint(f, '--project', proj)
        self.assertIn('drop.pdf (inbox or drop folder)', r.stdout)
        self.assertNotIn('named.md changed', r.stdout)

class TestPublishDetectionAndFallbacks(Base):
    TITLE = 'HOME: Brindlewick notes'

    def setUp(self):
        super().setUp()
        write(os.path.join(self.home, '.config', 'handoff', 'fence'), 'private: Brindlewick\n')

    def publish_case(self, files, rel=''):
        site = os.path.join(self.home, 'work', 'site')
        for name, text in files.items():
            write(os.path.join(site, name), text)
        proj = os.path.join(site, rel) if rel else site
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/handoff-notes')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(os.path.join(proj, 'handoff-notes')), 'wrote into a published folder')
        fallback = os.path.join(self.home, '.claude', 'handoffs-private', TID[:8])
        self.assertTrue([p for p, _ in all_text(fallback) if p.endswith('AUTO-DIGEST.md')])
        self.assertIn('🔴 the folder a handoff_path line names was refused', read(os.path.join(self.root, 'private-11111111', 'POINTER.md')))
        return self.resume()

    def test_publish_npm_deploy_dot(self):
        self.publish_case({'package.json': '{"scripts": {"deploy": "wrangler pages deploy ."}}'})

    def test_publish_firebase_public_dot(self):
        self.publish_case({'firebase.json': '{"hosting": {"public": "."}}'})

    def test_publish_pages_workflow_path_dot(self):
        self.publish_case({'.github/workflows/pages.yml': 'jobs:\n  d:\n    steps:\n      - uses: actions/upload-pages-artifact@v3\n        with:\n          path: .\n'})

    def test_publish_static_vercel(self):
        self.publish_case({'vercel.json': '{"cleanUrls": true}', 'index.html': '<h1>x</h1>'})

    def test_publish_vite_public_folder(self):
        self.publish_case({'vite.config.js': 'export default {}'}, os.path.join('public', 'notes'))

    def test_publish_case_mismatch(self):
        self.publish_case({'build.sh': '#!/bin/sh\ncp -r Notes out/\n'}, 'notes')

    def test_publish_three_levels_up(self):
        self.publish_case({'deploy.sh': '#!/bin/sh\nrsync -av cases host:/www/\n'}, os.path.join('cases', 'studies', 'notes'))

    def test_publish_site_gen_script(self):
        resume = self.publish_case({'scripts/site_gen.py': 'OUT = "notes"\n'}, 'notes')
        self.assertIn('site_gen.py:1', resume)
        self.assertIn('local fallback, on this Mac only', resume)

    def test_fenced_pointer_carries_refusal_and_makes_no_folder(self):
        proj = os.path.join(self.home, 'work', 'site-g')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        write(os.path.join(proj, 'netlify.toml'), '[build]\n  publish = "."\n')
        self.fence('Brindlewick', f'handoff_path: {proj} = {proj}/private')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        pointer = read(os.path.join(self.root, 'private-11111111', 'POINTER.md'))
        self.assertIn('🔴 the folder a handoff_path line names was refused', pointer)
        self.assertIn('local fallback folder', pointer)
        local = os.path.join(self.home, '.claude', 'handoffs-private', TID[:8])
        self.assertEqual(sorted(os.listdir(local)), ['.private-folder', 'RESUME.md'])
        self.assertEqual(read(os.path.join(local, '.private-folder')), 'tier: fenced\n')
        self.assertEqual(sorted(os.listdir(proj)), ['PROGRESS.md', 'netlify.toml'])

    def test_auto_keeps_unchanged_pointer_date(self):
        write(os.path.join(self.home, '.config', 'handoff', 'fence'), 'Brindlewick\n')
        proj = os.path.join(self.home, 'work', 'p')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.record(TID, self.TITLE, cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.run_script('handoff_auto.py', TID, '--force')
        pointer = next((p for p, _ in all_text(self.root) if p.endswith('POINTER.md')))
        old = time.time() - 86400
        os.utime(pointer, (old, old))
        self.run_script('handoff_auto.py', TID, '--force')
        self.assertLess(os.path.getmtime(pointer), time.time() - 3600)

    def test_rollup_stale_against_in_project_handoff(self):
        now = time.time()
        proj = os.path.join(self.home, 'work', 'p')
        cp = os.path.join(proj, 'PROGRESS.md')
        local = os.path.join(proj, 'private', TID[:8])
        write(os.path.join(local, 'HANDOFF.md'), '# h\n', now - 7200)
        write(cp, '# p\n', now - 60)
        f = os.path.join(self.root, 'private-11111111')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'POINTER.md'), '# private thread 11111111\n\nFenced thread: nothing from it is copied here.\n', now)
        write(os.path.join(self.home, '.claude', 'handoffs-private', TID[:8], 'RESUME.md'), f'1. Checkpoint first: `{cp}`\n2. Full handoff, in the folder a handoff_path line names: `{local}`\n', now)
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('worked past its handoff', read(os.path.join(self.root, 'START-HERE.md')).split('## Threads')[0])

    def test_supersedes_spares_a_later_flag(self):
        f = os.path.join(self.root, 'A')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'HANDOFF.md'), '# h\n')
        write(os.path.join(f, 'SUMMARY.md'), '# A\n\n- Next: go\n')
        write(os.path.join(f, 'CHANGELOG.md'), '# Changelog\n\n## 2026-11-18 10:00 · acct · A · transcript 11111111\n\n- SUPERSEDES 2026-11-17 09:00 "queue held for review": review passed\n')
        self.assertEqual(self.run_script('handoff_rollup.py').returncode, 0)
        write(os.path.join(f, 'SUMMARY.md'), '# A\n\n- Next: go\n- Red flags: 🔴 render queue held for review again\n')
        self.run_script('handoff_rollup.py')
        red = read(os.path.join(self.root, 'START-HERE.md')).split('## Red flags')[1].split('## Threads')[0]
        self.assertIn('render queue held for review again', red)
        self.assertNotIn('superseded 2026-11-17', red)

    def test_memory_type_nested_under_metadata(self):
        self.record(TID, 'Work thread', cwd=os.path.join(self.home, 'work'))
        tr = self.transcript(TID)
        write(os.path.join(os.path.dirname(tr), 'memory', 'style.md'), '---\nname: style\nmetadata:\n  type: feedback\n---\nx\n')
        r = subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, 'handoff_live.py'), '--no-apps', '--thread', TID], capture_output=True, text=True, env=self.env(), timeout=120)
        self.assertIn('user-wide', next((l for l in r.stdout.splitlines() if 'style.md' in l), ''), r.stdout)

    def test_poll_with_two_questions(self):
        ts = '2026-11-18T10:00:00Z'
        rows = [{'type': 'assistant', 'uuid': 'a1', 'timestamp': ts, 'message': {'content': [{'type': 'tool_use', 'id': 'q1', 'name': 'AskUserQuestion', 'input': {'questions': [{'question': 'Which layout first?', 'options': []}, {'question': 'Ship tonight?', 'options': []}]}}]}}, {'type': 'user', 'uuid': 'r1', 'timestamp': ts, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 'q1', 'content': 'answers: Two columns; Yes'}]}}]
        r = self.run_script('handoff_extract.py', self.transcript(TID, '\n'.join((json.dumps(x) for x in rows)) + '\n'))
        q = r.stdout.split('## Questions put to the user')[1].split('## ')[0]
        self.assertIn('Which layout first? · answered', q)
        self.assertIn('Ship tonight? · answered', q)

    def test_pending_keeps_numbered_sub_items(self):
        rows = [{'type': 'user', 'uuid': 's1', 'timestamp': '2026-11-18T10:00:00Z', 'isCompactSummary': True, 'message': {'content': '7. Pending Tasks:\n   1. Bump versions: both files\n   2. Write log: the entry\n8. Current Work: footer'}}]
        r = self.run_script('handoff_extract.py', self.transcript(TID, json.dumps(rows[0]) + '\n'), '--pending')
        self.assertIn('Write log: the entry', r.stdout)
        self.assertNotIn('Current Work', r.stdout)

    def lint(self, *a):
        return self.run_script('handoff_lint.py', *a)

    def test_checkpoint_falls_back_to_now(self):
        cp = os.path.join(self.tmp, 'PROGRESS.md')
        write(cp, '# Progress\n\n## Now\n\n- Nov 15 Next: send the cut\n- Nov 18 review passed\n- Next: ship v2\n- render running on the second Mac\n\n## Log\n\n- older\n')
        r = self.lint('--checkpoint', cp, '--section', 'Some build')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn('## Now section', r.stdout)
        self.assertTrue(any((l.startswith('🔴') and 'second Next' in l for l in r.stdout.splitlines())), r.stdout)
        self.assertTrue(any((l.startswith('🔴') and 'dated before' in l and ('send the cut' in l) for l in r.stdout.splitlines())), r.stdout)
        run = next((l for l in r.stdout.splitlines() if 'second Mac' in l))
        self.assertTrue(run.startswith('🟠'), run)

    def test_checkpoint_falls_back_to_resume_here(self):
        cp = os.path.join(self.tmp, 'PROGRESS.md')
        write(cp, '# Progress\n\n### Resume here\n\n- Next: a\n- Next: b\n')
        r = self.lint('--checkpoint', cp, '--section', 'Some build')
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn('Resume here block', r.stdout)

    def test_folder_lint_dates_paths_and_finals(self):
        f = os.path.join(self.root, 'T')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'RESUME-PROMPT.md'), 'Resume 11111111.\n\n## Standing rules\n\n- Write in short plain lines.\n')
        write(os.path.join(f, 'HANDOFF.md'), '# H\n\n- notes in ~/Work Files/AB/notes.md\n| cut 3 | renders/final/v3.png |\n')
        today = time.strftime('%Y-%m-%d')
        plan = os.path.join(self.tmp, 'PLAN.md')
        write(plan, f'# Plan\n\n- review done {today[:4]}\n- frames in renders/2099-01-05/a.png\n\n## Log\n\n- 2099-02-02 noted\n')
        r = self.lint(f, '--plans', plan)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertNotIn('AB/', r.stdout)
        self.assertNotIn('"final"', r.stdout)

class TestHiddenThreadsAndSiteMarkers(Base):
    WORD = 'Zephyrine'

    def hidden_case(self, tier, named):
        proj = os.path.join(self.home, 'work', f'{self.WORD}-site')
        write(os.path.join(proj, 'PROGRESS.md'), '# Progress\n\n## Now\n- Next: keep going\n')
        line = f'private: {self.WORD}' if tier == 'private' else self.WORD
        self.fence(line, *([f'handoff_path: {proj} = {proj}/notes'] if named else []))
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj)
        self.record(TID2, 'Open build', cwd=self.home, local='local_bbbb2222')
        self.transcript(TID, edits(os.path.join(proj, 'a.md'), os.path.join(proj, f'{self.WORD}.md')))
        self.transcript(TID2, edits(os.path.join(self.home, 'b.md')))
        out = []
        for args in (('handoff_auto.py', TID, '--force'), ('handoff_auto.py', TID2, '--force'), ('handoff_tree.py', TID, '--dir', self.root, '--create'), ('handoff_tree.py', TID, '--dir', self.root), ('handoff_tree.py', '--dir', self.root), ('handoff_rollup.py',)):
            r = self.run_script(*args)
            out += [r.stdout, r.stderr]
        return out

    def assert_zero_hits(self, out):
        hits = [os.path.relpath(p, self.root) for p, text in all_text(self.root) if self.WORD.lower() in (os.path.relpath(p, self.root) + text).lower()]
        hits += [f'output {i}' for i, o in enumerate(out) if self.WORD.lower() in o.lower()]
        self.assertEqual(hits, [], 'the fence word reached shared files or output')
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'private-11111111', 'POINTER.md')))
        self.assertTrue(os.path.isfile(os.path.join(self.root, 'START-HERE.md')))

    def test_zero_hits_private_named(self):
        self.assert_zero_hits(self.hidden_case('private', True))
        self.assertIn(f'HOME: {self.WORD} plans', self.resume())

    def test_zero_hits_private_fallback(self):
        self.assert_zero_hits(self.hidden_case('private', False))

    def test_zero_hits_fenced(self):
        self.assert_zero_hits(self.hidden_case('fenced', True))

    def test_private_folder_record_is_local(self):
        self.hidden_case('private', True)
        self.assertFalse(os.path.exists(os.path.join(self.root, 'private-11111111', '.private-folder')))
        self.assertTrue(os.path.isfile(os.path.join(self.home, '.claude', 'handoffs-private', TID[:8], '.private-folder')))

    def test_resolve_by_folder_id(self):
        self.hidden_case('private', True)
        r = self.run_script('handoff_tree.py', 'private-11111111', '--dir', self.root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('RESUME.md', r.stdout)
        self.assertIn('private thread 11111111', r.stdout)

    def test_worked_past_needs_a_handoff_file(self):
        now = time.time()
        cp = os.path.join(self.home, 'work', 'p', 'PROGRESS.md')
        write(cp, '# p\n', now)
        f = os.path.join(self.root, 'private-11111111')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'POINTER.md'), f'# private thread 11111111\n\n1. Checkpoint first: `{cp}`\n', now - 7200)
        self.run_script('handoff_rollup.py')
        self.assertNotIn('worked past its handoff', read(os.path.join(self.root, 'START-HERE.md')))
        write(os.path.join(f, 'SUMMARY.md'), '# s\n', now - 7200)
        self.run_script('handoff_rollup.py')
        self.assertIn('worked past its handoff', read(os.path.join(self.root, 'START-HERE.md')))

    def test_deadline_today_is_red(self):
        f = os.path.join(self.root, 'T')
        write(os.path.join(f, '.thread-id'), TID + '\n')
        write(os.path.join(f, 'RESUME-PROMPT.md'), 'Resume 11111111.\n\n## Standing rules\n\n- Write in short plain lines.\n')
        write(os.path.join(f, 'HANDOFF.md'), '# H\n')
        today = time.strftime('%Y-%m-%d')
        plan = os.path.join(self.tmp, 'PLAN.md')
        write(plan, f'# Plan\n\n- {today} send the cut\n')
        r = self.run_script('handoff_lint.py', f, '--plans', plan)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertTrue(any((l.startswith('🔴') and today in l and ('today' in l) for l in r.stdout.splitlines())), r.stdout)

    def named_refused(self, files):
        site = os.path.join(self.home, 'work', 'site')
        for name, text in files.items():
            write(os.path.join(site, name), text)
        proj = os.path.join(site, 'work')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.fence('private: Brindlewick', f'handoff_path: {proj} = {proj}/notes')
        self.record(TID, 'HOME: Brindlewick notes', cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        return not os.path.exists(os.path.join(proj, 'notes'))

    def test_marker_hugo_config(self):
        self.assertTrue(self.named_refused({'config.toml': 'title = "x"\nbaseURL = "https://example.org/"\n'}))

    def test_marker_hugo_config_folder(self):
        self.assertTrue(self.named_refused({os.path.join('config', '_default', 'params.toml'): 'x = 1\n'}))

    def test_marker_headers_and_redirects(self):
        self.assertTrue(self.named_refused({'_redirects': '/a /b 301\n'}))

    def test_marker_headers_file(self):
        self.assertTrue(self.named_refused({'_headers': '/*\n  X-Frame-Options: DENY\n'}))

    def test_marker_index_beside_404(self):
        self.assertTrue(self.named_refused({'index.html': '<p>hi</p>\n', '404.html': '<p>no</p>\n'}))

    def test_marker_jekyll_toml(self):
        self.assertTrue(self.named_refused({'_config.toml': 'title = "x"\n'}))

    def test_config_without_baseurl_is_fine(self):
        self.assertFalse(self.named_refused({'config.toml': 'title = "x"\n'}))

    def test_build_voice_script_is_not_a_site(self):
        self.assertFalse(self.named_refused({'package.json': '{"scripts": {"build-voice": "python tools/voice.py"}}\n'}))

    def test_site_tool_script_is_a_site(self):
        self.assertTrue(self.named_refused({'package.json': '{"scripts": {"go": "npx @11ty/eleventy --output=_site"}}\n'}))

    def test_gen_word_must_stand_alone(self):
        self.assertFalse(self.named_refused({'oxygen.py': 'OUT = "work"\n'}))

class TestDeployCommandsAndMasking(Base):
    named_refused = TestHiddenThreadsAndSiteMarkers.named_refused

    def test_plain_index_html_in_a_parent(self):
        self.assertTrue(self.named_refused({'index.html': '<p>hi</p>\n'}))

    def test_scp_r_dot(self):
        self.assertTrue(self.named_refused({'deploy.sh': 'scp -r . host:/var/www/\n'}))

    def test_push_script_rsync_dot_slash(self):
        self.assertTrue(self.named_refused({os.path.join('scripts', 'push.sh'): 'rsync -av ./ host:/var/www/\n'}))

    def test_push_script_rsync_star(self):
        self.assertTrue(self.named_refused({os.path.join('scripts', 'push.sh'): 'rsync -av * host:/var/www/\n'}))

    def test_wrangler_deploy_with_no_folder(self):
        self.assertTrue(self.named_refused({'deploy.sh': 'npx wrangler pages deploy --project-name x\n'}))

    def test_wrangler_deploy_of_another_folder_is_fine(self):
        self.assertFalse(self.named_refused({'deploy.sh': 'npx wrangler pages deploy dist --project-name x\n'}))

    def test_masking_takes_the_whole_token(self):
        self.fence('private: Quillon')
        code = "import sys; sys.path.insert(0, sys.argv[1]); import handoff_common as c; print(c.hide_words('the QUILLONSite cut; quillon-notes; preQuillons'))"
        r = subprocess.run([sys.executable, '-I', '-c', code, SCRIPTS], capture_output=True, text=True, env=self.env())
        self.assertEqual(r.stdout.strip(), 'the [fenced] cut; [fenced]-notes; [fenced]', r.stderr)

class TestFenceMasking(Base):
    WORD = 'Zephyrine'
    TID3 = '33333333-aaaa-bbbb-cccc-dddddddddddd'

    def rows(self, *paths, text=None):
        out = edits(*paths)
        if text:
            out += json.dumps({'type': 'user', 'uuid': 'u9', 'timestamp': '2026-11-18T10:05:00Z', 'message': {'content': text}}) + '\n'
        return out

    def raw_record(self, tid, title, cwd, local, parent_title):
        d = {'cliSessionId': tid, 'sessionId': local, 'title': title, 'cwd': cwd, 'lastActivityAt': time.time() * 1000, 'spawnedFrom': {'sessionId': 'local_zzzz9999', 'title': parent_title}}
        write(os.path.join(self.home, 'Library', 'Application Support', 'Claude', 'claude-code-sessions', 'acct1234', 'org1', f'{local}.json'), json.dumps(d))

    def word_hits(self, out=()):
        hits = [os.path.relpath(p, self.root) for p, text in all_text(self.root) if self.WORD.lower() in (os.path.relpath(p, self.root) + text).lower()]
        return hits + [f'output {i}: {o[:200]}' for i, o in enumerate(out) if self.WORD.lower() in o.lower()]

    def shared_digests(self):
        return [os.path.relpath(os.path.join(d, n), self.root) for d, _, fs in os.walk(self.root) for n in fs if n.startswith('AUTO-DIGEST')]

    def run_in(self, cwd, *args):
        return subprocess.run([sys.executable, '-I', os.path.join(SCRIPTS, args[0]), *args[1:]], capture_output=True, text=True, env=self.env(), timeout=120, cwd=cwd)

    def test_resumed_session_hidden_by_its_folder(self):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.fence(f'private: {self.WORD}')
        shared = os.path.join(self.root, 'private-11111111')
        write(os.path.join(shared, '.thread-id'), TID + '\n')
        write(os.path.join(shared, 'POINTER.md'), '# private thread 11111111\n\nPrivate thread: its full handoff stays elsewhere.\n')
        write(os.path.join(shared, 'RESUMED.md'), '- 2026-11-20 · private (local_dddd4444) · resume\n')
        self.record(TID2, 'private thread 11111111', cwd='', local='local_dddd4444')
        self.transcript(TID2, self.rows(os.path.join(proj, 'b.md'), text='Next: ship the draft'))
        r = self.run_script('handoff_auto.py', TID2, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.shared_digests(), [], 'a resumed private session wrote a digest into the shared folder')
        self.assertTrue(os.path.isfile(os.path.join(self.home, '.claude', 'handoffs-private', '11111111', 'AUTO-DIGEST-66666666.md')))

    def test_child_of_a_private_parent_is_hidden(self):
        proj = os.path.join(self.home, 'work', 'plans')
        other = os.path.join(self.home, 'other')
        for d in (proj, other):
            write(os.path.join(d, 'PROGRESS.md'), '# p\n')
        self.fence(f'private: {self.WORD}')
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj, local='local_aaaa1111')
        self.record(self.TID3, 'Render check', cwd=other, local='local_cccc3333', parent_local='local_aaaa1111')
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.transcript(self.TID3, edits(os.path.join(other, 'c.md')))
        out = []
        for args in (('handoff_auto.py', TID, '--force'), ('handoff_auto.py', self.TID3, '--force'), ('handoff_tree.py', self.TID3), ('handoff_tree.py', TID, '--create'), ('handoff_rollup.py',)):
            r = self.run_script(*args)
            out += [r.stdout, r.stderr]
        self.assertEqual(self.word_hits(out), [])
        self.assertEqual(self.shared_digests(), [])
        self.assertTrue(os.path.isfile(os.path.join(self.home, '.claude', 'handoffs-private', '33333333', 'AUTO-DIGEST.md')))

    def test_parent_title_without_a_record(self):
        other = os.path.join(self.home, 'other')
        write(os.path.join(other, 'PROGRESS.md'), '# p\n')
        self.fence(f'private: {self.WORD}')
        self.raw_record(self.TID3, 'Render check', other, 'local_cccc3333', f'HOME: {self.WORD}Site plans')
        self.transcript(self.TID3, edits(os.path.join(other, 'c.md')))
        out = []
        for args in (('handoff_auto.py', self.TID3, '--force'), ('handoff_tree.py', self.TID3), ('handoff_rollup.py',)):
            r = self.run_script(*args)
            out += [r.stdout, r.stderr]
        self.assertEqual(self.word_hits(out), [])
        self.assertEqual(self.shared_digests(), [])

    def test_plain_thread_backup_hides_the_word(self):
        other = os.path.join(self.home, 'other')
        write(os.path.join(other, 'PROGRESS.md'), '# p\n')
        self.fence(self.WORD)
        self.record(TID2, 'Open build', cwd=other, local='local_bbbb2222')
        self.transcript(TID2, self.rows(os.path.join(other, 'b.md'), os.path.join(other, f'{self.WORD}Draft', 'c.md'), text=f'the {self.WORD}Site and {self.WORD.lower()} cut is due'))
        r = self.run_script('handoff_auto.py', TID2, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.shared_digests(), ['Open build/AUTO-DIGEST.md'])
        self.assertEqual(self.word_hits([r.stdout, r.stderr]), [])
        self.assertIn('[fenced]', read(os.path.join(self.root, 'Open build', 'AUTO-DIGEST.md')))

    def test_start_here_masks_glued_terms_and_folder_names(self):
        self.fence(f'private: {self.WORD}')
        self.record(TID2, 'Open build', cwd=self.home, local='local_bbbb2222')
        f = os.path.join(self.root, 'Open build')
        write(os.path.join(f, '.thread-id'), TID2 + '\n')
        write(os.path.join(f, 'HANDOFF.md'), f'# H\n\n## Where we stopped\n\n- Next: ship the {self.WORD}Site cut\n\n## Transfer check\n\n- 🔴 {self.WORD}Site render running\n\n## Open decisions\n\n- {self.WORD}Site colour\n')
        for name in (f'{self.WORD}Site plans', f'{self.WORD} notes'):
            g = os.path.join(self.root, name)
            write(os.path.join(g, '.thread-id'), ('44444444' if 'Site' in name else '55555555') + '-0000-0000-0000-000000000000\n')
            write(os.path.join(g, 'SUMMARY.md'), 'Next: x\n')
        r = self.run_script('handoff_rollup.py')
        self.assertEqual(r.returncode, 0, r.stderr)
        start = read(os.path.join(self.root, 'START-HERE.md'))
        self.assertNotIn(self.WORD.lower(), start.lower())
        self.assertIn('private thread 44444444', start)
        self.assertIn('private thread 55555555', start)
        self.assertNotIn(self.WORD.lower(), (r.stdout + r.stderr).lower())

    def dest_case(self, dest, cwd=None):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.fence(f'private: {self.WORD}', f'handoff_path: {proj} = {dest}')
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_in(cwd or self.tmp, 'handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('🔴', r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.home, '.claude', 'handoffs-private', '11111111', 'AUTO-DIGEST.md')))
        return r

    def test_relative_destination_refused(self):
        self.dest_case('notes', cwd=self.root)
        self.assertEqual(self.shared_digests(), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, 'notes')))
        self.assertIn('relative', self.resume())

    def test_destination_in_the_shared_folder_refused(self):
        self.dest_case(os.path.join(self.root, 'pn'))
        self.assertEqual(self.shared_digests(), [])

    def in_dropbox(self):
        self.root = os.path.join(self.home, 'Dropbox', '_HANDOFF')
        os.makedirs(self.root, exist_ok=True)

    def test_dropbox_project_folder_is_accepted(self):
        self.in_dropbox()
        proj = os.path.join(self.home, 'Dropbox', 'Projects', 'Fam')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.fence(f'private: {self.WORD}', f'handoff_path: {proj} = {proj}/notes')
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_auto.py', TID, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn('🔴', r.stderr)
        self.assertTrue(os.path.isfile(os.path.join(proj, 'notes', '11111111', 'AUTO-DIGEST.md')))
        self.assertEqual(self.shared_digests(), [])

    def test_dropbox_handoff_folder_is_refused(self):
        self.in_dropbox()
        self.dest_case(os.path.join(self.root, 'x'))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'x')))

    def test_handoff_folder_beside_the_shared_one_is_refused(self):
        self.in_dropbox()
        other = os.path.join(self.home, 'Dropbox', '_HANDOFF-old')
        write(os.path.join(other, 'START-HERE.md'), '# old\n')
        self.dest_case(os.path.join(other, 'x'))
        self.assertFalse(os.path.exists(os.path.join(other, 'x')))

    def test_rename_rewrites_an_old_pointer(self):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        old_place = os.path.join(proj, '.handoff-private', f'HOME- {self.WORD} plans')
        write(os.path.join(old_place, 'AUTO-DIGEST.md'), 'old digest\n')
        self.fence(f'private: {self.WORD}')
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj)
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        old = os.path.join(self.root, f'HOME- {self.WORD} plans')
        write(os.path.join(old, '.thread-id'), TID + '\n')
        write(os.path.join(old, 'POINTER.md'), f'# HOME: {self.WORD} plans\n\nPrivate thread (matches "private: {self.WORD}" in ~/.config/handoff/fence). Its full handoff stays in its project folder, on this machine:\n`{old_place}`\n')
        r = self.run_script('handoff_tree.py', TID, '--create')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(os.listdir(self.root)), ['private-11111111'])
        self.assertEqual(self.word_hits([r.stdout, r.stderr]), [])
        self.assertIn(old_place, self.resume())
        self.assertIn(f'HOME: {self.WORD} plans', self.resume())

    def test_plain_threads_are_unchanged(self):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), '# p\n')
        self.record(TID, 'Plain build', cwd=proj, local='local_aaaa1111')
        self.record(self.TID3, 'Child helper', cwd=proj, local='local_cccc3333', parent_local='local_aaaa1111')
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        self.transcript(self.TID3, edits(os.path.join(proj, 'c.md')))
        for args in (('handoff_tree.py', TID, '--create'), ('handoff_auto.py', TID, '--force'), ('handoff_auto.py', self.TID3, '--force')):
            r = self.run_script(*args)
            self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.shared_digests(), ['Plain build/AUTO-DIGEST.md', 'Plain build/Child helper/AUTO-DIGEST.md'])
        self.assertIn('- Parent: Plain build\n', read(os.path.join(self.root, 'Plain build', 'Child helper', 'AUTO-DIGEST.md')))

class TestFenceTiers(Base):
    WORD = 'Zephyrine'
    TID3 = TestFenceMasking.TID3
    rows = TestFenceMasking.rows
    raw_record = TestFenceMasking.raw_record
    shared_digests = TestFenceMasking.shared_digests

    def local(self, key='11111111'):
        return os.path.join(self.home, '.claude', 'handoffs-private', key)

    def pointer(self):
        return read(os.path.join(self.root, 'private-11111111', 'POINTER.md'))

    def resumed_session(self):
        write(os.path.join(self.root, 'private-11111111', 'RESUMED.md'), '- 2026-11-20 · private (local_dddd4444) · resume\n')
        self.record(TID2, 'private thread 11111111', cwd=self.home, local='local_dddd4444')
        self.transcript(TID2, self.rows(os.path.join(self.home, 'x.md'), text='Next: resumed work notes'))

    def hidden_thread(self, line):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), 'x\n')
        self.fence(line)
        self.record(TID, f'HOME: {self.WORD} plans', cwd=proj, local='local_aaaa1111')
        self.transcript(TID, edits(os.path.join(proj, 'a.md')))
        r = self.run_script('handoff_tree.py', TID, '--create')
        self.assertEqual(r.returncode, 0, r.stderr)
        return proj

    def test_tree_create_with_an_unknown_plain_parent(self):
        other = os.path.join(self.home, 'other')
        write(os.path.join(other, 'PROGRESS.md'), '# p\n')
        self.raw_record(self.TID3, 'Render check', other, 'local_cccc3333', 'Plain parent')
        self.transcript(self.TID3, edits(os.path.join(other, 'c.md')))
        for fence in (None, f'private: {self.WORD}'):
            if fence:
                self.fence(fence)
            r = self.run_script('handoff_tree.py', self.TID3, '--create')
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn('Parent: Plain parent (no record on this machine)', r.stdout)
            self.assertTrue(os.path.isdir(os.path.join(self.root, 'Render check')))

    def test_strict_fence_stays_fenced_after_resume(self):
        self.hidden_thread(self.WORD)
        self.assertIn('Fenced thread', self.pointer(), 'tree --create wrote no POINTER.md')
        self.assertIn('tier: fenced', read(os.path.join(self.local(), '.private-folder')))
        self.resumed_session()
        r = self.run_script('handoff_auto.py', TID2, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.shared_digests(), [])
        self.assertEqual([n for n in os.listdir(self.local()) if n.startswith('AUTO-DIGEST')], [], 'a resumed session copied content of a strict-fenced thread')
        self.assertIn('Fenced thread', self.pointer())
        self.assertIn('(fenced;', self.resume())

    def test_unknown_tier_is_fenced(self):
        write(os.path.join(self.root, 'private-11111111', '.thread-id'), TID + '\n')
        self.resumed_session()
        r = self.run_script('handoff_auto.py', TID2, '--force')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(glob.glob(os.path.join(self.local(), 'AUTO-DIGEST*')))
        self.assertEqual(self.shared_digests(), [])
        self.assertIn('Fenced thread', self.pointer())

    def test_private_tier_still_copies_to_the_local_folder(self):
        self.hidden_thread(f'private: {self.WORD}')
        self.assertIn('tier: private', read(os.path.join(self.local(), '.private-folder')))
        self.resumed_session()
        self.run_script('handoff_auto.py', TID2, '--force')
        self.assertTrue(os.path.isfile(os.path.join(self.local(), 'AUTO-DIGEST-66666666.md')))
        self.assertIn('Private thread', self.pointer())

    def test_resume_lists_every_transcript_oldest_first(self):
        self.hidden_thread(f'private: {self.WORD}')
        rf = os.path.join(self.local(), 'RESUME.md')
        write(rf, read(rf).rstrip('\n') + '\n\nEarlier locations, from the shared POINTER.md before it was cut:\n- `/old/place`\n')
        self.resumed_session()
        first, second = (os.path.join(self.home, '.claude', 'projects', 'proj', t + '.jsonl') for t in (TID, TID2))
        for args in (('handoff_auto.py', TID2, '--force'), ('handoff_tree.py', TID2, '--create')):
            r = self.run_script(*args)
            self.assertEqual(r.returncode, 0, r.stderr)
            text = self.resume()
            self.assertIn(first, text, f'{args[0]} dropped the first transcript')
            self.assertIn(second, text)
            self.assertLess(text.index(first), text.index(second))
            self.assertIn('`/old/place`', text)
            self.assertTrue(text.startswith(f'# HOME: {self.WORD} plans\n'))

    def test_lint_warns_about_short_or_common_terms(self):
        self.fence('private: Art', self.WORD, 'start')
        folder = os.path.join(self.root, 'Plain build')
        os.makedirs(folder)
        out = self.run_script('handoff_lint.py', folder).stdout
        words = os.path.isfile('/usr/share/dict/words')
        self.assertIn(f'{(2 if words else 1)} fence term', out)
        self.assertIn('lines 1, 3' if words else 'line 1)', out)
        self.assertNotRegex(out, '(?i)\\bart\\b|\\bstart\\b', 'lint printed a fence term')
        self.fence(f'private: {self.WORD}', 'Brindlewick')
        self.assertNotIn('fence term', self.run_script('handoff_lint.py', folder).stdout)

    def test_short_term_still_masks_fail_closed(self):
        proj = os.path.join(self.home, 'work', 'proj')
        write(os.path.join(proj, 'PROGRESS.md'), 'x\n')
        self.fence('private: Art')
        self.record(TID, 'Plain build', cwd=proj)
        self.transcript(TID, self.rows(os.path.join(proj, 'charts', 'q3.md'), text='Next: restart the partial render'))
        self.run_script('handoff_auto.py', TID, '--force')
        d = read(os.path.join(self.root, 'Plain build', 'AUTO-DIGEST.md'))
        self.assertIn('Next: [fenced] the [fenced] render', d)
        self.assertNotRegex(d, '(?i)art')
if __name__ == '__main__':
    unittest.main()
