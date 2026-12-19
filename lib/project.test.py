"""python3 -I lib/project.test.py — only temporary vaults with file:// remotes."""
import importlib.util, os, subprocess, tempfile, unicodedata, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.vault = self.home / 'vault'
        self.env = dict(HOME=str(self.home), PATH=os.environ['PATH'], DURE_VAULT=str(self.vault),
                        GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
        self.call('git', 'init', '-q', '--bare', '-b', 'main', 'remote')
        self.call('git', 'config', '--global', 'user.name', 'tester')
        self.call('git', 'config', '--global', 'user.email', 'test@local')
        self.init = [ROOT / 'bin/dure', 'init', 'test', self.vault, '--clone', str(self.home / 'remote'),
                     '--project', 'admin/demo', '--lead', 'X0', '--code', 'XY', '--kind', 'codex']
        self.new = [ROOT / 'bin/dure', 'project', 'open', 'research/연구', '--code', 'AB', '--pc', 'test',
                    '--lead', 'Y0', '--kind', 'claude']
        self.registry = self.vault / '_dure/agents.md'

    def test_first_lead_max_requires_approval_before_project_save(self):
        spec = importlib.util.spec_from_file_location('project', ROOT / 'lib/project.py')
        project = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(project)
        argv = [*self.new[2:], '--cwd', '/work', '--effort', 'max', '--apply']
        with patch.object(project, 'save') as save, patch.object(project.agent, 'vault_dir', return_value=str(self.vault)), \
                patch.object(project.agent, 'api', return_value=(202, {'job': 'abc'})) as api, \
                patch.object(project.agent, 'started', return_value=0):
            with self.assertRaisesRegex(SystemExit, 'effort max는 사용자의 승인이 필요합니다'):
                project.main(argv)
            save.assert_not_called()
            api.assert_not_called()
            self.assertEqual(project.main(argv + ['--max-approved']), 0)
            save.assert_called_once()
            self.assertEqual(api.call_args.args[:2], ('POST', 'agent-open'))
            self.assertIs(api.call_args.args[2]['max_approved'], True)
            self.assertEqual(api.call_args.args[2]['effort'], 'max')

    def call(self, *args, fail=False):
        p = subprocess.run(args, cwd=self.home, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           encoding='utf-8', timeout=20)
        self.assertEqual(p.returncode != 0, fail, p.stdout)
        return p.stdout

    def git(self, *args):
        return self.call('git', '-C', self.vault, *args).strip()

    def test_init_preview_create_repeat_and_add(self):
        preview = self.call(*self.init)
        self.assertIn('빈 볼트를 기준으로', preview)
        self.assertIn('| X | admin/demo | demo |', preview)
        self.assertIn('| X0 | test | Codex | demo | 팀장 | 일함 |', preview)
        self.assertFalse(self.vault.exists())
        self.assertFalse((self.home / '.config/dure').exists())
        self.call(*self.init, '--apply')
        for f in ('CLAUDE.md', 'AGENTS.md', '_dure/personal/map.md', '_dure/personal/pcs/test.md',
                  '_dure/personal/기획/skills/dept-plan/SKILL.md', '_dure/personal/사서/skills/dept-library/SKILL.md',
                  'admin/demo/00-demo.md', 'admin/demo/parts/XY-00_management.md', 'admin/demo/docs/결정.md'):
            self.assertNotIn('{{', self.git('show', 'origin/main:' + f))
        self.assertIn('담당: X0', (self.vault / 'admin/demo/parts/XY-00_management.md').read_text())
        attrs = self.git('-c', 'core.quotePath=false', 'check-attr', 'merge', '--', 'admin/demo/parts/XY-00_management.md',
                         'admin/demo/docs/결정.md', 'archive/admin/demo/parts/XY-00_management.md',
                         'archive/admin/demo/docs/결정.md').splitlines()
        self.assertEqual(attrs, ['admin/demo/parts/XY-00_management.md: merge: union',
                                 'admin/demo/docs/결정.md: merge: union',
                                 'archive/admin/demo/parts/XY-00_management.md: merge: unspecified',
                                 'archive/admin/demo/docs/결정.md: merge: unspecified'])
        self.assertEqual(len(list((self.vault / 'admin/demo/parts').iterdir())), 1)
        self.assertIn('| X0 | test | Codex | demo | 팀장 | 일함 |', self.registry.read_text())
        self.assertIn('| X | admin/demo | demo |', self.registry.read_text())
        before = self.git('rev-parse', 'HEAD')
        repeated = self.call(*self.init, '--apply')
        self.assertIn('이미 등록한 프로젝트입니다.', repeated)
        self.assertNotIn('볼트에 저장됨', repeated)
        preview = self.call(*self.new, '--title', '창 이름')
        self.assertIn('| Y | research/연구 | 연구 |', preview)
        self.assertIn('| Y0 | test | Claude | 창 이름 | 팀장 | 일함 |', preview)
        self.assertNotIn('| X0 |', preview)
        self.assertNotIn('| Y0 |', self.registry.read_text())
        self.assertEqual(before, self.git('rev-parse', 'HEAD'))
        self.call(*self.new, '--apply')
        self.assertEqual(self.registry.read_text().count('| Y | research/연구 | 연구 |'), 1)
        self.assertIn('lead: Y0', self.git('show', 'origin/main:research/연구/00-연구.md'))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.registry.read_text().count('| X0 |'), 1)

    def test_plain_init_reports_problems_and_finishes_step_three(self):
        plain = self.init[:4]
        for mode in ([], ['--apply']):
            out = self.call(*plain, *mode, fail=True)
            self.assertIn('pcs/test.md', out)
            self.assertIn('done (' + ('apply' if mode else 'diff') + '): 1 problem(s)', out)
            self.assertFalse(self.vault.exists())
        self.call(*self.init, '--apply')
        out = self.call(plain[0], 'init', 'different', self.vault, fail=True)
        self.assertIn('pcs/different.md', out)
        self.assertIn('done (diff): 1 problem(s)', out)
        out = self.call(plain[0], 'init', 'different', self.vault, '--apply', fail=True)
        self.assertIn('done (apply): 1 problem(s)', out)
        self.assertFalse((self.vault / '_dure/personal/pcs/different.md').exists())

    def test_init_project_needs_a_clean_start_and_cannot_open_a_window(self):
        out = self.call(*self.init, '--cwd', '/tmp/example', '--apply', fail=True)
        self.assertIn('unknown option --cwd', out)
        self.assertIn('usage: dure init', self.call(*self.init[:6], '--lead', 'X0', fail=True))
        self.assertFalse(self.vault.exists())
        self.call('git', 'clone', '-q', 'remote', self.vault)
        self.assertIn('빈 볼트', self.call(*self.init[:4], fail=True))
        self.assertIn('usage: dure init', self.call(*self.init[:8], fail=True))
        pc = self.home / '.config/dure/pc'
        pc.parent.mkdir(parents=True)
        pc.write_text('other\n')
        self.call(*self.init, '--apply', fail=True)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertFalse(self.registry.exists())

    def test_duplicate_and_bad_paths_leave_files_alone(self):
        self.call(*self.init, '--apply')
        for i, bad in ((3, 'admin/../other'), (3, 'archive/demo'), (5, 'XY'), (7, 'test|other'), (9, 'X0')):
            cmd = self.new.copy()
            cmd[i] = bad
            self.assert_rejected_without_changes(cmd)
        (self.vault / 'research').symlink_to(self.home)
        self.assert_rejected_without_changes(self.new)
        self.assertFalse((self.home / '연구').exists())

    def test_partial_existing_vault_and_dirty_registry(self):
        self.call('git', 'clone', '-q', 'remote', self.vault)
        personal = self.vault / 'AGENTS.md'
        personal.write_text('mine')
        self.call(*self.init, '--apply', fail=True)
        self.assertEqual(personal.read_text(), 'mine')
        self.assertFalse(self.registry.exists())
        personal.unlink()
        self.call(*self.init, '--apply')
        self.registry.write_text(self.registry.read_text() + 'draft')
        self.call(*self.new, '--apply', fail=True)
        self.assertTrue(self.registry.read_text().endswith('draft'))
        self.assertFalse((self.vault / 'research').exists())

    def commit(self):
        self.git('add', '--all')
        self.git('commit', '-qm', 'fixture')
        self.git('push', '-q', 'origin', 'main')

    def snapshot(self):
        files = {}
        for path in self.vault.rglob('*'):
            rel = path.relative_to(self.vault)
            if rel.parts[0] == '.git':
                continue
            if path.is_symlink():
                files[rel] = ('link', os.readlink(path))
            elif path.is_file():
                files[rel] = path.read_bytes()
            elif path.is_dir():
                files[rel] = None
        remote = self.call('git', '--git-dir', self.home / 'remote', 'show-ref').strip()
        return files, self.git('rev-parse', 'HEAD'), self.git('status', '--porcelain'), remote

    def assert_rejected_without_changes(self, cmd):
        before = self.snapshot()
        out = self.call(*cmd, '--apply', fail=True)
        self.assertEqual(self.snapshot(), before)
        return out

    def test_symbol_bound_elsewhere_names_the_folder_before_writing(self):
        self.call(*self.init, '--apply')
        symbol = '| X | admin/demo | demo |'
        text = self.registry.read_text().replace(symbol, symbol + '\n| k | misc/other | other |')
        self.registry.write_text(text)
        self.commit()
        for lead in ('K99', 'K0', 'X0'):
            with self.subTest(lead=lead):
                cmd = self.new[:8] + ['--lead', lead, '--kind', 'codex']
                folder = 'admin/demo' if lead == 'X0' else 'misc/other'
                self.assertIn(folder, self.call(*cmd, fail=True))
                self.assertIn(folder, self.assert_rejected_without_changes(cmd))

    def test_new_symbol_starts_at_zero(self):
        self.call(*self.init, '--apply')
        cmd = self.new[:8] + ['--lead', 'Y1', '--kind', 'claude']
        self.assertIn('Y0', self.assert_rejected_without_changes(cmd))

    def test_existing_project_keeps_its_nonzero_lead(self):
        self.call(*self.init, '--apply')
        for path in (self.registry, self.vault / 'admin/demo/00-demo.md'):
            path.write_text(path.read_text().replace('X0', 'X2'))
        self.commit()
        cmd = self.init.copy()
        cmd[cmd.index('X0')] = 'X2'
        self.assertIn('이미 등록한', self.call(*cmd, '--apply'))

    def test_existing_project_checks_registry(self):
        self.call(*self.init, '--apply')
        self.call(*self.new, '--apply')
        original = self.registry.read_text()
        row = next(line for line in original.splitlines() if line.startswith('| Y0 |'))
        for replacement in ('', row.replace('| test |', '| other |'),
                            row.replace('| Claude |', '| Codex |'),
                            row.replace('| 기획 |', '| 사서 |')):
            with self.subTest(row=replacement):
                self.assertNotEqual(row, replacement)
                self.registry.write_text(original.replace(row + '\n', replacement + '\n' if replacement else ''))
                self.commit()
                self.assert_rejected_without_changes(self.new)
        self.registry.write_text(original)
        self.commit()
        self.assert_rejected_without_changes(self.new + ['--title', '다른 이름'])

    def test_existing_project_checks_first_page(self):
        self.call(*self.init, '--apply')
        self.call(*self.new, '--apply')
        page = self.vault / 'research/연구/00-연구.md'
        original = page.read_text()
        for old, new in (('lead: Y0', 'lead: X0'), ('status: active', 'status: closed')):
            with self.subTest(field=old):
                page.write_text(original.replace(old, new))
                self.commit()
                self.assert_rejected_without_changes(self.new)

    def test_nonempty_project_directory_is_preserved(self):
        self.call(*self.init, '--apply')
        target = self.vault / 'research/연구'
        target.mkdir(parents=True)
        (target / 'draft.md').write_text('mine')
        self.assert_rejected_without_changes(self.new)

    def test_symlink_to_inside_vault_is_rejected(self):
        self.call(*self.init, '--apply')
        target = self.vault / 'misc'
        target.mkdir(exist_ok=True)
        (self.vault / 'research').symlink_to(target, target_is_directory=True)
        self.assert_rejected_without_changes(self.new)

    def test_safe_rejects_symlink_and_escape_paths(self):
        self.vault.mkdir()
        (self.vault / 'inside').mkdir()
        (self.vault / 'link').symlink_to(self.vault / 'inside', target_is_directory=True)
        (self.vault / 'outside').symlink_to(self.home, target_is_directory=True)
        spec = importlib.util.spec_from_file_location('project', ROOT / 'lib/project.py')
        project = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(project)
        self.assertEqual(project.safe(self.vault, 'inside/page.md'), self.vault / 'inside/page.md')
        for name in ('link/page.md', 'outside/page.md', '../page.md', str(self.home / 'page.md')):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                project.safe(self.vault, name)
        self.assertEqual(list((self.vault / 'inside').iterdir()), [])
        self.assertFalse((self.home / 'page.md').exists())

    def test_branch_and_unsynced_commit_are_rejected(self):
        self.call(*self.init, '--apply')
        self.git('switch', '-qc', 'other')
        self.assert_rejected_without_changes(self.new)
        self.git('switch', '-q', 'main')
        (self.vault / 'local.md').write_text('local only')
        self.git('add', 'local.md')
        self.git('commit', '-qm', 'local work')
        self.assert_rejected_without_changes(self.new)

    def test_fast_forward_before_creating_project(self):
        self.call(*self.init, '--apply')
        self.call('git', 'clone', '-q', 'remote', 'peer')
        peer = self.home / 'peer'
        (peer / 'remote.md').write_text('peer work')
        self.call('git', '-C', peer, 'add', 'remote.md')
        self.call('git', '-C', peer, 'commit', '-qm', 'peer work')
        self.call('git', '-C', peer, 'push', '-q', 'origin', 'main')
        remote_before = self.call('git', '-C', peer, 'rev-parse', 'HEAD').strip()
        self.call(*self.new, '--apply')
        self.assertEqual(self.git('rev-parse', 'HEAD^'), remote_before)
        self.assertEqual(self.git('rev-parse', 'HEAD'), self.call('git', '--git-dir', self.home / 'remote',
                                                                  'rev-parse', 'main').strip())
        self.assertEqual(self.git('show', 'origin/main:remote.md'), 'peer work')
        self.assertIn('lead: Y0', self.git('show', 'origin/main:research/연구/00-연구.md'))
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_ignored_project_file_is_rejected_before_writing(self):
        self.call(*self.init, '--apply')
        (self.vault / '.gitignore').write_text('/research/연구/docs/결정.md\n')
        self.commit()
        self.assert_rejected_without_changes(self.new)

    def test_missing_registry_in_committed_vault(self):
        self.call(*self.init, '--apply')
        self.registry.unlink()
        self.commit()
        self.assert_rejected_without_changes(self.new)

    def test_project_open_without_registry_cannot_seed_vault(self):
        self.call('git', 'clone', '-q', 'remote', self.vault)
        (self.vault / 'readme.md').write_text('mine')
        self.commit()
        self.assert_rejected_without_changes(self.new)

    def test_existing_tracked_seed_file_is_preserved(self):
        self.call('git', 'clone', '-q', 'remote', self.vault)
        (self.vault / 'AGENTS.md').write_text('mine')
        self.commit()
        self.assert_rejected_without_changes(self.init)

    def test_existing_ignored_seed_file_is_preserved(self):
        self.call('git', 'clone', '-q', 'remote', self.vault)
        exclude = self.vault / '.git/info/exclude'
        exclude.write_text('/AGENTS.md\n')
        existing = self.vault / 'AGENTS.md'
        existing.write_text('mine')
        self.assertEqual(self.git('status', '--porcelain'), '')
        out = self.call(*self.init, '--apply', fail=True)
        self.assertIn('기존 파일을 그대로 둡니다 · AGENTS.md', out)
        self.assertEqual(existing.read_text(), 'mine')
        self.assertEqual({p.name for p in self.vault.iterdir()}, {'.git', 'AGENTS.md'})
        self.assertEqual(self.call('git', '--git-dir', self.home / 'remote', 'branch').strip(), '')

    def test_unborn_vault_with_unrelated_file(self):
        self.call('git', 'clone', '-q', 'remote', self.vault)
        unrelated = self.vault / 'draft.md'
        unrelated.write_text('mine')
        self.call(*self.init, '--apply', fail=True)
        self.assertEqual(unrelated.read_text(), 'mine')
        self.assertEqual({p.name for p in self.vault.iterdir()}, {'.git', 'draft.md'})
        self.assertEqual(self.call('git', '--git-dir', self.home / 'remote', 'branch').strip(), '')

    def test_second_symbol_for_same_folder_and_failed_push(self):
        self.call(*self.init, '--apply')
        symbol = '| X | admin/demo | demo |'
        folder = unicodedata.normalize('NFD', 'research/연구/')
        rows = f'| Z | research/연구 | 첫째 |\n| y | {folder} | 둘째 |'
        text = self.registry.read_text().replace(symbol, symbol + '\n' + rows)
        lead = next(line for line in text.splitlines() if line.startswith('| X0 |'))
        self.registry.write_text(text.replace(lead, lead + '\n| Y0 | test | Claude | 연구 | 팀장 | 일함 |  |  | 기획 |'))
        self.commit()
        cmd = self.new + ['--apply']
        preview = self.call(*cmd[:-1])
        self.assertNotIn('| Y0 |', preview)
        self.assertNotIn('_dure/agents.md', preview)
        reject = self.home / 'remote/hooks/pre-receive'
        reject.write_text('#!/bin/sh\nexit 1\n')
        reject.chmod(0o700)
        self.call(*cmd, fail=True)
        reject.unlink()
        self.assertIn('볼트에 저장됨', self.call(*cmd))
        self.assertEqual(self.git('rev-parse', 'HEAD'), self.git('rev-parse', 'origin/main'))
        self.assertIn(rows, self.registry.read_text())
        self.assertEqual(self.registry.read_text().count('| Y0 |'), 1)
        self.assertIn('lead: Y0', self.git('show', 'origin/main:research/연구/00-연구.md'))


if __name__ == '__main__':
    unittest.main()
