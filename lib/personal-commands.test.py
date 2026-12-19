"""개인 명령은 임시 HOME의 볼트에서만 실행해 인자와 종료 상태를 확인한다."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Commands(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.vault = self.home / 'example vault'
        self.commands = self.vault / '_dure/personal/commands'
        self.commands.mkdir(parents=True)
        config = self.home / '.config/dure'
        config.mkdir(parents=True)
        (config / 'vault').write_text(str(self.vault))
        self.env = dict(HOME=str(self.home), PATH=os.environ['PATH'])

    def tool(self, name, directory=None):
        path = (directory or self.commands) / name
        path.write_text('#!' + sys.executable + '\nimport json, os, sys\n'
                        'print(json.dumps([os.environ["DURE_VAULT"], os.environ["DURE_HOME"], sys.argv[1:]]))\n'
                        'sys.exit(7)\n')
        path.chmod(0o755)
        return path

    def call(self, *args, code):
        result = subprocess.run([ROOT / 'bin/dure', *args], env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def test_config_and_literal_arguments(self):
        self.tool('example-command')
        args = ['a b', '', '--value=3', '$(exit 99)']
        result = self.call('example-command', *args, code=7)
        self.assertEqual(json.loads(result.stdout), [str(self.vault), str(ROOT), args])

    def test_explicit_vault_overrides_config(self):
        override = self.home / 'override'
        commands = override / '_dure/personal/commands'
        commands.mkdir(parents=True)
        self.tool('example', commands)
        self.env['DURE_VAULT'] = str(override)
        self.assertEqual(json.loads(self.call('example', code=7).stdout)[0], str(override))

    def test_no_executable_or_path_traversal(self):
        self.tool('outside', self.commands.parent)
        self.tool('disabled').chmod(0o644)
        for cmd in ('missing', 'disabled', '../outside', './outside', 'sub/../../outside'):
            self.assertIn('no command', self.call(cmd, code=2).stderr)

    def test_builtin_precedes_personal_command(self):
        self.tool('help')
        self.assertIn('dure status', self.call('help', code=0).stdout)


if __name__ == '__main__':
    unittest.main()
