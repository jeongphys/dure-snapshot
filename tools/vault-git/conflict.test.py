"""python3 -I tools/vault-git/conflict.test.py — shared-copy conflict recovery, using only local remotes."""
import os, re, shlex, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).with_name('vault-git')


class Conflict(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.v = self.root / 'vault'
        self.peer = self.root / 'peer'
        self.origin = self.root / 'origin'
        self.v.mkdir()
        self.env = dict(HOME=str(self.root), VAULT=str(self.v), PATH=os.environ['PATH'],
                        GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
        self.git('init', '--bare', '-q', '-b', 'main', str(self.origin))
        self.git('init', '-q', '-b', 'main')
        self.git('remote', 'add', 'origin', str(self.origin))
        self.git('config', 'user.name', 'shared')
        self.git('config', 'user.email', 'shared@test.invalid')
        for name in ('conflict.md', 'draft.md', 'staged.md', 'delete.md'):
            self.put(name, 'base\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.head()
        self.git('push', '-qu', 'origin', 'main')
        self.git('clone', '-q', str(self.origin), str(self.peer))
        self.git('config', 'user.name', 'peer', where=self.peer)
        self.git('config', 'user.email', 'peer@test.invalid', where=self.peer)

    def git(self, *args, where=None):
        return subprocess.check_output(['git', '-C', str(where or self.v), *args], env=self.env,
                                       stderr=subprocess.PIPE).decode().strip()

    def head(self, where=None):
        return self.git('rev-parse', 'HEAD', where=where)

    def put(self, path, contents, where=None):
        target = (where or self.v) / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(contents, bytes):
            target.write_bytes(contents)
        else:
            target.write_text(contents, encoding='utf-8')

    def local_commit(self, message, *paths):
        self.git('add', '--', *paths)
        self.git('commit', '-qm', message, '--', *paths)
        return self.head()

    def peer_change(self, path='conflict.md', contents='remote\n'):
        self.put(path, contents, where=self.peer)
        self.git('add', '--', path, where=self.peer)
        self.git('commit', '-qm', 'peer edit', where=self.peer)
        self.git('push', '-q', where=self.peer)
        return self.head(self.peer)

    def call(self, *args, code=2):
        result = subprocess.run([sys.executable, '-I', str(TOOL), *args], env=self.env, capture_output=True,
                                encoding='utf-8', timeout=20)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, code, output)
        return output

    def save(self, *paths, code=2, message='[K8@pc] test: save'):
        return self.call('save', '-m', message, '--', *paths, code=code)

    def patch(self, output):
        match = re.search(r'거둘 고침의 패치 · (.+)', output)
        self.assertIsNotNone(match, output)
        path = Path(match[1])
        self.assertEqual(path.parent, self.v / '.git/vault-git-recovery')
        self.assertTrue(path.is_file())
        self.assertEqual(path.stat().st_mode & 0o077, 0)
        return path

    def assert_current(self, remote):
        self.assertEqual(self.head(), remote)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertFalse((self.v / '.git/rebase-merge').exists())

    def test_conflicting_save_keeps_a_complete_patch_then_leaves_pull_to_advance(self):
        remote = self.peer_change()
        self.put('conflict.md', 'own\n')
        self.put('image.bin', b'\x00\xff\x80\x00')
        (self.v / 'delete.md').unlink()
        out = self.save('conflict.md', 'image.bin', 'delete.md')
        patch = self.patch(out)
        self.assertIn('최신을 다시 읽고', out)
        self.assertEqual(self.head(), self.base)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual((self.v / 'conflict.md').read_text(), 'base\n')
        self.assertFalse((self.v / 'image.bin').exists())
        self.assertTrue((self.v / 'delete.md').exists())
        # The patch retains text, binary additions and deletions, even after the original tip is no longer HEAD.
        check = self.root / 'check'
        self.git('clone', '-q', str(self.origin), str(check))
        self.git('checkout', '-q', self.base, where=check)
        self.git('apply', str(patch), where=check)
        self.assertEqual((check / 'conflict.md').read_text(), 'own\n')
        self.assertEqual((check / 'image.bin').read_bytes(), b'\x00\xff\x80\x00')
        self.assertFalse((check / 'delete.md').exists())
        self.call('pull', code=0)
        self.assert_current(remote)
        self.put('conflict.md', 'remote\nown\n')
        self.save('conflict.md', code=0)
        self.assert_current(self.head())

    def test_abort_with_another_staged_edit_keeps_index_and_current_commit(self):
        remote = self.peer_change()
        self.put('conflict.md', 'own\n')
        self.put('draft.md', 'uncommitted draft\n')
        self.put('staged.md', 'staged draft\n')
        self.git('add', 'staged.md')
        self.put('staged.md', 'staged draft and more\n')
        self.put('new.md', 'untracked draft\n')
        out = self.save('conflict.md')
        self.assertIn('stage를 보존했습니다. 커밋은 거두지 않았습니다.', out)
        self.assertIn('작성자와 팀장에게', out)
        self.assertFalse((self.v / '.git/vault-git-recovery').exists())
        self.assertEqual(self.git('show', 'HEAD:conflict.md'), 'own')
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual(self.git('show', ':staged.md'), 'staged draft')
        self.assertEqual((self.v / 'staged.md').read_text(), 'staged draft and more\n')
        self.assertEqual((self.v / 'draft.md').read_text(), 'uncommitted draft\n')
        self.assertEqual((self.v / 'new.md').read_text(), 'untracked draft\n')
        self.assertEqual(self.git('status', '--porcelain'), 'M draft.md\nMM staged.md\n?? new.md')

    def test_recovery_keeps_unstaged_and_untracked_drafts(self):
        remote = self.peer_change()
        self.put('conflict.md', 'own\n')
        self.put('draft.md', 'uncommitted draft\n')
        self.put('new.md', 'untracked draft\n')
        out = self.save('conflict.md')
        self.patch(out)
        self.assertEqual(self.head(), self.base)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual((self.v / 'draft.md').read_text(), 'uncommitted draft\n')
        self.assertEqual((self.v / 'new.md').read_text(), 'untracked draft\n')
        self.assertEqual(self.git('status', '--porcelain'), 'M draft.md\n?? new.md')
        self.call('pull', code=0)
        self.assertEqual(self.head(), remote)
        self.assertEqual(self.git('status', '--porcelain'), 'M draft.md\n?? new.md')

    def test_other_pending_commit_is_never_taken_back_by_save(self):
        self.put('conflict.md', 'other agent\n')
        other = self.local_commit('[K2@pc] test: prior', 'conflict.md')
        remote = self.peer_change()
        self.put('new-own.md', 'own only\n')
        out = self.save('new-own.md')
        patch = self.patch(out).read_text()
        self.assertIn('own only', patch)
        self.assertNotIn('other agent', patch)
        self.assertEqual(self.head(), other)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual((self.v / 'conflict.md').read_text(), 'other agent\n')
        self.assertFalse((self.v / 'new-own.md').exists())
        self.assertIn(other[:7], out)
        self.assertIn('작성자와 팀장에게', out)

    def test_pull_and_save_without_new_commit_never_recover_an_earlier_tip(self):
        self.put('conflict.md', 'first local\n')
        first = self.local_commit('[K8@pc] test: first', 'conflict.md')
        self.put('second.md', 'second local\n')
        second = self.local_commit('[K8@pc] test: second', 'second.md')
        remote = self.peer_change()
        for out in (self.call('pull'), self.save('second.md')):
            self.assertIn(first[:7], out)
            self.assertIn(second[:7], out)
            self.assertIn('작성자와 팀장에게', out)
        self.assertEqual(self.head(), second)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertFalse((self.v / '.git/vault-git-recovery').exists())

    def test_latest_remote_overlapping_another_draft_leaves_that_draft(self):
        self.peer_change()
        remote = self.peer_change('draft.md', 'peer draft change\n')
        self.put('draft.md', 'unsaved local draft\n')
        self.put('conflict.md', 'own\n')
        out = self.save('conflict.md')
        self.patch(out)
        self.assertEqual(self.head(), self.base)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual((self.v / 'draft.md').read_text(), 'unsaved local draft\n')
        self.assertEqual((self.v / 'conflict.md').read_text(), 'base\n')
        self.assertIn('dure vault pull로 최신을 다시 읽고', out)

    def test_fetch_failure_keeps_current_save_for_retry(self):
        self.git('remote', 'set-url', 'origin', str(self.root / 'missing'))
        self.put('conflict.md', 'own\n')
        self.save('conflict.md')
        self.assertNotEqual(self.head(), self.base)
        self.assertEqual(self.git('show', 'HEAD:conflict.md'), 'own')
        self.assertEqual(self.head(self.origin), self.base)
        self.assertFalse((self.v / '.git/vault-git-recovery').exists())

    def test_patch_failure_never_removes_commit(self):
        self.peer_change()
        self.put('.git/vault-git-recovery', 'cannot create a directory here\n')
        self.put('conflict.md', 'own edit\n')
        out = self.save('conflict.md')
        self.assertIn('패치를 보존하지 못해 커밋을 거두지 않았습니다', out)
        self.assertEqual(self.git('show', 'HEAD:conflict.md'), 'own edit')
        self.assertEqual((self.v / 'conflict.md').read_text(), 'own edit\n')

    def test_reset_refuses_an_edit_made_during_patch_backup(self):
        remote = self.peer_change()
        self.put('conflict.md', 'own edit\n')
        # An agent can edit a file while the vault-git lock is held. Simulate that edit during format-patch.
        git = shlex.quote(shutil.which('git'))
        wrapper = self.root / 'bin/git'
        wrapper.parent.mkdir()
        wrapper.write_text(f'''#!/bin/sh
if [ "$3" = format-patch ]; then
    {git} "$@" || exit $?
    printf 'new draft\\n' > "$2/conflict.md"
else
    exec {git} "$@"
fi
''')
        wrapper.chmod(0o700)
        self.env['PATH'] = str(wrapper.parent) + os.pathsep + self.env['PATH']
        out = self.save('conflict.md')
        self.assertIn('own edit', self.patch(out).read_text())
        self.assertIn('커밋을 거두지 않았습니다', out)
        self.assertEqual(self.git('show', 'HEAD:conflict.md'), 'own edit')
        self.assertEqual((self.v / 'conflict.md').read_text(), 'new draft\n')
        self.assertEqual(self.head(self.origin), remote)

    def test_union_merges_parts_and_decisions_without_rework(self):
        attributes = TOOL.parents[2] / 'core/templates/.gitattributes'
        self.put('.gitattributes', attributes.read_bytes())
        part, decisions = 'admin/demo/parts/D-01.md', 'admin/demo/docs/결정.md'
        self.put(part, 'base\n')
        self.put(decisions, 'base\n')
        self.save('.gitattributes', part, decisions, code=0)
        self.git('pull', '--ff-only', where=self.peer)
        for path in (part, decisions):
            self.put(path, 'remote line\n', where=self.peer)
            self.put(path, 'own line\n')
        self.git('commit', '-qam', 'peer edit', where=self.peer)
        self.git('push', '-q', where=self.peer)
        self.save(part, decisions, code=0)
        for path in (part, decisions):
            self.assertEqual(set((self.v / path).read_text().splitlines()), {'own line', 'remote line'})
        self.assert_current(self.head())
        self.assertFalse((self.v / '.git/vault-git-recovery').exists())

    def test_existing_rebase_is_not_aborted_or_committed(self):
        self.peer_change()
        self.put('conflict.md', 'local conflict\n')
        self.local_commit('[K8@pc] test: local', 'conflict.md')
        result = subprocess.run(['git', '-C', str(self.v), 'pull', '--rebase'], env=self.env,
                                capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.v / '.git/rebase-merge').is_dir())
        before = (self.head(), self.git('status', '--porcelain'), (self.v / 'conflict.md').read_bytes())
        self.call('pull')
        self.save('conflict.md')
        self.assertEqual((self.head(), self.git('status', '--porcelain'), (self.v / 'conflict.md').read_bytes()), before)
        self.assertTrue((self.v / '.git/rebase-merge').is_dir())

    def test_conflicting_autostash_after_rebase_does_not_push(self):
        remote = self.peer_change('draft.md', 'remote draft\n')
        self.put('draft.md', 'unsaved draft\n')
        self.put('other.md', 'own edit\n')
        out = self.save('other.md')
        self.assertIn('초안을 되돌리다가 충돌', out)
        self.assertEqual(self.head(self.origin), remote)
        self.assertEqual(self.git('show', 'HEAD:other.md'), 'own edit')
        self.assertTrue(self.git('stash', 'list'))
        before = self.head(), self.git('ls-files', '--unmerged'), (self.v / 'draft.md').read_bytes()
        self.assertIn('해결되지 않은 초안', self.save('draft.md'))
        self.assertEqual((self.head(), self.git('ls-files', '--unmerged'), (self.v / 'draft.md').read_bytes()), before)


if __name__ == '__main__':
    unittest.main()
