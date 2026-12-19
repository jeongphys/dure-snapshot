"""python3 -I lib/first-lead.test.py — the O3 contract, without a real Hub or pane."""
import importlib.util, io, os, runpy, sys, unicodedata, unittest
from pathlib import Path
from unittest.mock import call, patch

LIB = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('project', LIB / 'project.py')
project = importlib.util.module_from_spec(spec)
spec.loader.exec_module(project)


class FirstLeadTest(unittest.TestCase):
    def setUp(self):
        fixture = runpy.run_path(str(LIB / 'project.test.py'))['Project']()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.call(*fixture.init, '--apply')
        self.fixture = fixture
        env = patch.dict(os.environ, fixture.env, clear=True)
        env.start()
        self.addCleanup(env.stop)
        api = patch.object(project.agent, 'api')
        self.api = api.start()
        self.addCleanup(api.stop)
        self.cmd = ['open', 'admin/demo', '--code', 'XY', '--lead', 'X0', '--kind', 'codex', '--pc', 'test',
                    '--cwd', '/tmp/demo']

    def test_open_posts_and_polls_job(self):
        f = self.fixture
        f.registry.write_text(f.registry.read_text().replace('| 팀장 | 일함 |', '| 총괄 | 일함 |'))
        f.git('commit', '-qam', 'custom duties')
        f.git('push', '-q')
        self.api.side_effect = [(202, {'job': 'abc'}), (200, {'state': 'done', 'steps': []})]
        self.assertEqual(project.main(self.cmd + ['--apply']), 0)
        self.assertEqual(self.api.call_args_list, [
            call('POST', 'agent-open', {'lead': True, 'target': 'X0', 'pc': 'test', 'kind': 'codex',
                 'cwd': '/tmp/demo', 'project': 'XY', 'title': 'demo', 'dept': '기획', 'does': '총괄'}),
            call('GET', 'job?id=abc')])

    def test_no_answer_after_saving_or_during_job_never_reposts(self):
        f = self.fixture
        cmd = f.new[2:] + ['--cwd', '/tmp/demo', '--apply']
        for replies in ([], [(202, {'job': 'abc'})]):
            with self.subTest(accepted=bool(replies)), patch('sys.stderr', new_callable=io.StringIO) as err, \
                    patch('sys.stdout', new_callable=io.StringIO) as out:
                self.api.reset_mock()
                self.api.side_effect = replies + [project.agent.NoAnswer('offline')]
                self.assertEqual(project.main(cmd), 3)
                self.assertEqual(self.api.call_count, len(replies) + 1)
                self.assertEqual(f.git('rev-parse', 'HEAD'), f.git('rev-parse', 'origin/main'))
                self.assertIn('lead: Y0', f.git('show', 'origin/main:research/연구/00-연구.md'))
                self.assertIn('Hub', err.getvalue())
                self.assertIn('볼트에 저장', err.getvalue())
                self.assertIn('창과 job', err.getvalue())
                self.assertIn('같은 인자', err.getvalue())
                if replies:
                    self.assertIn('job abc', out.getvalue())

    def test_nfc_project_and_display_name_in_files_registry_and_request(self):
        f = self.fixture
        cmd = f.new[2:] + ['--title', '새 팀장', '--cwd', '/tmp/demo', '--apply']
        self.api.side_effect = [(202, {'job': 'abc'}), (200, {'state': 'done', 'steps': []})]
        self.assertEqual(project.main([unicodedata.normalize('NFD', s) for s in cmd]), 0)
        self.assertIn('| Y | research/연구 | 연구 |', f.registry.read_text())
        self.assertIn('| Y0 | test | Claude | 새 팀장 |', f.registry.read_text())
        self.assertIn('research/연구/00-연구.md', f.git('ls-files', '-z'))
        self.assertIn('# 연구\n', (f.vault / 'research/연구/00-연구.md').read_text())
        self.assertEqual(self.api.call_args_list[0].args[2]['title'], '새 팀장')
        self.assertIn('이미 등록한 프로젝트입니다.', f.call(*f.new, '--title', '새 팀장', '--apply'))

    def test_cli_loads_hub_only_with_cwd(self):
        f = self.fixture
        self.assertIn('이미 등록한', f.call(f.init[0], 'project', *self.cmd[:-2]))
        for option in (['--cwd', '/tmp/demo'], ['--cwd=/tmp/demo']):
            out = f.call(f.init[0], 'project', *self.cmd[:-2], *option, fail=True)
            self.assertIn('no values', out)
        values = f.home / 'values.env'
        values.write_text(f"DURE_PYTHON='{sys.executable}'\nDURE_ROLE=hub\nDURE_OS=linux\nDURE_ARCH=x86_64\nHERDR_SESSION=test\n")
        f.env['DURE_VALUES_FILE'] = str(values)
        out = f.call(f.init[0], 'project', *self.cmd, '--apply', fail=True)
        self.assertIn('창과 job', out)
        self.assertNotIn('Traceback', out)

    def test_init_refuses_cwd_before_opening(self):
        with self.assertRaisesRegex(SystemExit, '설치 뒤'):
            project.main(['init', *self.cmd[1:], '--apply'])
        self.api.assert_not_called()

    def test_dry_run_or_no_cwd_makes_no_request(self):
        project.main(self.cmd)
        project.main(self.cmd[:-2] + ['--apply'])
        self.api.assert_not_called()

    def test_conflict_returns_two_without_retry(self):
        self.api.return_value = (409, {})
        self.assertEqual(project.main(self.cmd + ['--apply']), 2)
        self.assertEqual(self.api.call_count, 1)

    def test_bad_start_is_rejected_before_saving(self):
        for args in (['--rc', 'new'], ['--cwd', '/tmp/../other'], ['--cwd', '/'], ['--cwd', 'relative']):
            with self.assertRaises(SystemExit):
                project.main(self.cmd + args + ['--apply'])
        self.api.assert_not_called()

    def test_no_request_after_rejected_push(self):
        f = self.fixture
        hook = f.home / 'remote/hooks/pre-receive'
        hook.write_text('#!/bin/sh\nexit 1\n')
        hook.chmod(0o700)
        with self.assertRaises(SystemExit):
            project.main(f.new[2:] + ['--apply', '--cwd', '/tmp/test'])
        self.api.assert_not_called()

    def test_no_request_for_another_projects_symbol(self):
        cmd = self.fixture.new[2:] + ['--cwd', '/tmp/demo', '--apply']
        cmd[cmd.index('Y0')] = 'X99'
        with self.assertRaisesRegex(SystemExit, 'admin/demo'):
            project.main(cmd)
        self.api.assert_not_called()


if __name__ == '__main__':
    unittest.main()
