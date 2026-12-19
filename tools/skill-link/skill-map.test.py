"""Run with python3 -I tools/skill-link/skill-map.test.py. Only the system skills come from this clone."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

DURE = str(Path(__file__).resolve().parents[2] / 'bin' / 'dure')


class SkillMap(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.root = self.home / '_dure' / 'personal' / '개발' / 'skills'
        self.root.mkdir(parents=True)

    def command(self, *args, status=0):
        env = dict(os.environ, HOME=str(self.home), DURE_VAULT=str(self.home))
        p = subprocess.run([DURE, 'skills', *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           encoding='utf-8', timeout=10)
        self.assertEqual(p.returncode, status, p.stderr)
        return p.stdout + p.stderr

    def skill(self, folder, description, info=None, name=None, dept=None):
        root = self.root if not dept else self.home / '_dure' / 'personal' / dept / 'skills'
        path = root / folder
        path.mkdir(parents=True)
        (path / 'SKILL.md').write_text(f'---\nname: {name or folder}\ndescription: {description}\n'
                                       'metadata:\n  name: nested\n---\nbody\n', encoding='utf-8')
        if info is not None:
            (path / 'dure.yml').write_text(info, encoding='utf-8')
        return path

    def test_archive_is_not_a_skill_source_even_through_a_link(self):
        old = self.home / 'archive/old'
        old.mkdir(parents=True)
        (old / 'SKILL.md').write_text('---\nname: former\ndescription: hidden\n---\n', encoding='utf-8')
        (self.root / 'former').symlink_to(old)
        self.assertNotIn('former ·', self.command('map'))
        self.command('link', '--apply')
        self.assertFalse((self.home / '.codex/skills/former').is_symlink())

    def test_legacy_is_not_discovered_and_links_move(self):
        legacy = self.home / '_dure/skills'
        legacy.mkdir(parents=True)
        (legacy / 'ignored').mkdir()
        (legacy / 'ignored/SKILL.md').write_text('---\nname: ignored\ndescription: old\n---\n')
        new = self.skill('humanize-korean', 'new')
        (new / 'agents').mkdir()
        base = self.home / '.claude/agents'
        base.mkdir(parents=True)
        for name in ('humanize-diagnostician.md', 'humanize-finalizer.md', 'humanize-monolith.md'):
            (new / 'agents' / name).write_text('agent')
            (base / name).symlink_to(legacy / 'humanize-korean/agents' / name)
        (base / 'unrelated.md').symlink_to('/missing/custom.md')
        (base / 'ordinary.md').write_text('keep')
        self.command('link', '--apply')
        self.assertNotIn('ignored ·', self.command('map'))
        for name in ('humanize-diagnostician.md', 'humanize-finalizer.md', 'humanize-monolith.md'):
            self.assertTrue((base / name).samefile(new / 'agents' / name))
        self.assertEqual(os.readlink(base / 'unrelated.md'), '/missing/custom.md')
        self.assertEqual((base / 'ordinary.md').read_text(), 'keep')

    def test_only_department_folders_and_removed_links(self):
        skill = self.skill('dept-dev', 'new', dept='개발')
        self.assertNotIn('읽지 못함', self.command('map'))
        self.command('link', '--apply')
        dest = self.home / '.codex/skills'
        self.assertTrue((dest / 'dept-dev').samefile(skill))
        custom = self.home / '_dure/personal/개발/work/custom'
        (dest / 'custom').symlink_to(custom)
        skill.parents[1].rename(self.home / 'gone')
        self.command('link', '--apply')
        self.assertFalse((dest / 'dept-dev').is_symlink())
        self.assertEqual(os.readlink(dest / 'custom'), str(custom))

    def test_system_precedes_both_locations(self):
        self.skill('notify', 'shadow', dept='사서')
        out = self.command('link', '--apply', status=1)
        self.assertIn('/personal/', out)
        self.assertNotIn(str(self.root / 'notify'), out)
        self.assertTrue((self.home / '.codex/skills/notify').samefile(Path(DURE).parents[1] / 'skills/notify'))
        self.assertNotIn('shadow', self.command('map'))

    def install_skills(self, mode):
        # Run only agy's manifest and the skill link steps, never the PC installer.
        script = (Path(DURE).parents[1] / 'install.sh').read_text(encoding='utf-8')
        steps = script[script.index('  AGY_SKILLS='):].split('\nfi\n', 1)[0]
        steps += '\n' + script[script.index('realpath_of()'):script.index('# The lines every agent')]
        env = dict(os.environ, HOME=str(self.home), DURE_VAULT=str(self.home), DURE_HOME=str(Path(DURE).parents[1]),
                   OPS=str(Path(DURE).parents[1]), DURE_PYTHON=sys.executable, STAMP='1')
        prefix = 'set -eu -o pipefail\nsay() { echo "$@"; }\ntodo() { [ "$MODE" = apply ]; }\nbad() { echo "$@"; exit 1; }\n'
        result = subprocess.run(['/bin/bash', '-c', prefix + steps], env=dict(env, MODE=mode),
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout)
        return result.stdout

    def test_install_skips_missing_legacy_links_when_system_links_are_present(self):
        self.command('link', '--apply')
        legacy = self.home / '_dure/skills/legacy-only'
        legacy.mkdir(parents=True)
        (legacy / 'SKILL.md').write_text('---\nname: legacy-only\ndescription: old\n---\n')
        out = self.install_skills('apply')
        self.assertIn('ok system and department skills linked for Claude and Codex', out.splitlines())
        for tool in ('.claude', '.codex'):
            self.assertFalse((self.home / tool / 'skills/legacy-only').is_symlink())

    def test_install_detects_cleanup_with_existing_skill_links(self):
        self.command('link', '--apply')
        new = self.skill('humanize-korean', 'new')
        (new / 'agents').mkdir()
        (new / 'agents/example.md').write_text('agent')
        self.command('link', '--apply')
        agents = self.home / '.claude/agents'
        agents.mkdir()
        old = self.home / '_dure/skills'
        agent = agents / 'example.md'
        agent.symlink_to(old / 'humanize-korean/agents/example.md')
        stale = self.home / '.codex/skills/team-gone'
        stale.symlink_to(old / 'team-gone')
        manifest = self.home / '.gemini/config/skills.json'
        manifest.parent.mkdir(parents=True)
        entries = [{'path': str(old)}, {'path': str(new.parent)}, {'path': '/custom'}]
        manifest.write_text(json.dumps({'entries': entries}))
        preview = self.install_skills('diff')
        self.assertNotIn('ok system and department skills linked', preview)
        self.assertEqual(json.loads(manifest.read_text())['entries'], entries)
        self.assertTrue(stale.is_symlink())
        self.assertFalse(agent.exists())
        self.install_skills('apply')
        self.assertTrue(agent.samefile(new / 'agents/example.md'))
        self.assertFalse(stale.is_symlink())
        self.assertNotIn({'path': str(old)}, json.loads(manifest.read_text())['entries'])
        self.assertIn({'path': str(new.parent)}, json.loads(manifest.read_text())['entries'])

    def test_install_with_existing_system_links_and_agy_manifest(self):
        self.command('link', '--apply')
        new = self.skill('dept-test', 'new', dept='자료 조사')
        manifest = self.home / '.gemini/config/skills.json'
        manifest.parent.mkdir(parents=True)
        keep = {'path': '/custom', 'tag': 'mine'}
        manifest.write_text(json.dumps({'entries': [keep], 'other': True}), encoding='utf-8')
        for mode in ('diff', 'apply', 'apply'):
            self.install_skills(mode)
            data = json.loads(manifest.read_text(encoding='utf-8'))
            self.assertTrue(data['other'])
            self.assertIn(keep, data['entries'])
            paths = [item['path'] for item in data['entries']]
            self.assertEqual(sum(Path(p).is_dir() and Path(p).samefile(new.parent) for p in paths), int(mode == 'apply'))
            for tool in ('.claude', '.codex'):
                self.assertEqual((self.home / tool / 'skills/dept-test').is_symlink(), mode == 'apply')
        self.assertIn(str(new.parent), paths)

    def test_old_metadata_and_options_rejected(self):
        self.skill('old-team', 'old', 'title: 옛것\nscope: 부서\nteam: 개발')
        self.skill('old-scope', 'old', 'title: 옛것\nscope: 팀\ndept: 개발')
        out = self.command('map')
        self.assertIn('old-team/dure.yml ·', out)
        self.assertIn('old-scope/dure.yml ·', out)
        self.command('map', '--team', '개발', status=2)
        self.command('map', '--scope', '부장', status=2)

    def test_new_skill_before_and_after_adding_its_map_entry(self):
        self.assertNotIn('from-file', self.command('map'))
        path = self.skill('folder', "'It''s SKILL.md: first sentence. More.'", name="'from-file'")
        self.assertIn("주인 없음\n  from-file · It's SKILL.md: first sentence. More.\n", self.command('map'))
        (path / 'dure.yml').write_text('title: 시험\nscope: 부서\ndept:\n', encoding='utf-8')
        self.assertIn("부서를 아직 정하지 않음\n    from-file · 시험 · It's SKILL.md: first sentence. More.\n",
                      self.command('map'))
        self.assertFalse((self.home / '.codex').exists())
        self.assertFalse((self.home / '.claude').exists())

    def test_preview_at_word_boundaries(self):
        prefix = '부장 스킬. ' + '한글 ' * 29 + '업무'
        self.assertEqual(len(prefix), 96)
        exact = prefix + ' 테스트'
        self.skill('exact', exact)
        self.skill('after', exact + ' 계속')
        self.skill('inside', prefix + ' 프로젝트를 맡을 때 사용.')
        self.skill('unbroken', '가' * 101)
        out = self.command('map')
        self.assertIn('exact · ' + exact + '\n', out)
        self.assertIn('after · ' + exact + '…\n', out)
        self.assertIn('inside · ' + prefix + '…\n', out)
        self.assertIn('unbroken · ' + '가' * 100 + '…\n', out)
        full = self.command('map', '--full')
        self.assertIn('inside · ' + prefix + ' 프로젝트를 맡을 때 사용.\n', full)
        self.assertIn('unbroken · ' + '가' * 101 + '\n', full)

    def test_multiline_and_full(self):
        for n, marker in enumerate(['>', '>-', '|']):
            self.skill('wrap' + str(n), marker + '\n  First\n  sentence.\n\n  More: detail.',
                       'title: "여러 줄"\nscope: 부서\ndept: 연구\nsource: https://example.org/a: MIT')
        short = self.command('map', '--dept', '연구')
        self.assertEqual(short.count(' · 여러 줄 · First sentence. More: detail.\n'), 3)
        full = self.command('map', '--dept', '연구', '--full')
        self.assertEqual(full.count('First sentence. More: detail. · https://example.org/a: MIT\n'), 3)
        self.assertNotIn('nested', full)
        self.assertNotIn('body', full)

    def test_discovery_matches_links(self):
        self.skill('.hidden', 'hidden')
        self.skill('_skip', 'skip')
        self.skill('notify', 'shadow')
        self.skill('normal', r'"Use \"quotes\". Next."')
        (self.root / '00-skills.md').write_text('no-index', encoding='utf-8')
        out = self.command('map')
        self.assertIn('겹침 · notify', out)
        self.assertIn('notify · 알림', out)
        self.assertIn('normal · Use "quotes". Next.\n', out)
        for word in ('hidden', 'skip', 'shadow', 'no-index'):
            self.assertNotIn(word, out)
        link = self.command('link', status=1)
        self.assertIn('겹침  notify', link)
        self.assertIn('볼트 1): normal', link)

    def test_errors_leave_readable_skills_visible(self):
        (self.root / 'empty').mkdir()
        (self.skill('broken', 'x') / 'SKILL.md').write_bytes(b'---\n\xff')
        self.skill('bad-name', 'text', name="''")
        self.skill('bad-yml', 'text', 'scope: unknown')
        (self.skill('bad-file', 'text') / 'dure.yml').mkdir()
        self.skill('good', 'visible.')
        out = self.command('map')
        for reason in ('empty/SKILL.md', 'broken/SKILL.md', 'bad-name/SKILL.md · name 없음', 'bad-yml/dure.yml · scope'):
            self.assertIn(reason, out)
        self.assertIn('bad-yml · text', out)
        self.assertIn('bad-file/dure.yml · 일반 파일이 아님', out)
        self.assertIn('good · visible.', out)

    def test_missing_vault_skills_folder(self):
        out = self.command('map')
        self.assertIn('notify · 알림', out)
        self.assertNotIn('읽지 못함', out)


if __name__ == '__main__':
    unittest.main()
