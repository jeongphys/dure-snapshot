"""python3 -I lib/personal-paths.test.py — 임시 홈과 로컬 Git 원격만 사용한다."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
OLD, NEW = '_dure', '_dure/personal'
PC = '## 값\n```yaml\nversion: 1\nos: linux\narch: x86_64\nhome: /tmp/here\npython: /usr/bin/python3\n'


class Paths(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.vault = self.home / 'vault'
        self.vault.mkdir()
        self.env = dict(HOME=tmp.name, PATH=os.environ['PATH'], DURE_HOME=str(ROOT), DURE_PC='here',
                        DURE_VAULT=str(self.vault), GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_NOSYSTEM='1')
        self.git('init', '-q', '--bare', '-b', 'main', '../origin.git')
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'test')
        self.git('config', 'user.email', 'test@example.com')
        self.git('remote', 'add', 'origin', '../origin.git')
        self.write('seed', 'seed')
        self.save()

    def call(self, *args, code=0):
        p = subprocess.run(args, cwd=self.vault, env=self.env, text=True, capture_output=True)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout

    def git(self, *args):
        return self.call('git', *args)

    def save(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'notes')
        self.git('push', '-qu', 'origin', 'main')

    def write(self, name, content):
        path = self.vault / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding='utf-8')

    def pc(self, base, name, values):
        self.write(f'{base}/pcs/{name}.md', PC + values + '\n```\n')

    def install_values(self):
        # install의 값과 개인 지시를 읽는 부분만. 실제 서비스·설정·링크 설치 단계는 제외한다.
        install = (ROOT / 'install.sh').read_text()
        script = install[:install.index('# 1 pinned binaries')]
        script += install[install.index('MANAGED_START='):install.index('MANAGED_OLD=')]
        script += '\nprintf "instructions=%s\\n" "$user_text"\n'
        return self.call('/bin/bash', '-c', script, ROOT / 'install.sh', '--apply')

    def test_current_notes_at_the_same_revision_ignore_old_notes(self):
        self.pc(OLD, 'here', 'role: hub\nherdr_session: former')
        self.pc(OLD, 'beta', 'role: member\ntunnel_port: 7318\nsleeps: true')
        self.pc(OLD, 'gamma', 'role: member\ntunnel_port: 7319')
        self.pc(OLD, 'batch', 'role: compute\nvia: here\nssh: former')
        self.write(OLD + '/instructions.md', 'legacy')
        self.pc(NEW, 'here', 'role: hub')
        self.pc(NEW, 'beta', 'role: member\ntunnel_port: 7320')
        self.pc(NEW, 'alpha', 'role: member\ntunnel_port: 7321\nsleeps: true')
        self.pc(NEW, 'batch', 'role: compute\nvia: here\nssh: fresh')
        self.write(NEW + '/instructions.md', 'current')
        self.save()
        self.write(NEW + '/instructions.md', 'local edit')
        self.pc(NEW, 'here', 'role: compute')
        result = self.install_values()
        self.assertIn('instructions=current', result)
        self.assertIn('session=dure', result)
        values = (self.home / '.local/state/dure/values.env').read_text()
        sock = '/tmp/here/.local/run/dure/web.sock'
        self.assertIn(f"DURE_ATTACH_PCS='alpha|7321|{sock} beta|7320|{sock}'", values)
        self.assertIn("DURE_SLEEPING_PCS='alpha'", values)
        self.assertIn("DURE_COMPUTE_PCS='batch|fresh'", values)
        self.assertIn('instructions=current', self.install_values())
        # pc add가 SSH에 닿기 전까지의 검사만 실행한다.
        add = (ROOT / 'lib/pc-add').read_text()
        before_ssh = add[:add.index('# 1 reach it')]
        self.assertIn(f'{NEW}/pcs/alpha.md', self.call('/bin/bash', '-c', before_ssh, 'pc-add', 'alpha'))

    def test_init_writes_new_and_keeps_old(self):
        self.pc(OLD, 'here', 'role: hub')
        self.save()
        self.call('/bin/bash', ROOT / 'lib/init', 'here', self.vault, '--apply')
        self.assertTrue((self.vault / NEW / 'pcs/here.md').exists())
        self.assertTrue((self.vault / OLD / 'pcs/here.md').exists())
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.env['HOME'] = str(self.home / 'second')
        self.call('/bin/bash', ROOT / 'lib/init', 'second', self.vault, '--apply')
        self.assertIn('role: hub', self.git('show', f'origin/main:{NEW}/pcs/second.md'))

    def test_check_repo_reads_current_directory(self):
        self.pc(OLD, 'peer', 'role: member\nssh: oldalias')
        self.pc(OLD, 'oldpc', 'role: member\nssh: otheralias')
        self.pc(NEW, 'peer', 'role: member\nssh: newalias')
        self.pc(NEW, 'here', 'role: hub\nvault_map: extra/path.md')
        self.save()
        self.install_values()
        script = 'source "$DURE_HOME/lib/env.sh"; env | grep "^DURE_VAULT_MAP="'
        self.assertEqual('DURE_VAULT_MAP=extra/path.md\n', self.call('/bin/bash', '-c', script))
        clone = self.home / 'clone'
        self.call('git', 'init', '-q', clone)
        (clone / 'lib').mkdir()
        for rel in ('lib/env.sh', 'versions.env'):
            (clone / rel).write_bytes((ROOT / rel).read_bytes())
        (clone / 'example').write_text('oldalias\nnewalias\notheralias\n')
        self.call('git', '-C', clone, 'add', 'example')
        self.env['DURE_HOME'] = str(clone)
        result = self.call('/bin/bash', ROOT / 'lib/check-repo', code=1)
        self.assertIn('newalias', result)
        self.assertNotIn('otheralias', result)
        self.assertNotIn('oldalias', result)

    def test_registry_map_priority(self):
        def registry():
            return self.call(sys.executable, '-I', '-c',
                             'import runpy,sys; print(runpy.run_path(sys.argv[1])["registry_file"]("."))',
                             ROOT / 'lib/agent.py').strip()
        for path, name in [(OLD + '/map.md', 'old'), (NEW + '/map.md', 'new'), ('custom.md', 'custom')]:
            self.write(path, f'## 지도\n```yaml\nversion: 1\nagents: registry/{name}.md\n```\n')
            if path == 'custom.md':
                self.env['DURE_VAULT_MAP'] = path
            self.assertEqual(registry(), '_dure/agents.md' if name == 'old' else f'registry/{name}.md')
        self.env['DURE_VAULT_MAP'] = 'absent.md'
        self.assertEqual(registry(), '_dure/agents.md')
        del self.env['DURE_VAULT_MAP']
        self.write(NEW + '/map.md', '## 지도\n```yaml\nversion: 1\n```\n')
        self.assertEqual(registry(), '_dure/agents.md')


if __name__ == '__main__':
    unittest.main()
