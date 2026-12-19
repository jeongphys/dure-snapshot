"""python3 -I tools/vault-git/archive.test.py. All remotes are temporary local repositories."""
import os, subprocess, sys, tempfile, unittest
from pathlib import Path

TOOL = Path(__file__).with_name('vault-git')
INDEX = """# archive
## 볼트에서 옮긴 것
| 옛 자리 | archive 자리 | 이어 받은 프로젝트 | 옮긴 날 | 근거 |
|---|---|---|---|---|
| \x60old/실험/\x60 | archive/old/실험/ | research/new | 12-18 | 문서 |
"""


class Guard(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.v = Path(home.name) / 'v'
        self.v.mkdir()
        self.env = dict(HOME=home.name, VAULT=str(self.v), PATH=os.environ['PATH'],
                        GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
        self.git('init', '--bare', '-q', '-b', 'main', '../origin')
        self.git('init', '-q', '-b', 'main')
        self.git('remote', 'add', 'origin', '../origin')
        self.git('config', 'user.name', 'test')
        self.git('config', 'user.email', 'test@invalid')
        self.put('archive/00-archive.md', INDEX)
        self.put('archive/old/실험/one.md', 'keep')
        self.put('old/실험/kept.md', 'existing')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.git('push', '-qu', 'origin', 'main')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.v, env=self.env)

    def put(self, name, content='edit'):
        p = self.v / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding='utf-8')

    def save(self, *paths, reject=False):
        before = self.git('rev-parse', 'HEAD'), self.git('diff', '--cached')
        result = subprocess.run([sys.executable, '-I', str(TOOL), 'save', '-m', 'test', '--', *paths],
                                env=self.env, capture_output=True, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode != 0, reject, result.stdout + result.stderr)
        if reject:
            self.assertEqual(before, (self.git('rev-parse', 'HEAD'), self.git('diff', '--cached')))
        return result.stdout + result.stderr

    def test_archived_edits_new_files_deletions_and_mixed_paths(self):
        old = 'archive/old/실험/one.md'
        self.put(old)
        self.put('ok.md')
        self.assertIn('archive', self.save('ok.md', './archive', reject=True))
        self.save('ok.md')
        self.put('archive/two.md')
        self.save('archive/two.md', reject=True)
        (self.v / old).unlink()
        self.save(old, reject=True)
        self.put('archive/00-archive.md', '# unrelated')
        self.save('.', reject=True)

    def test_index_can_grow_but_does_not_exempt_other_files(self):
        index = 'archive/00-archive.md'
        extra = '| second/ | archive/second/ | project | 12-19 | note |\n'
        self.put(index, INDEX + extra + '\n## 목록\nDrive\n')
        self.put('ok.md')
        self.save(index, 'ok.md')
        self.put('second/new.md')
        self.put(index, INDEX)
        self.assertIn('project', self.save(index, 'second/new.md', reject=True))
        self.put('archive/old/실험/one.md')
        self.assertIn('one.md', self.save('./archive', reject=True))
        self.assertIn('one.md', self.save(index, 'archive/old/실험/one.md', reject=True))

    def test_repair_a_broken_committed_index_with_save(self):
        index = 'archive/00-archive.md'
        for case, broken in [('header', INDEX.replace('옛 자리', 'wrong').encode()),
                             ('row', (INDEX + '| too short |\n').encode()), ('encoding', b'\xff')]:
            with self.subTest(case=case):
                (self.v / index).write_bytes(broken)
                self.git('commit', '-qam', 'broken')
                self.put(index, INDEX)
                other = case + '.md'
                self.put(other)
                self.git('add', other)
                for paths in [(other,), (index, other)]:
                    error = self.save(*paths, reject=True)
                    self.assertIn(index, error)
                    self.assertIn('파일만 먼저 저장', error)
                self.save('./' + index)
                self.assertEqual(self.git('show', 'HEAD:' + index).decode(), INDEX)
                self.assertEqual(self.git('diff', '--cached', '--name-only').decode().strip(), other)
                self.save(other)
                self.put('old/실험/new.md')
                self.assertIn('research/new', self.save('old/실험/new.md', reject=True))

    def test_new_paths_under_old_root_including_staged_and_patterns(self):
        self.put('old/실험/new.md')
        self.assertIn('research/new', self.save('old', reject=True))
        self.save(':(glob)old/**/*.md', reject=True)
        self.git('add', 'old/실험/new.md')
        self.save('old/실험/new.md', reject=True)
        self.put('old/실험/kept.md')
        self.put('old/실험-2/new.md')
        self.save('old/실험/kept.md', 'old/실험-2/new.md')
        self.assertIn(b'new.md', self.git('diff', '--cached', '--name-only'))

    def test_before_the_move_the_old_archive_is_still_maintained(self):
        self.put('archive/00-archive.md', '# archive\n## 목록\n')
        self.git('commit', '-qam', 'before')
        self.put('archive/00-archive.md', '# archive\n## 목록\nmore\n')
        self.put('old/실험/new.md')
        self.save('archive/00-archive.md', 'old/실험/new.md')

    def test_rejects_broken_worktree_index_but_keeps_repair_of_broken_head(self):
        index = 'archive/00-archive.md'
        self.put(index, INDEX.replace('옛 자리', 'broken'))
        self.assertIn('표를 고친 뒤', self.save(index, reject=True))

    def test_nfc_normalizes_path_and_old_location(self):
        # Decomposed filesystem spelling must match the NFC archive-table root.
        self.put('old/실험/new.md')
        self.assertIn('research/new', self.save('old', reject=True))

    def test_worktree_index_pathspecs_and_missing_table(self):
        for path in ('./archive/00-archive.md', 'archive', ':(glob)archive/*.md'):
            for text in (INDEX.replace('옛 자리', 'wrong'), '# removed', INDEX + '| short |\n'):
                with self.subTest(path=path, text=text):
                    self.put('archive/00-archive.md', text)
                    self.save(path, reject=True)

    def test_nfc_normalizes_old_location_in_table(self):
        self.put('archive/00-archive.md', INDEX.replace('실험', '실험'))
        self.save('archive/00-archive.md')
        self.put('old/실험/new.md')
        self.assertIn('research/new', self.save('old', reject=True))

    def test_rebased_rename_is_checked_before_push(self):
        # A remote migration races with an edit of the former live document.
        remote = self.v.parent / 'peer'
        subprocess.check_call(['git', 'clone', '-q', str(self.v.parent / 'origin'), str(remote)], env=self.env)
        def peer(*args):
            return subprocess.check_output(['git', '-C', str(remote), *args], env=self.env)
        peer('config', 'user.name', 'peer')
        peer('config', 'user.email', 'peer@invalid')
        peer('mv', 'old/실험/kept.md', 'archive/old/실험/kept.md')
        peer('commit', '-qm', 'move')
        peer('push', '-q')
        before = peer('rev-parse', 'HEAD')
        self.put('old/실험/kept.md', 'local edit')
        result = subprocess.run([sys.executable, '-I', str(TOOL), 'save', '-m', 'edit', '--', 'old/실험/kept.md'],
                                env=self.env, capture_output=True, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('pull 뒤 archive 표 기준', result.stdout + result.stderr)
        self.assertEqual(self.git('ls-remote', 'origin', 'refs/heads/main').split()[0], before.strip())
        self.assertEqual(self.git('show', 'HEAD:archive/old/실험/kept.md'), b'local edit')
        blocked = self.git('log', '-1', '--format=%h %s').decode().strip()
        self.assertIn('이 경로 때문에 push가 막힌 로컬 커밋:\n' + blocked + '\n', result.stdout)
        # Retrying a save with no new changes must still reject the pending commit.
        result = subprocess.run([sys.executable, '-I', str(TOOL), 'save', '-m', 'retry', '--', 'archive/00-archive.md'],
                                env=self.env, capture_output=True, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode, 2)
        self.assertIn('pull 뒤 archive 표 기준', result.stdout + result.stderr)
        self.assertEqual(self.git('ls-remote', 'origin', 'refs/heads/main').split()[0], before.strip())
        # Another agent's new commit is also kept locally. Name the blocking edit rather than its new HEAD.
        self.put('unrelated.md', 'other work')
        result = subprocess.run([sys.executable, '-I', str(TOOL), 'save', '-m', 'other agent', '--', 'unrelated.md'],
                                env=self.env, capture_output=True, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('이 경로 때문에 push가 막힌 로컬 커밋:\n' + blocked + '\n', result.stdout)
        self.assertIn('이 PC의 다른 저장도 멈춥니다', result.stdout)
        self.assertIn('사용자에게 알리세요', result.stdout)
        self.assertIn('dure vault run -- log --oneline @{upstream}..HEAD', result.stdout)
        self.assertEqual(self.git('log', '-1', '--format=%s').strip(), b'other agent')
        self.assertEqual(self.git('show', 'HEAD:unrelated.md'), b'other work')
        self.assertEqual(self.git('show', 'HEAD:archive/old/실험/kept.md'), b'local edit')
        self.assertEqual(self.git('ls-remote', 'origin', 'refs/heads/main').split()[0], before.strip())


if __name__ == '__main__':
    unittest.main()
