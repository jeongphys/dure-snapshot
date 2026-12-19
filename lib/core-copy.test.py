"""Run with python3 -I lib/core-copy.test.py. Both repositories live under a temporary directory."""
import fcntl, os, runpy, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

COPY = Path(__file__).with_name('core-copy')


def git(folder, *args):
    return subprocess.check_output(['git', '-C', str(folder), *args]).decode().strip()


class Copy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.repo, self.vault = home / 'dure', home / 'vault'
        self.dest = self.vault / '_dure/core'
        self.personal = self.dest.parent / 'personal'
        for folder in (self.repo, self.vault):
            folder.mkdir()
            git(folder, 'init', '-q')
        for d in ('rules', 'formats', 'templates'):
            (self.repo / 'core' / d).mkdir(parents=True)
            (self.repo / 'core' / d / 'a.md').write_text(d)
        self.old = self.save()
        self.personal.mkdir(parents=True)

    def save(self):
        git(self.repo, 'add', 'core')
        git(self.repo, '-c', 'user.name=test', '-c', 'user.email=t@local', 'commit', '-qm', 'test')
        return git(self.repo, 'rev-parse', 'HEAD')

    def sync(self, mode='apply', fails=False):
        p = subprocess.run([sys.executable, '-I', str(COPY), str(self.repo), str(self.vault), mode],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(p.returncode, int(fails), p.stdout)
        return p.stdout.decode()

    def shell(self, script, **env):
        values = dict(HOME=str(self.repo.parent), PATH=os.environ['PATH'], DURE_HOME=str(self.repo),
                      DURE_VAULT=str(self.vault), DURE_PYTHON=sys.executable, **env)
        return subprocess.run(['/bin/bash', '-c', 'set -euo pipefail\n' + script], env=values,
                              cwd=self.repo, capture_output=True, text=True, timeout=15)

    def test_install_checks_and_applies_the_copy(self):
        (self.repo / 'lib').mkdir()
        (self.repo / 'lib/core-copy').write_bytes(COPY.read_bytes())
        install = (COPY.parents[1] / 'install.sh').read_text()
        step = install[install.index("# The target revision's install"):install.index('# 1 pinned binaries')]
        for mode in ('diff', 'apply'):
            result = self.shell('bad() { exit 1; }\n' + step, OPS=str(self.repo), MODE=mode)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f'{mode:8} _dure/core {self.old[:8]}', result.stdout)
            self.assertEqual(self.dest.exists(), mode == 'apply')
        self.assertEqual((self.dest / 'REVISION').read_text().strip(), self.old)
        self.assertIn(f'{"ok":8} _dure/core {self.old[:8]}', self.sync())

    def test_rollback_warns_and_preserves_edits_on_both_copy_paths(self):
        (self.repo / 'lib').mkdir()
        (self.repo / 'lib/core-copy').write_bytes(COPY.read_bytes())
        git(self.repo, 'add', 'lib')
        current = self.save()
        self.sync()
        edited = self.dest / 'rules/a.md'
        edited.write_text('mine')
        update = COPY.with_name('update.sh').read_text()
        # Run the rollback case only. The fake PC checks out a local commit without restarting Ovis.
        script = '''
D() { git -C "$DURE_HOME" "$@"; }
die() { echo "$*" >&2; exit 1; }
same_place() { return 0; }
back() { D checkout -q "$1"; }
apply_install() { :; }
case rollback in
''' + update[update.index('  rollback)'):update.index('  restart)')] + 'esac\n'
        previous = self.repo.parent / 'previous'
        for rev in (current, self.old):
            with self.subTest(rev=rev):
                previous.write_text(f'DURE_REV={rev}\n')
                result = self.shell(script, PREVIOUS=str(previous), CUR='test')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(git(self.repo, 'rev-parse', 'HEAD'), rev)
                self.assertIn('rules/a.md', result.stderr)
                self.assertIn('경고', result.stderr)
                self.assertEqual(edited.read_text(), 'mine')

    def test_lock_and_second_check_protect_a_late_edit(self):
        self.sync()
        (self.repo / 'core/rules/a.md').write_text('new')
        self.save()
        rename = Path.rename
        def edit_on_rename(path, target):
            if path == self.dest:
                fd = os.open(self.dest.parent, os.O_RDONLY)
                try:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                finally:
                    os.close(fd)
                (path / 'rules/a.md').write_text('late edit')
            return rename(path, target)
        with patch.object(Path, 'rename', edit_on_rename), self.assertRaisesRegex(ValueError, 'rules/a.md'):
            runpy.run_path(str(COPY))['sync'](self.repo, self.vault, True)
        self.assertEqual((self.dest / 'rules/a.md').read_text(), 'late edit')
        self.assertEqual((self.dest / 'REVISION').read_text().strip(), self.old)

    def test_finder_metadata_and_copy_without_personal(self):
        self.dest.mkdir()
        (self.dest / '.DS_Store').touch()
        self.sync()
        self.personal.rmdir()
        (self.dest / 'rules/.DS_Store').touch()
        (self.repo / 'core/rules/a.md').write_text('next')
        new = self.save()
        self.sync()
        self.assertEqual((self.dest / 'REVISION').read_text().strip(), new)
        (self.dest / '.DS_Store').symlink_to(self.dest / 'rules/a.md')
        self.sync(fails=True)

    def test_revision_errors_and_non_regular_source(self):
        self.sync()
        marker = self.dest / 'REVISION'
        marker.write_text('HEAD')
        self.assertIn('REVISION 확인 필요', self.sync(fails=True))
        marker.write_text('0' * len(self.old))
        self.assertEqual(self.sync(fails=True).strip(), '_dure/core · 판 00000000 없음')
        marker.write_text(self.old + '\n')
        (self.repo / 'core/formats/link').symlink_to('a.md')
        self.save()
        self.assertIn('일반 파일만', self.sync(fails=True))
        self.assertEqual(marker.read_text(), self.old + '\n')

    def test_legacy_preview_clean_install_and_unchanged(self):
        self.personal.rmdir()
        self.sync()
        self.assertFalse(self.dest.exists())
        self.personal.mkdir()
        self.sync('diff')
        self.assertFalse(self.dest.exists())
        self.sync()
        self.assertFalse((self.dest / 'templates').exists())
        self.assertEqual(git(self.vault, 'status', '--porcelain'), '')
        marker = self.dest / 'REVISION'
        self.assertEqual(marker.read_text().strip(), self.old)
        before = marker.stat().st_ino
        self.sync()
        self.assertEqual(marker.stat().st_ino, before)

    def test_pinned_update_and_rollback(self):
        self.sync()
        path = self.repo / 'core/rules/a.md'
        path.rename(path.with_name('b.md'))
        new = self.save()
        path.with_name('b.md').write_text('uncommitted')
        self.sync()
        self.assertEqual((self.dest / 'REVISION').read_text().strip(), new)
        self.assertEqual((self.dest / 'rules/b.md').read_text(), 'rules')
        self.assertFalse((self.dest / 'rules/a.md').exists())
        git(self.repo, 'checkout', '-qf', self.old)
        self.sync()
        self.assertEqual((self.dest / 'REVISION').read_text().strip(), self.old)
        self.assertFalse((self.dest / 'rules/b.md').exists())

    def test_manual_edits_are_preserved(self):
        self.sync()
        path = self.dest / 'rules/a.md'
        path.write_text('hand')
        self.sync(fails=True)
        (self.repo / 'core/formats/a.md').write_text('next')
        self.save()
        self.sync(fails=True)
        self.assertEqual(path.read_text(), 'hand')
        path.write_text('rules')
        extra = self.dest / 'extra.md'
        extra.write_text('mine')
        self.sync(fails=True)
        self.assertEqual(extra.read_text(), 'mine')
        extra.unlink()
        path.unlink()
        self.sync(fails=True)
        path.symlink_to(self.repo / 'core/rules/a.md')
        self.sync(fails=True)
        self.assertTrue(path.is_symlink())

    def test_no_unmarked_tracked_or_redirected_destination(self):
        self.dest.symlink_to(self.personal)
        self.sync(fails=True)
        self.dest.unlink()
        self.dest.mkdir()
        (self.dest / 'other').touch()
        self.sync(fails=True)
        (self.dest / 'other').unlink()
        self.sync()
        git(self.vault, 'add', '-f', '_dure/core/REVISION')
        self.sync(fails=True)


if __name__ == '__main__':
    unittest.main()
