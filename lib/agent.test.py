#!/usr/bin/env -S python3 -I
"""agent.test.py - what an agent is in charge of (agent.py duties, duty_text) on a vault made for the test; the
registry's rows turned to 쉼 and 일함 (set_state, agent rest and wake) and saved under the vault lock (edit_registry)
on git repositories made for the test, never the real vault.
Run: python3 -I lib/agent.test.py"""
import argparse, importlib.util, io, json, os, subprocess, sys, tempfile, threading, unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('agent', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'agent.py'))
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)

HOME = """---
type: project
status: active
owner: A1@pc1
group: admin
code: TP
lead: A1
---
# tproj
"""

PART = """---
type: part
status: {status}
owner: {owner}
part: TP-01
---
# TP-01 first

## 작업
- [x] done one
  - 담당: B2
- [ ] the board
  - 상태: 진행 중
  - 담당: A1, B2
  - 메모:
    - 담당: C3
- [ ] [[some-note|linked]] name
  - 요약: x
  - 담당: `B2`
- [ ] nobody's
  - 담당: 없음

## 사용자 결정 대기
- 담당: C3
"""


MANAGEMENT = 'admin/tproj/parts/TP-00_management.md'
STANDING = """---
type: part
standing: true
status: active
owner: A1@pc1
part: TP-00
---
## 작업
- [ ] 부서에 알리기
  - 요약: 알게 된 것이 있을 때
  - 담당: A1, B2, C3
  - 메모:
    - 담당: Z9
- [ ] 자료 관리
  - 담당: A1, B2, C3

## 부서에 알릴 것
- (12-18) 첫째 · 개발 · A1
  - 메모
- (12-18) 둘째 · 기획 · C3

## 잔일
- 나중에
"""


class Duties(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.vault = self.dir.name

    def tearDown(self):
        self.dir.cleanup()

    def write(self, rel, text, raw=False):
        path = os.path.join(self.vault, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(text if raw else text.encode('utf-8'))

    def project(self, status='active', owner='A1@pc1'):
        self.write('admin/tproj/00-tproj.md', HOME)
        self.write('admin/tproj/parts/TP-01_first.md', PART.format(status=status, owner=owner))

    def test_archive_never_assigns_work_or_supplies_the_registry(self):
        from unittest.mock import patch
        self.write('archive/tproj/00-tproj.md', HOME)
        self.write('archive/tproj/parts/TP-00.md', STANDING)
        self.assertEqual(agent.duties(self.vault, 'A1'), ([], [], []))
        os.symlink(os.path.join(self.vault, 'archive'), os.path.join(self.vault, 'via'))
        self.assertEqual(agent.duties(self.vault, 'A1'), ([], [], []))
        self.write('_dure/personal/map.md', 'agents: archive/agents.md\n')
        self.write('archive/agents.md', '## 에이전트\n| 코드 | PC |\n|---|---|\n| A1 | x |\n')
        self.assertEqual(agent.registry_rows(self.vault), ([], []))
        self.write('archive/map.md', 'agents: _dure/agents.md\n')
        for path in ('archive/map.md', '../map.md', '/tmp/map.md'):
            with patch.dict(os.environ, DURE_VAULT_MAP=path), self.assertRaises(SystemExit):
                agent.registry_file(self.vault)

    def test_legacy_map_is_not_read(self):
        self.write('_dure/map.md', 'agents: archive/agents.md\n')
        self.assertEqual(agent.registry_file(self.vault), '_dure/agents.md')

    def test_reads_current_parts_only(self):
        self.project()
        current = PART
        self.write('admin/tproj/parts/TP-01_first.md', current.format(status='done', owner='A1'))
        self.write('admin/tproj/parts/TP-02_new.md', current.format(status='active', owner='C3'))
        self.write('admin/tproj/bundles/TP-03_old.md', PART.format(status='active', owner='C3'))
        owned = agent.duties(self.vault, 'C3')[1]
        self.assertEqual([p for p, _, _ in owned], ['admin/tproj/parts/TP-02_new.md'])
        text = agent.duty_text(self.vault, 'B2')
        self.assertNotIn('TP-01_first', text)
        self.assertEqual(text.count('the board'), 1)

    def test_new_member_reads_parts_and_dept(self):
        from unittest.mock import patch
        task = dict(name=agent.REPORT_TASK, done=False, owners=['N9'])
        part = dict(path='new', standing=True, open=True, tasks=[task])
        project = dict(parts=[part, dict(part, path='regular', standing=False)])
        row = dict(code='N9', dept='기획')
        board = dict(groups=[dict(projects=[project])], agents=[row])
        with patch.object(agent, 'api', return_value=(200, board)):
            self.assertEqual(agent.new_member_report('N9'), (['new'], '기획'))
            row['team'] = '사서'
            project['bundles'] = [dict(part, path='old')]
            self.assertEqual(agent.new_member_report('N9'), (['new'], '기획'))
            project['parts'] = [dict(part, path='archive/old/parts/old.md')]
            self.assertEqual(agent.new_member_report('N9'), ([], '기획'))
            del project['parts']
            del row['dept']
            self.assertEqual(agent.new_member_report('N9'), ([], None))

    def test_board_wait_is_short_for_unix_and_tcp_without_changing_the_default(self):
        from unittest.mock import patch
        for endpoint in ('unix:/unused', 'tcp:127.0.0.1:7317'):
            with self.subTest(endpoint=endpoint), patch.object(agent, 'ENDPOINT', endpoint), \
                    patch.dict(os.environ, DURE_NO_TOKEN='1'), patch.object(agent.socket, 'socket') as sock:
                sock.return_value.connect.side_effect = TimeoutError()
                self.assertEqual(agent.new_member_report('N9'), ([], None))
                sock.return_value.settimeout.assert_called_with(3)
                self.assertEqual(agent.connection().timeout, agent.TIMEOUT)

    def test_user_decision_waiting_rule_for_all_leads_and_part_owners(self):
        self.project(owner='D4')
        rule = '사용자의 답을 기다리며 멈출 때는 먼저 그 파트의 사용자 결정 대기에 한 줄 적고, 답이 오면 지운다.'
        for kind in ('Claude', 'Codex', 'agy'):
            self.write('_dure/agents.md', '## 에이전트\n| 코드 | 종류 | 부서 |\n|---|---|---|\n'
                       f'| A1 | {kind} | 기획 |\n| D4 | {kind} | 기획 |\n| B2 | {kind} | 개발 |\n')
            with self.subTest(kind=kind):
                self.assertIn(rule, agent.duty_text(self.vault, 'A1'))
                self.assertIn(rule, agent.duty_text(self.vault, 'D4'))
                self.assertNotIn(rule, agent.duty_text(self.vault, 'B2'))

    def test_startup_reads_current_department_column_and_metadata(self):
        self.team()
        self.write('_dure/agents.md', '## 에이전트\n| 코드 | 팀 | 부서 | 종류 |\n|---|---|---|---|\n| B2 | 영상 | 개발 | Claude |\n')
        self.write('_dure/personal/개발/skills/how/dure.yml', 'title: 새 스킬\nscope: 부서\ndept: 개발\n')
        self.assertIn('개발 부서 · alpha, beta', agent.duty_text(self.vault, 'B2'))

    def test_lead_and_owner(self):
        self.project()
        self.assertEqual(agent.duty_text(self.vault, 'A1'),
                         '[두레 맡은 일, 경로는 볼트 기준] A1은 tproj(TP)의 팀장이다. 첫 장: admin/tproj/00-tproj.md\n'
                         '파트장으로 맡은 열린 파트: admin/tproj/parts/TP-01_first.md\n' + agent.DUTY_RULE + '\n' + agent.LEAD_SKILLS + '\n' + agent.WAIT_RULE.format(code='A1'))

    def test_owner_only(self):
        self.project(owner='D4@pc2')
        self.assertEqual(agent.duty_text(self.vault, 'D4'),
                         '[두레 맡은 일, 경로는 볼트 기준] D4가 파트장으로 맡은 열린 파트: admin/tproj/parts/TP-01_first.md\n'
                         '팀원이 더 필요하면 팀장 A1에게 요청한다. 팀원은 팀장이 연다.\n' + agent.DUTY_RULE)

    def test_owner_contacts_follow_open_projects_and_not_the_number_of_parts(self):
        self.project(owner='D4')
        self.write('admin/tproj/parts/TP-02.md', PART.format(status='active', owner='D4'))
        self.write('admin/other/00-other.md', HOME.replace('lead: A1', 'lead: V0@pc2').replace('code: TP', 'code: NV'))
        self.write('admin/other/parts/NV-02.md', PART.format(status='active', owner='D4'))
        text = agent.duty_text(self.vault, 'D4')
        self.assertIn('해당 프로젝트의 팀장(NV V0, TP A1)에게 요청한다.', text)
        self.assertEqual(text.count('팀원이 더 필요하면'), 1)
        self.assertEqual(agent.part_contact(agent.duties(self.vault, 'D4')[1], 'nv'), '팀장 V0')
        self.write('admin/other/parts/NV-02.md', PART.format(status='done', owner='D4'))
        self.assertIn('팀장 A1에게 요청한다.', agent.duty_text(self.vault, 'D4'))
        self.write('admin/tproj/00-tproj.md', HOME.replace('lead: A1', ''))
        self.assertNotIn('요청한다', agent.duty_text(self.vault, 'D4'))

    def test_named_on_tasks_only(self):
        self.project()
        # B2: the open tasks only, a link by its alias, code in backticks; C3 is only under 메모 and in another section
        self.assertEqual(agent.duty_text(self.vault, 'B2'),
                         '[두레 맡은 일, 경로는 볼트 기준] B2가 담당인 작업: the board, linked name — admin/tproj/parts/TP-01_first.md\n'
                         + agent.MEMBER_QUESTION_RULE)
        self.assertEqual(agent.duty_text(self.vault, 'C3'), '')

    def test_question_rule_for_members_even_without_tasks(self):
        self.project(owner='D4')
        home = HOME + '## 팀원\n| 팀원 | 부서 |\n|---|---|\n| E5 | 개발 |\n| D4 | 기획 |\n'
        self.write('admin/tproj/00-tproj.md', home)
        self.team()
        rule = agent.MEMBER_QUESTION_RULE
        for code in ('B2', 'E5'):
            self.assertIn(rule, agent.duty_text(self.vault, code))
        for code in ('A1', 'D4', 'C3'):
            self.assertNotIn(rule, agent.duty_text(self.vault, code))
        # A member who becomes a part owner elsewhere may ask questions until that part closes.
        self.write('admin/other/00-other.md', HOME.replace('lead: A1', 'lead: V0'))
        self.write('admin/other/parts/TP-01.md', PART.format(status='active', owner='B2'))
        self.assertNotIn(rule, agent.duty_text(self.vault, 'B2'))
        self.write('admin/other/parts/TP-01.md', PART.format(status='done', owner='B2'))
        self.assertIn(rule, agent.duty_text(self.vault, 'B2'))
        self.write('admin/tproj/parts/TP-01_first.md', PART.format(status='done', owner='D4'))
        self.assertIn(rule, agent.duty_text(self.vault, 'D4'))
        self.assertNotIn(rule, agent.duty_text(self.vault, 'B2'))
        self.write('admin/tproj/00-tproj.md', home.replace('status: active', 'status: closed'))
        self.assertNotIn(rule, agent.duty_text(self.vault, 'E5'))

    def test_question_rule_at_startup_for_each_engine(self):
        self.project()
        # Newly opened members can be named only on the report task, withheld from assigned work.
        self.write(MANAGEMENT, STANDING.replace('A1, B2, C3', 'A1, N9', 1))
        rule = agent.MEMBER_QUESTION_RULE
        for kind in ('Claude', 'Codex', 'agy'):
            with self.subTest(kind=kind):
                self.write('_dure/agents.md', '## 에이전트\n| 코드 | 부서 | 종류 |\n|---|---|---|\n'
                           f'| N9 | 개발 | {kind} |\n')
                with patch.dict(os.environ, DURE_PC_NAME='pc1', DURE_VAULT=self.vault, CLAUDE_CODE_ENTRYPOINT='cli'), \
                        patch.object(agent, 'api', return_value=(200, {'notices': []})), \
                        patch.object(agent, 'own_code', return_value='N9'), \
                        patch.object(agent, 'TIMEOUT', 3), patch('sys.stdout', new_callable=io.StringIO) as out:
                    if kind == 'Claude':
                        with patch('sys.stdin', io.StringIO('{"hook_event_name":"SessionStart"}')):
                            self.assertEqual(agent.notices_hook(), 0)
                        text = json.loads(out.getvalue())['hookSpecificOutput']['additionalContext']
                    else:
                        self.assertEqual(agent.show_notices(argparse.Namespace(hook=False, agent='N9', all=False)), 0)
                        text = out.getvalue()
                    self.assertEqual(text.count(rule), 1)

    def test_lead_named_on_a_task_of_anothers_part(self):
        self.project(owner='D4@pc2')
        self.assertEqual(agent.duty_text(self.vault, 'A1'),
                         '[두레 맡은 일, 경로는 볼트 기준] A1은 tproj(TP)의 팀장이다. 첫 장: admin/tproj/00-tproj.md\n'
                         '담당인 작업: the board — admin/tproj/parts/TP-01_first.md\n' + agent.DUTY_RULE + '\n' + agent.LEAD_SKILLS + '\n' + agent.WAIT_RULE.format(code='A1'))

    def test_lead_skills_once_for_all_projects_even_on_codex(self):
        self.project(status='closed')
        self.write('admin/other/00-other.md', HOME)
        self.registry('Codex')
        text = agent.duty_text(self.vault, 'A1')
        self.assertIn('admin/other/00-other.md', text)
        self.assertEqual(text.count('팀장이 일하는 법은 스킬 lead에서, 팀원이 쓸 수 있는 스킬은 dure skills map에서 본다.'), 1)
        self.assertEqual(text.count(agent.WAIT_RULE.format(code='A1')), 1)

    def registry(self, kind_a1, kind_b2='Claude'):
        self.write('_dure/agents.md', '## 에이전트\n\n| 코드 | PC | 종류 | 표시 이름 |\n|---|---|---|---|\n'
                   f'| A1 | pc1 | {kind_a1} | a |\n| B2 | pc1 | {kind_b2} | b |\n')

    def team(self):
        self.write('_dure/agents.md', """## 에이전트
| 코드 | 부서 | 종류 |
|---|---|---|
| A1 | 개발 | Claude |
| B2 | 개발 | Codex |
| C3 | 개발 | Claude |
| D4 | | Codex |
| E5 | 영상 | Codex |
""")
        for folder, name, scope, team in [('tool', 'beta', '부서', '개발'), ('how', 'alpha', '부서', '개발'),
                                          ('other', 'other', '부서', '사서'), ('all', 'all', '공용', '개발'),
                                          ('planning', 'planning', '부서', '기획'), ('bad', 'bad', '?', '개발')]:
            path = f'_dure/personal/{team}/skills/{folder}/'
            self.write(path + 'SKILL.md', f'---\nname: {name}\ndescription: 설명\n---\n')
            self.write(path + 'dure.yml', f'title: 이름\nscope: {scope}\ndept: "{team}"\n')

    def test_team_line_without_tasks_and_with_assignments_except_for_leads(self):
        self.project()
        lead = agent.duty_text(self.vault, 'A1')
        member = agent.duty_text(self.vault, 'B2')
        self.team()
        line = '개발 부서 · alpha, beta · 공용 스킬은 누구나 쓴다.'
        self.assertEqual(agent.duty_text(self.vault, 'A1'), lead)
        self.assertEqual(agent.duty_text(self.vault, 'B2'), member + '\n' + line)
        self.assertEqual(agent.duty_text(self.vault, 'c3'), '[두레 맡은 일, 경로는 볼트 기준] ' + line)
        self.assertEqual(agent.duty_text(self.vault, 'D4'), '')
        self.assertTrue(agent.duty_text(self.vault, 'E5').endswith('영상 부서 · 등록된 스킬 없음 · 공용 스킬은 누구나 쓴다.'))

    def test_department_skills_at_startup(self):
        self.team()
        path = '_dure/personal/개발/skills/how/'
        self.write(path + 'SKILL.md', '---\nname: dept-dev\ndescription: 설명\n---\n')
        self.write(path + 'dure.yml', 'title: 개발\nscope: 부서\ndept: 개발\n')
        for code in ('B2', 'C3'):
            self.assertTrue(agent.duty_text(self.vault, code).endswith(
                '개발 부서 · beta, dept-dev · 공용 스킬은 누구나 쓴다.'))

    def test_department_header_and_planning_skills_for_a_bundle_owner(self):
        self.project(owner='D4@pc2')
        self.team()
        self.write('_dure/agents.md', '## 에이전트\n| 코드 | 부서 | 종류 |\n|---|---|---|\n'
                   '| D4 | 기획 | Codex |\n| B2 | 개발 | Claude |\n')
        self.assertIn('개발 부서 · alpha, beta', agent.duty_text(self.vault, 'B2'))
        self.assertIn('기획 부서 · lead, planning ·', agent.duty_text(self.vault, 'D4'))

    def test_renamed_pane_refreshes_same_session_before_notices_and_startup(self):
        import io
        from unittest.mock import patch
        self.project(owner='V0-a@pc1')
        self.team()
        self.write('_dure/agents.md', '## 에이전트\n| 코드 | 옛 이름 | 팀 | 부서 | 종류 |\n|---|---|---|---|---|\n'
                   '| V0-a | G0-a | 개발 | 기획 | Claude |\n')
        cache = '.cache/dure/notices/w1_p2.json'
        self.write(cache, json.dumps({'session': 's', 'code': 'G0-a'}))
        live = {'pane': 'w1:p2', 'code': 'G0-a', 'herdrName': 'v0-a'}
        responses = [(200, {'agents': [live]}), (200, {'notices': []}), (200, {'notices': []})]
        with patch.dict(os.environ, HOME=self.vault, DURE_VAULT=self.vault, DURE_PC_NAME='pc1',
                        HERDR_PANE_ID='w1:p2', HERDR_SOCKET_PATH='', CLAUDE_CODE_ENTRYPOINT='cli'), \
                patch.object(agent, 'LOCAL_ENDPOINT', 'fake'), patch.object(agent, 'TIMEOUT', 3), \
                patch.object(agent, 'api', side_effect=responses) as api:
            for event in ('UserPromptSubmit', 'SessionStart'):
                given = json.dumps({'session_id': 's', 'hook_event_name': event})
                with patch('sys.stdin', io.StringIO(given)), patch('sys.stdout', new_callable=io.StringIO) as out:
                    self.assertEqual(agent.notices_hook(), 0)
                api.assert_called_with('GET', 'notices?agent=V0-a%40pc1')
                if event == 'UserPromptSubmit':
                    self.assertEqual(out.getvalue(), '')
                else:
                    context = json.loads(out.getvalue())['hookSpecificOutput']['additionalContext']
                    self.assertIn('파트장으로 맡은 열린 파트: admin/tproj/parts/TP-01_first.md', context)
                    self.assertIn('팀장 A1에게 요청한다.', context)
                    self.assertIn('기획 부서 · lead, planning ·', context)
            self.assertEqual(api.call_count, 3)  # only the first input needs reachable
            with open(os.path.join(self.vault, cache)) as f:
                self.assertEqual(json.load(f), {'session': 's', 'code': 'V0-a'})

    def test_unlisted_cache_live_names_and_missing_pane(self):
        from unittest.mock import patch
        self.write('_dure/agents.md', '## 에이전트\n| 코드 | 옛 이름 |\n|---|---|\n| J0 | |\n| V2-a | G2_2, G2-a |\n')
        self.write('.cache/dure/notices/w1_p2.json', json.dumps({'session': 's', 'code': 'former-77'}))
        live = {'pane': 'w1:p2', 'code': 'former-77', 'herdrName': 'j0'}
        with patch.dict(os.environ, HOME=self.vault, DURE_VAULT=self.vault, HERDR_PANE_ID='w1:p2', HERDR_SOCKET_PATH=''), \
                patch.object(agent, 'LOCAL_ENDPOINT', 'fake'), \
                patch.object(agent, 'api', return_value=(200, {'agents': [live]})):
            self.assertEqual(agent.own_code('s'), 'J0')
            live.update(code='v2-a', herdrName='j0')
            self.assertEqual(agent.own_code('s2'), 'J0')
            live.update(code='g2_2', herdrName=None)
            self.assertEqual(agent.own_code('s3'), 'V2-a')
            # Another rename in the same conversation, with a title that still uses the previous name.
            self.write('_dure/agents.md', '## 에이전트\n| 코드 | 옛 이름 |\n|---|---|\n| V3 | G2_2, V2-a |\n')
            live.update(code='V2-a')
            self.assertEqual(agent.own_code('s3'), 'V3')
            live.update(pane='w1:p3')
            self.assertIsNone(agent.own_code('s4'))

    def test_live_name_outside_registry_is_returned_but_not_cached(self):
        from unittest.mock import patch
        self.team()
        live = {'pane': 'w1:p2', 'code': 'former-77', 'herdrName': 'temporary'}
        with patch.dict(os.environ, HOME=self.vault, DURE_VAULT=self.vault, HERDR_PANE_ID='w1:p2', HERDR_SOCKET_PATH=''), \
                patch.object(agent, 'LOCAL_ENDPOINT', 'fake'), \
                patch.object(agent, 'api', return_value=(200, {'agents': [live]})):
            self.assertEqual(agent.own_code('s'), 'former-77')
            self.assertFalse(os.path.exists(os.path.join(self.vault, '.cache/dure/notices/w1_p2.json')))
            live['herdrName'] = 'b2'
            self.assertEqual(agent.own_code('s'), 'B2')

    def test_team_skills_in_claude_session_start_and_codex_notices(self):
        import io
        from unittest.mock import patch
        self.team()
        self.project(owner='C3')
        self.write(MANAGEMENT, STANDING)
        line = '개발 부서 · alpha, beta · 공용 스킬은 누구나 쓴다.'
        with patch.dict(os.environ, DURE_PC_NAME='pc1', DURE_VAULT=self.vault), \
                patch.object(agent, 'api', return_value=(200, {'notices': []})), \
                patch.object(agent, 'own_code', return_value='C3'), patch.object(agent, 'TIMEOUT', 3):
            with patch('sys.stdin', io.StringIO('{"hook_event_name":"SessionStart"}')), patch('sys.stdout', new_callable=io.StringIO) as out:
                self.assertEqual(agent.notices_hook(), 0)
                context = json.loads(out.getvalue())['hookSpecificOutput']['additionalContext']
                self.assertIn(line, context)
                self.assertIn('맡은 작업을 닫을 때', context)
                self.assertEqual(context.count('부서에 알리기'), 1)
            with patch('sys.stdin', io.StringIO('{"hook_event_name":"UserPromptSubmit"}')), patch('sys.stdout', new_callable=io.StringIO) as out:
                agent.notices_hook()
                self.assertEqual(out.getvalue(), '')
            with patch('sys.stdout', new_callable=io.StringIO) as out:
                self.assertEqual(agent.show_notices(argparse.Namespace(hook=False, agent='B2', all=False)), 0)
                self.assertEqual(out.getvalue().count(line), 1)
                self.assertIn('맡은 작업을 닫을 때', out.getvalue())
                self.assertEqual(out.getvalue().count('부서에 알리기'), 1)

    def test_management_report_includes_the_lead_but_not_unrelated_agents(self):
        self.project(owner='D4')
        self.write('admin/tproj/00-tproj.md', HOME + '## 팀원\n| 팀원 | 부서 |\n|---|---|\n| F0-a (Codex) | 개발 |\n')
        self.write(MANAGEMENT, STANDING)
        for code in ('A1', 'B2', 'D4', 'F0-a'):
            text = agent.duty_text(self.vault, code)
            self.assertEqual(text.count('부서에 알리기'), 1)
            self.assertIn(MANAGEMENT, text)
        self.assertNotIn('자료 관리', agent.duty_text(self.vault, 'A1'))
        self.assertIn('자료 관리', agent.duty_text(self.vault, 'B2'))
        self.assertEqual(agent.duty_text(self.vault, 'Z9'), '')
        self.assertEqual(agent.duty_text(self.vault, 'F0'), '')
        self.write(MANAGEMENT, STANDING.replace('[ ] 부서에 알리기', '[x] 부서에 알리기'))
        self.assertNotIn('부서에 알리기', agent.duty_text(self.vault, 'A1'))

    def test_librarians_see_only_nonempty_sections_in_open_management_parts(self):
        self.project()
        self.write('_dure/agents.md', '## 에이전트\n| 코드 | 부서 | 종류 |\n|---|---|---|\n'
                   '| A1 | 사서 | Claude |\n| L2 | 사서 | Codex |\n| B2 | 개발 | Codex |\n')
        self.write(MANAGEMENT, STANDING)
        self.write('admin/tproj/parts/TP-01_first.md', STANDING.replace('standing: true', 'standing: false'))
        self.write('admin/closed/00-closed.md', HOME.replace('status: active', 'status: closed'))
        self.write('admin/closed/parts/C-00.md', STANDING)
        self.write('admin/other/00-other.md', HOME.replace('tproj', 'other'))
        self.write('admin/other/parts/O-00.md', STANDING.split('## 부서에 알릴 것')[0] + '## 부서에 알릴 것\n- 없음\n')
        self.write('admin/other/parts/old.md', STANDING.replace('status: active', 'status: done'))
        for code in ('A1', 'L2'):
            text = agent.duty_text(self.vault, code)
            self.assertEqual([line for line in text.splitlines() if line.startswith('부서에 알릴 것:')],
                             ['부서에 알릴 것: tproj 2줄 — ' + MANAGEMENT])
            self.assertNotIn('첫째', text)
        self.assertNotIn('부서에 알릴 것:', agent.duty_text(self.vault, 'B2'))
        self.write(MANAGEMENT, STANDING.split('## 부서에 알릴 것')[0] + '## 부서에 알릴 것\n- 없음\n')
        self.assertEqual(agent.duty_text(self.vault, 'L2').count('부서에 알릴 것:'), 0)

    def test_new_member_before_this_pc_has_pulled_the_registry_commit(self):
        from unittest.mock import patch
        self.project()
        self.write(MANAGEMENT, STANDING)
        task = dict(name='부서에 알리기', done=False, owners=['A1', 'N9'])
        part = dict(path=MANAGEMENT, standing=True, open=True, tasks=[task])
        board = dict(groups=[dict(projects=[dict(parts=[part])])], agents=[dict(code='N9', dept='사서')])
        with patch.dict(os.environ, DURE_VAULT=self.vault), patch.object(agent, 'api', return_value=(200, board)) as api:
            text = agent.own_duties('N9')
            self.assertIn('부서에 알리기 — ' + MANAGEMENT, text)
            self.assertIn('부서에 알릴 것: tproj 2줄', text)
            self.assertIn(agent.MEMBER_QUESTION_RULE, text)
            api.assert_called_once_with('GET', 'board', timeout=3)
            task['done'] = True
            self.assertNotIn('부서에 알리기', agent.own_duties('N9'))
            self.assertNotIn(agent.MEMBER_QUESTION_RULE, agent.own_duties('N9'))
            api.side_effect = agent.NoAnswer()
            self.assertEqual(agent.own_duties('N9'), '')
            api.reset_mock()
            self.write('_dure/agents.md', '## 에이전트\n| 코드 | 부서 | 종류 |\n|---|---|---|\n| N9 | 사서 | Codex |\n')
            self.assertIn('tproj 2줄', agent.own_duties('N9'))
            api.assert_not_called()

    def test_wait_rule_for_every_engine_lead_only(self):
        self.project()
        for kind in ('Claude', 'Codex', 'agy', 'OMP'):
            with self.subTest(kind=kind):
                self.registry(kind, kind)
                text = agent.duty_text(self.vault, 'A1')
                self.assertIn(agent.WAIT_RULE.format(code='A1'), text)
                self.assertIn('dure msg --from A1 --at \'<시각과 시간대>\' A1 "<깨어나서 할 일>"', text)
                self.assertNotIn('CronCreate', text)
                self.assertIn(agent.DUTY_RULE, text)
                self.assertNotIn('dure msg --from', agent.duty_text(self.vault, 'B2'))  # task member, not a lead
        self.project(owner='A1@pc1')  # an owner who leads nothing: none
        self.write('admin/tproj/00-tproj.md', HOME.replace('lead: A1', 'lead: Z9'))
        self.registry('Claude')
        self.assertNotIn('dure msg --from', agent.duty_text(self.vault, 'A1'))

    def test_nothing(self):
        self.project()
        self.assertEqual(agent.duty_text(self.vault, 'Z9'), '')
        self.assertEqual(agent.duty_text(self.vault, ''), '')

    def test_done_part(self):
        self.project(status='done')
        self.assertEqual(agent.duties(self.vault, 'A1'), ([('admin/tproj/00-tproj.md', 'tproj', 'TP')], [], []))
        self.assertEqual(agent.duty_text(self.vault, 'B2'), '')

    def test_closed_project(self):
        self.write('admin/tproj/00-tproj.md', HOME.replace('status: active', 'status: closed'))
        self.write('admin/tproj/parts/TP-01_first.md', PART.format(status='active', owner='A1'))
        self.assertEqual(agent.duty_text(self.vault, 'A1'), '')

    def test_broken_properties(self):
        # no frontmatter, one never closed, no group, not type project, a folder name that is not the page's, a user's
        # folder, bytes that are not UTF-8: none is a project; none raises
        self.write('admin/a/00-a.md', '# a\nlead: A1\n')
        self.write('admin/b/00-b.md', '---\ntype: project\ngroup: admin\nlead: A1\n# b\n')
        self.write('admin/c/00-c.md', '---\ntype: project\nlead: A1\n---\n# c\n')
        self.write('admin/d/00-d.md', '---\ntype: note\ngroup: admin\nlead: A1\n---\n# d\n')
        self.write('admin/e/00-f.md', '---\ntype: project\ngroup: admin\nlead: A1\n---\n# e\n')
        self.write('Personal/g/00-g.md', '---\ntype: project\ngroup: admin\nlead: A1\n---\n# g\n')
        self.write('admin/h/00-h.md', b'---\ntype: project\ngroup: admin\nlead: A1\n---\n# h \xff\xfe\n', raw=True)
        for name in 'abcdefg':
            self.write(f'admin/{name}/parts/X-01.md', PART.format(status='active', owner='A1'))
        self.write('admin/h/parts/X-01.md', '---\nstatus: active\nowner:\n---\n## 작업\n- [ ] t\n  -담당 A1\n')
        self.write('admin/h/parts/X-02.md', b'\xff\xfe\x00', raw=True)
        self.assertEqual(agent.duties(self.vault, 'A1'), ([('admin/h/00-h.md', 'h ��', None)], [], []))
        self.assertEqual(agent.duty_text(self.vault, 'A1').split('\n')[0], '[두레 맡은 일, 경로는 볼트 기준] A1은 h ��의 팀장이다. 첫 장: admin/h/00-h.md')

    def test_own_duties_never_raises(self):
        saved = os.environ.get('DURE_VAULT')
        os.environ['DURE_VAULT'] = os.path.join(self.vault, 'missing')
        try:
            self.assertEqual(agent.own_duties('A1'), '')
        finally:
            if saved is None:
                os.environ.pop('DURE_VAULT')
            else:
                os.environ['DURE_VAULT'] = saved

    def test_particle(self):
        self.assertEqual([agent.with_particle(c, '은', '는') for c in ('H2', 'H3', 'V0', 'M1', 'V0-a', 'AN', '서연')],
                         ['H2는', 'H3는', 'V0는', 'M1은', 'V0-a는', 'AN은', '서연은'])


REGISTRY = """# 명부

## 기호
| 기호 | 폴더 | 뜻 |
|---|---|---|
| H | admin/tproj | 두레 |

## 에이전트
상태: 일함 / 쉼 / 그만둠.

| 코드 | PC | 종류 | 표시 이름 | 하는 일 | 상태 | 옛 이름 |
|---|---|---|---|---|---|---|
| H1 | example-host | Claude | H1: catalog | 볼트 운영 | 일함 | |
| H2 | example-host | Claude | H2: coordination | 두레 | 일함 | A9 |
| H4 | example-mac | Claude | H4: review desk | 현황판 | 쉼 | |
| H8 | example-host | Codex | H8: old | 옛 일 | 그만둠 | |

끝 문단.
"""

KEY = '0f3c2a1b-1111-2222-3333-444455556666'


class ClaudeLogin(unittest.TestCase):
    def test_org_shows_help(self):
        with tempfile.TemporaryDirectory() as home:
            values = os.path.join(home, 'values.env')
            with open(values, 'w') as f:
                f.write(f"DURE_PYTHON='{sys.executable}'\nDURE_ROLE=hub\nDURE_OS=macos\nDURE_ARCH=aarch64\nHERDR_SESSION=test\n")
            env = dict(HOME=home, DURE_PC='test', PATH=os.environ['PATH'], DURE_VALUES_FILE=values)
            exe = os.path.join(os.path.dirname(agent.__file__), '..', 'bin', 'dure')
            for command in ('org',):
                for sub in ('use', 'status', 'follow', 'forget'):
                    with self.subTest(command=command, sub=sub):
                        out = subprocess.check_output([exe, command, sub, '--help'], env=env, text=True)
                        self.assertIn('dure org ' + sub, out)

    def test_org_errors_point_to_public_commands(self):
        import io
        from unittest.mock import patch
        org = dict(orgId='a', orgName='A')
        refused = (400, dict(error=dict(message='거절')))
        view = dict(pcs=[org], target=org)
        for call, args, replies, hint in (
            (agent.claude_use, ('B',), [], 'dure org status'),
            (agent.claude_use, ('A', 'X0'), [], 'org use --from:'),
            (agent.claude_add, ('/scratch',), [refused], 'org add: 거절'),
            (agent.claude_forget, ('A',), [(200, dict(saved=[org])), refused], 'org forget: 거절'),
            (agent.claude_follow, (), [refused], 'org follow: 거절'),
        ):
            with self.subTest(hint=hint), patch.dict(os.environ, HERDR_PANE_ID=''), \
                    patch.object(agent, 'claude_view', return_value=view), patch.object(agent, 'api', side_effect=replies), \
                    patch('sys.stderr', new_callable=io.StringIO) as err:
                self.assertEqual(call(*args), 2)
                self.assertIn(hint, err.getvalue())

    def test_organization_in_status_and_switch_output(self):
        import io
        from unittest.mock import patch
        pcs = [dict(installed=True, label=n, reachable=True, loggedIn=True, orgId=n, orgName=n) for n in ('A', 'B')]
        with patch.object(agent, 'claude_view', return_value={'pcs': pcs}), \
                patch.object(agent, 'api', return_value=(202, {})) as request, patch.object(agent, 'started', return_value=0), \
                patch('sys.stdout', new_callable=io.StringIO) as out:
            self.assertEqual(agent.claude_status(), 0)
            self.assertEqual(agent.claude_use('B'), 0)
            request.assert_called_once_with('POST', 'org', {'orgId': 'B'})
        self.assertIn('PC마다 조직이 다르거나', out.getvalue())
        self.assertIn('모든 PC를 B 조직으로 바꿉니다', out.getvalue())

    def test_organization_endpoints(self):
        import io
        from unittest.mock import patch
        for data in [dict(org='A'), dict(org='A', team='old')]:
            with patch.object(agent, 'api', return_value=(200, data)) as api, patch('sys.stdout', new_callable=io.StringIO) as out:
                self.assertEqual(agent.claude_add('/scratch'), 0)
                self.assertIn('A 조직 로그인', out.getvalue())
                self.assertEqual(api.call_args.args[1], 'org-add')
        with patch.object(agent, 'api', side_effect=[(200, dict(saved=[dict(orgId='a', orgName='A')])), (200, {})]) as api:
            self.assertEqual(agent.claude_forget('A'), 0)
            self.assertEqual(api.call_args.args[1], 'org-forget')
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, DURE_STATE=tmp), \
                patch.object(agent, 'claude_view', return_value=dict(target=dict(orgId='a'))), \
                patch.object(agent, 'api', side_effect=[(200, dict(outside=['test'])), (200, {}), (202, {})]) as api, \
                patch.object(agent, 'started', return_value=0), patch('sys.stdout', new_callable=io.StringIO) as out:
            self.assertEqual(agent.claude_follow(), 0)
            self.assertEqual(agent.claude_follow(), 0)
            self.assertEqual([c.args[1] for c in api.call_args_list], ['org-check-pc?orgId=a'] * 2 + ['org-pc'])
            self.assertEqual(out.getvalue().count('org follow:'), 2)


class ResetClock(unittest.TestCase):
    def test_fraction_digits_do_not_matter(self):
        shown = {agent.reset_clock(f'2026-12-16T17:30:00{frac}Z') for frac in ('', '.6', '.610', '.610123')}
        self.assertEqual(len(shown), 1)
        self.assertNotIn('-', shown)
        self.assertEqual(agent.reset_clock(None), '-')


class RegistryRows(unittest.TestCase):
    def test_rest_adds_the_column_and_changes_two_cells_of_its_row(self):
        lines = REGISTRY.split('\n')
        self.assertEqual(agent.set_state(lines, 'h2', '쉼', f'{KEY} · ~/example-vault'), 'H2')
        text = '\n'.join(lines)
        self.assertIn('| 코드 | PC | 종류 | 표시 이름 | 하는 일 | 상태 | 옛 이름 | 이어 받기 |\n|---|---|---|---|---|---|---|---|\n', text)
        self.assertIn(f'| H2 | example-host | Claude | H2: coordination | 두레 | 쉼 | A9 | {KEY} · ~/example-vault |', text)
        # the other rows get an empty cell, nothing else; the text around the table stays
        self.assertIn('| H1 | example-host | Claude | H1: catalog | 볼트 운영 | 일함 |  |  |', text)
        self.assertTrue(text.endswith('\n끝 문단.\n'))
        # twice: the same
        again = list(lines)
        agent.set_state(again, 'H2', '쉼', f'{KEY} · ~/example-vault')
        self.assertEqual(again, lines)

    def test_wake_empties_the_cell(self):
        lines = REGISTRY.split('\n')
        agent.set_state(lines, 'H2', '쉼', f'{KEY} · ~/x')
        agent.set_state(lines, 'H2', '일함', '')
        self.assertIn('| H2 | example-host | Claude | H2: coordination | 두레 | 일함 | A9 |  |', lines)

    def test_refused_rows(self):
        for code in ('H8', 'H9'):
            with self.assertRaises(SystemExit):
                agent.set_state(REGISTRY.split('\n'), code, '쉼', '')

    def test_resume_text(self):
        home = os.path.expanduser('~')
        self.assertEqual(agent.resume_text(KEY, os.path.join(home, 'example-vault')), f'{KEY} · ~/example-vault')
        self.assertEqual(agent.resume_text(KEY, '/opt/x'), f'{KEY} · /opt/x')
        for key, cwd in ((KEY, '/a|b'), ('x', '/a'), ('', '/a'), (KEY, '')):
            with self.assertRaises(SystemExit):
                agent.resume_text(key, cwd)


GIT_ENV = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t',
           'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1'}


class RegistrySaved(unittest.TestCase):
    """two copies of a vault (two PCs) cloned from one origin, made for the test"""

    def setUp(self):
        self.saved_env = {name: os.environ.get(name) for name in GIT_ENV}
        os.environ.update(GIT_ENV)
        self.dir = tempfile.TemporaryDirectory()
        root = self.dir.name
        self.origin = os.path.join(root, 'origin.git')
        self.git(root, 'init', '-q', '--bare', '-b', 'main', self.origin)
        seed = os.path.join(root, 'seed')
        self.git(root, 'clone', '-q', self.origin, seed)
        os.makedirs(os.path.join(seed, '_dure'))
        with open(os.path.join(seed, '_dure', 'agents.md'), 'w', encoding='utf-8') as f:
            f.write(REGISTRY)
        with open(os.path.join(seed, 'other.md'), 'w', encoding='utf-8') as f:
            f.write('x\n')
        self.git(seed, 'add', '.')
        self.git(seed, 'commit', '-q', '-m', 'seed')
        self.git(seed, 'push', '-q', 'origin', 'HEAD:main')
        self.a, self.b = os.path.join(root, 'a'), os.path.join(root, 'b')
        for copy in (self.a, self.b):
            self.git(root, 'clone', '-q', self.origin, copy)

    def tearDown(self):
        self.dir.cleanup()
        for name, value in self.saved_env.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value

    def git(self, where, *args):
        return subprocess.run(['git', '-C', where, *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True).stdout

    def origin_registry(self):
        return subprocess.run(['git', '--git-dir', self.origin, 'show', 'main:_dure/agents.md'], check=True, stdout=subprocess.PIPE, universal_newlines=True).stdout

    def lead(self, registry=REGISTRY):
        os.makedirs(os.path.join(self.a, 'admin', 'tproj'))
        with open(os.path.join(self.a, 'admin', 'tproj', '00-tproj.md'), 'w', encoding='utf-8') as f:
            f.write(HOME.replace('A1', 'H2'))
        with open(os.path.join(self.a, '_dure', 'agents.md'), 'w', encoding='utf-8') as f:
            f.write(registry.replace('| 옛 이름 |', '| 옛 이름 | 부서 |').replace('A9 |', 'A9, H7 |'))
        self.git(self.a, 'add', '.')
        self.git(self.a, 'commit', '-q', '-m', 'lead and department column')
        self.git(self.a, 'push', '-q')
        return argparse.Namespace(sender='H2', project=None, target='H', pc='pc1', kind='codex', title='', does='시험', dept='개발')

    def test_registry_add_and_resume_with_department(self):
        for column in ('부서',):
            with self.subTest(column=column):
                text = REGISTRY.replace('옛 이름 |', f'옛 이름 | {column} |').replace('볼트 운영 | 일함 | |', '볼트 운영 | 일함 | | 사서 |')
                lines = ('---\nowner: H1@pc1\n---\n' + text).splitlines()
                def save():
                    return agent.registry_add(lines, 'H', 'pc1', 'codex', '', '검토', 9, '개발', opener='H2')
                first = save()
                self.assertEqual(first['librarians'], ['H1'])
                self.assertTrue(first['newDept'])
                self.assertIn('| H9 | pc1 | Codex | H9 | 검토 | 일함 |  | 개발 |', lines)
                self.assertFalse(save()['newDept'])
                self.assertIn(f'옛 이름 | {column} |', '\n'.join(lines))
        with self.assertRaisesRegex(SystemExit, '부서 칸'):
            agent.registry_add(REGISTRY.splitlines(), 'H', 'pc1', 'codex', '', '검토', 9, '개발')

    def test_registry_add_requires_nonblank_department(self):
        lines = REGISTRY.replace('옛 이름 |', '옛 이름 | 부서 |').splitlines()
        before = lines[:]
        for dept in ('', ' \t', '\u3000'):
            with self.subTest(dept=dept), self.assertRaisesRegex(SystemExit, '부서 이름을 --dept'):
                agent.registry_add(lines, 'H', 'pc1', 'codex', '', '검토', 9, dept)
            self.assertEqual(lines, before)

    def test_open_registry_command_returns_one_json_row(self):
        self.lead()
        command = [sys.executable, '-I', agent.__file__, 'agent-open', 'H', '--registry-json',
                   '--from=H2', '--pc=pc1', '--kind=codex', '--does=코드 시험', '--dept=개발', '--cwd=/work', '--title=', '--project=']
        data = subprocess.check_output(command, env={**os.environ, 'DURE_VAULT': self.b}, universal_newlines=True)
        self.assertEqual(json.loads(data), dict(code='H9', existing=False, workspace='tproj', newDept=True, project='TP', librarians=[], questionMember=True))
        self.assertIn('| H9 | pc1 | Codex | H9 | 코드 시험 | 일함 |  | 개발 |', self.origin_registry())

    def test_open_notifies_only_the_librarian_owning_the_registry(self):
        registry = REGISTRY.replace('일함 | |', '일함 | | 개발 |').replace('A9 |', 'A9 | 사서 |')
        registry = registry.replace('쉼 | |', '쉼 | | 사서 |').replace('그만둠 | |', '그만둠 | | 사서 |')
        registry = registry.replace('끝 문단.', '').rstrip() + """
| H3 | pc2 | Claude | H3 | 기록 | 일함 | | 사서 |
| V1 | pc3 | Codex | V1 | 기록 | 일함 | | 사서 |
"""
        args = self.lead('---\nowner: "h3@pc2"\n---\n' + registry)
        args.dept = '사서'
        self.assertEqual(agent.open_row(args, self.b)['librarians'], ['H3'])
        args.target = 'H9'
        self.assertEqual(agent.open_row(args, self.a)['librarians'], ['H3'])
        # A missing or ineligible owner never redirects notifications to the other librarians.
        saved = self.origin_registry()
        for owner in ('', 'H1', 'H2', 'H4', 'H8', 'H9', 'Z9'):
            with self.subTest(owner=owner):
                lines = saved.replace('owner: "h3@pc2"', 'owner: ' + owner).splitlines()
                row = agent.registry_add(lines, 'H', 'pc1', 'codex', '', '시험', 9, '사서', opener='H2')
                self.assertEqual(row['librarians'], [])

    def test_open_by_part_owner_names_the_project_lead_without_adding_a_row(self):
        args = self.lead()
        folder = os.path.join(self.a, 'admin', 'tproj', 'parts')
        os.makedirs(folder)
        with open(os.path.join(folder, 'TP-01.md'), 'w', encoding='utf-8') as f:
            f.write(PART.format(status='active', owner='H11@pc1'))
        self.git(self.a, 'add', '.')
        self.git(self.a, 'commit', '-q', '-m', 'part owner')
        self.git(self.a, 'push', '-q')
        before = self.origin_registry()
        args.sender = 'H11'
        for project, target in [(None, 'H'), ('tp', 'H'), ('TP', 'V')]:
            args.project, args.target = project, target
            with self.assertRaisesRegex(SystemExit, r'^팀원은 팀장이 엽니다\. 팀장 H2에게 요청하세요\.$'):
                agent.open_row(args, self.b)
        args.project, args.target = 'other', 'H'
        with self.assertRaisesRegex(SystemExit, '팀장인 열린 프로젝트가 없습니다'):
            agent.open_row(args, self.b)
        self.assertEqual(self.origin_registry(), before)

    def test_add_and_open_share_the_team_column(self):
        from unittest.mock import patch
        self.lead()
        with patch.dict(os.environ, DURE_VAULT=self.b):
            agent.agent_add('H', 'pc1', 'claude', 'H9: test', '시험', None, 'H2', '개발')
        self.assertIn('| H9 | pc1 | Claude | H9: test | 시험 | 일함 |  | 개발 |', self.origin_registry())

    def test_open_two_copies_then_resume(self):
        args = self.lead()
        first = agent.open_row(args, self.b)
        self.assertEqual(first, dict(code='H9', existing=False, workspace='tproj', newDept=True, project='TP', librarians=[], questionMember=True))
        second = agent.open_row(args, self.a)
        self.assertEqual((second['code'], second['newDept']), ('H10', False))
        args.target = 'h9'
        args.project = 'tp'
        self.assertTrue(agent.open_row(args, self.b)['existing'])
        self.assertEqual(self.origin_registry().count('| H9 | pc1 | Codex | H9 | 시험 | 일함 |  | 개발 |'), 1)
        for field, wrong in [('dept', '기록'), ('pc', 'pc2'), ('kind', 'claude'), ('does', '다름'), ('title', '다름')]:
            with self.subTest(field=field), self.assertRaises(SystemExit):
                agent.open_row(argparse.Namespace(**{**vars(args), field: wrong}), self.a)

    def test_open_registry_question_member_follows_part_owner_on_retry(self):
        args = self.lead()
        args.kind = 'claude'
        row = agent.open_row(args, self.b)
        self.assertTrue(row['questionMember'])
        args.target = row['code']
        folder = os.path.join(self.b, 'admin', 'tproj', 'parts')
        os.makedirs(folder)
        part = os.path.join(folder, 'TP-01.md')
        for status, restricted in [('active', False), ('done', True)]:
            with open(part, 'w', encoding='utf-8') as f:
                f.write(PART.format(status=status, owner=row['code'] + '@pc1'))
            self.git(self.b, 'add', '.')
            self.git(self.b, 'commit', '-q', '-m', status)
            self.git(self.b, 'push', '-q')
            self.assertEqual(agent.open_row(args, self.a)['questionMember'], restricted)

    def lead_with_management(self):
        args = self.lead()
        for path, text in [(MANAGEMENT, STANDING.replace('A1', 'H2')),
                           ('admin/other/00-other.md', HOME.replace('A1', 'H2').replace('TP', 'ZZ')),
                           ('admin/other/parts/ZZ-00_management.md', STANDING.replace('TP', 'ZZ'))]:
            full = os.path.join(self.a, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, 'w', encoding='utf-8') as f:
                f.write(text)
        self.git(self.a, 'add', '.')
        self.git(self.a, 'commit', '-q', '-m', 'management')
        self.git(self.a, 'push', '-q')
        args.project = 'TP'
        return args

    def test_open_refusals_leave_no_row(self):
        args = self.lead(REGISTRY.replace('두레 |\n', '두레 |\n| V | research/project | 연구 |\n'))
        before = self.origin_registry()
        for field, wrong in [('sender', 'H1'), ('target', 'W9'), ('target', 'H4'), ('target', 'H8'), ('target', 'H7'),
                             ('target', 'H09'), ('dept', 'x|y'), ('dept', ''), ('dept', '  '),
                             ('does', 'x\ny'), ('project', 'else')]:
            with self.subTest(field=field, value=wrong), self.assertRaises(SystemExit):
                agent.open_row(argparse.Namespace(**{**vars(args), field: wrong}), self.b)
        # V is registered, so only the same-symbol check keeps this lead from opening V0.
        args.target = 'V'
        with self.assertRaisesRegex(SystemExit, '팀장과 같은 기호'):
            agent.open_row(args, self.b)
        self.assertEqual(self.origin_registry(), before)
        with self.assertRaisesRegex(SystemExit, '기호 table'):
            agent.registry_add(before.splitlines(), 'ZZ', 'pc1', 'claude', '', 'test', None, '개발')

    def test_add_accepts_department(self):
        from unittest.mock import patch
        for flag in ('--dept',):
            with patch.object(sys, 'argv', ['agent.py', 'agent-add', 'X', '--pc', 'pc1', '--kind', 'codex',
                                            '--does', '읽기', flag, '개발']), patch.object(agent, 'agent_add') as add:
                agent.main()
                self.assertEqual(add.call_args.args[-1], '개발')

    def test_add_requires_department_before_editing(self):
        cli = ['agent.py', 'agent-add', 'H', '--pc', 'pc1', '--kind', 'codex', '--does', '읽기']
        for options in ([], ['--dept', ''], ['--dept', ' \t']):
            with self.subTest(options=options), patch.object(sys, 'argv', cli + options), \
                    patch.object(agent, 'edit_registry') as edit, redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as exc:
                    agent.main()
                self.assertIn('--dept', err.getvalue() if not options else str(exc.exception))
                edit.assert_not_called()

    def test_open_cli_posts_only_the_request_and_follows_job(self):
        from unittest.mock import patch
        with patch.object(sys, 'argv', ['agent.py', 'agent-open', 'H', '--from', 'H2', '--pc', 'pc1', '--kind', 'claude',
                                       '--dept', '개발', '--does', '시험', '--cwd', '/work', '--rc', 'off', '--why', '검토']), \
                patch.object(agent, 'api', return_value=(202, {'job': 'abc'})) as api, \
                patch.object(agent, 'follow', return_value=0) as follow:
            self.assertEqual(agent.main(), 0)
            api.assert_called_once_with('POST', 'agent-open', dict(target='H', sender='H2', pc='pc1', kind='claude',
                                                                  dept='개발', does='시험', cwd='/work', rc='off', why='검토'))
            follow.assert_called_once_with('abc')

    def test_open_max_requires_explicit_user_approval(self):
        for kind, extra in (('claude', ['--effort', 'max']), ('codex', ['--effort', 'max']),
                            ('agy', ['--effort', 'max']), ('agy', ['--model', 'gemini-test-max'])):
            argv = ['agent.py', 'agent-open', 'H', '--from', 'H2', '--pc', 'pc1', '--kind', kind,
                    '--dept', '개발', '--does', '시험', '--cwd', '/work', *extra]
            with self.subTest(kind=kind, extra=extra), patch.object(agent, 'api', return_value=(202, {'job': 'abc'})) as api, \
                    patch.object(agent, 'follow', return_value=0), patch.object(sys, 'argv', argv):
                with self.assertRaisesRegex(SystemExit, 'effort max는 사용자의 승인이 필요합니다'):
                    agent.main()
                api.assert_not_called()
                with patch.object(sys, 'argv', argv + ['--max-approved']):
                    self.assertEqual(agent.main(), 0)
                api.assert_called_once()
                self.assertIs(api.call_args.args[2]['max_approved'], True)
                self.assertEqual(api.call_args.args[2][extra[0][2:]], extra[1])
        with patch.object(sys, 'argv', argv[:-2] + ['--effort', 'xhigh']), \
                patch.object(agent, 'api', return_value=(202, {'job': 'abc'})) as api, patch.object(agent, 'follow', return_value=0):
            self.assertEqual(agent.main(), 0)
            self.assertEqual(api.call_args.args[2]['effort'], 'xhigh')
            self.assertNotIn('max_approved', api.call_args.args[2])

    def kind_change(self, code='H4'):
        old = next(line for line in REGISTRY.splitlines() if line.startswith('| H4 |'))
        registry = REGISTRY.replace(old,
                                    f'| {code} | pc4 | Claude | H4: review desk | 현황판 | 쉼 | | 개발 |')
        self.lead(registry)
        handoff = 'admin/tproj/handoff.md'
        with open(os.path.join(self.a, handoff), 'w', encoding='utf-8') as f:
            f.write('# 인계\n기존 업무\n')
        self.git(self.a, 'add', handoff)
        self.git(self.a, 'commit', '-qm', 'handoff')
        self.git(self.a, 'push', '-q')
        agent.edit_registry(lambda lines: agent.set_state(lines, code, '쉼', f'{KEY} · /work'),
                            'rest', 'H2', vault=self.a)
        args = argparse.Namespace(code=code, sender='H2', project='TP', kind='agy', cwd='/work',
                                  handoff=handoff, model=None, effort=None, rc=None)
        view = dict(pcs=[dict(pc='pc4', ok=True)], live=[], registry=dict(readError=None))
        return args, view

    def test_change_kind_keeps_role_and_old_conversation_in_handoff_on_retry(self):
        from unittest.mock import patch
        args, view = self.kind_change()
        with patch.object(agent, 'api', return_value=(200, view)):
            result = agent.change_kind_row(args, self.b)
            self.assertEqual(result['target'], 'H4')
            self.assertEqual(result['pc'], 'pc4')
            self.assertEqual(result['title'], 'H4: review desk')
            self.assertEqual(result['does'], '현황판')
            self.assertEqual(result['dept'], '개발')
            self.assertIn('| H4 | pc4 | agy | H4: review desk | 현황판 | 일함 |  | 개발 |  |', self.origin_registry())
            before = self.git(self.b, 'show', 'HEAD:' + args.handoff)
            self.assertIn(KEY + ' · /work', before)
            self.assertIn('기존 업무', before)
            view['live'] = [dict(code='H4', pc='pc4', kind='agy')]
            self.assertEqual(agent.change_kind_row(args, self.a), result)
            self.assertEqual(self.git(self.a, 'show', 'HEAD:' + args.handoff), before)
            opened = agent.open_row(argparse.Namespace(**result), self.a)
            self.assertTrue(opened['kindChanged'])

    def test_change_kind_max_refuses_before_saving_handoff_or_registry(self):
        args, view = self.kind_change()
        before_registry = self.origin_registry()
        before_handoff = self.git(self.a, 'show', 'HEAD:' + args.handoff)
        argv = ['agent.py', 'agent-change-kind', args.code, '--from', args.sender, '--kind', args.kind,
                '--cwd', args.cwd, '--handoff', args.handoff, '--effort', 'max']
        with patch.object(agent, 'vault_dir', return_value=self.b), patch.object(sys, 'argv', argv), \
                patch.object(agent, 'api', side_effect=[(200, view), (202, {'job': 'abc'})]) as api, \
                patch.object(agent, 'follow', return_value=0):
            with self.assertRaisesRegex(SystemExit, 'effort max는 사용자의 승인이 필요합니다'):
                agent.main()
            api.assert_not_called()
            self.assertEqual(self.origin_registry(), before_registry)
            self.assertEqual(self.git(self.a, 'show', 'HEAD:' + args.handoff), before_handoff)
            with patch.object(sys, 'argv', argv + ['--max-approved']):
                self.assertEqual(agent.main(), 0)
            self.assertEqual(api.call_args.args[:2], ('POST', 'agent-open'))
            self.assertIs(api.call_args.args[2]['max_approved'], True)
            self.assertEqual(api.call_args.args[2]['effort'], 'max')
            self.assertNotEqual(self.origin_registry(), before_registry)
            self.assertIn(KEY, self.git(self.b, 'show', 'HEAD:' + args.handoff))

    def test_change_kind_refuses_live_unreachable_or_wrong_folder_before_writing(self):
        from unittest.mock import patch
        args, view = self.kind_change()
        original = self.origin_registry()
        for changed, answer in [({}, dict(view, live=[dict(code='H4', pc='pc4', kind='claude')])),
                                ({}, dict(view, pcs=[])), ({'sender': 'H1'}, view),
                                ({'cwd': '/other'}, view), ({'handoff': 'other.md'}, view)]:
            with self.subTest(changed=changed, answer=answer), patch.object(agent, 'api', return_value=(200, answer)):
                with self.assertRaises(SystemExit):
                    agent.change_kind_row(argparse.Namespace(**{**vars(args), **changed}), self.b)
                self.assertEqual(self.origin_registry(), original)
                self.assertEqual(self.git(self.b, 'status', '--porcelain'), '')

    def assert_kind_change_refused(self, args, view, reason, *, checks_hub=True):
        from unittest.mock import patch
        self.git(self.b, 'pull', '-q', '--ff-only')
        before = self.git(self.b, 'rev-parse', 'HEAD').strip()
        registry = self.origin_registry()
        handoff = self.git(self.b, 'show', 'HEAD:' + args.handoff)
        with patch.object(agent, 'api', return_value=(200, view)) as api:
            with self.assertRaisesRegex(SystemExit, reason):
                agent.change_kind_row(args, self.b)
        if checks_hub:
            api.assert_called_once_with('GET', 'registry', timeout=10)
        else:
            api.assert_not_called()
        self.assertEqual(self.git(self.b, 'rev-parse', 'HEAD').strip(), before)
        self.assertEqual(self.git(self.b, 'ls-remote', 'origin', 'refs/heads/main').split()[0], before)
        self.assertEqual(self.origin_registry(), registry)
        self.assertEqual(self.git(self.b, 'show', 'HEAD:' + args.handoff), handoff)
        self.assertEqual(self.git(self.b, 'status', '--porcelain'), '')

    def test_change_kind_requires_rest_even_without_a_live_window(self):
        args, view = self.kind_change()
        # Keep a valid prior conversation, so the state check alone prevents the change.
        agent.edit_registry(lambda lines: agent.set_state(lines, args.code, '일함', f'{KEY} · /work'),
                            'working row', args.sender, vault=self.a)
        self.assert_kind_change_refused(args, view, '명부 상태를 쉼으로')

    def test_change_kind_requires_previous_conversation(self):
        args, view = self.kind_change()
        agent.edit_registry(lambda lines: agent.set_state(lines, args.code, '쉼', ''),
                            'missing resume', args.sender, vault=self.a)
        self.assert_kind_change_refused(args, view, '이전 대화 ID와 시작 폴더')

    def test_change_kind_same_engine_requires_a_recorded_transition(self):
        args, view = self.kind_change()
        args.kind = 'claude'
        self.assert_kind_change_refused(args, view, '같은 종류입니다. 저장한 엔진 전환 기록이 없습니다')
        # An active row with no saved resume looks like a completed transition, except for the missing handoff record.
        agent.edit_registry(lambda lines: agent.set_state(lines, args.code, '일함', ''),
                            'working without transition', args.sender, vault=self.a)
        self.assert_kind_change_refused(args, view, '같은 종류입니다. 저장한 엔진 전환 기록이 없습니다')

    def test_change_kind_rejects_orchestrator_and_non_gemini_models(self):
        args, view = self.kind_change()
        for model in ('gemini-orchestrator', 'claude-sonnet-5-5'):
            with self.subTest(model=model):
                args.model = model
                self.assert_kind_change_refused(args, view, 'agy는 Gemini 단독 모델', checks_hub=False)

    def test_change_kind_requires_the_symbol_project_folder(self):
        args, view = self.kind_change()
        # The lead and handoff are both in the original project; only the symbol table disagrees.
        def wrong_folder(lines):
            index = lines.index('| H | admin/tproj | 두레 |')
            lines[index] = '| H | admin/other | 두레 |'
            return args.code
        agent.edit_registry(wrong_folder, 'symbol folder', args.sender, vault=self.a)
        self.assert_kind_change_refused(args, view, '명부 기호가 맡은 프로젝트', checks_hub=False)

    def test_existing_branch_can_change_kind_but_cannot_be_created_by_open(self):
        from unittest.mock import patch
        args, view = self.kind_change('H4-a')
        with patch.object(agent, 'api', return_value=(200, view)):
            result = agent.change_kind_row(args, self.a)
        opened = agent.open_row(argparse.Namespace(**result), self.b)
        self.assertEqual(opened['code'], 'H4-a')
        self.assertTrue(opened['kindChanged'])
        with self.assertRaises(SystemExit):
            agent.open_row(argparse.Namespace(**{**result, 'target': 'H4-b', 'handoff': None}), self.b)

    def test_change_kind_uses_remote_home_and_can_return_to_a_previous_engine(self):
        from unittest.mock import patch
        args, view = self.kind_change()
        pc_note = os.path.join(self.a, '_dure/personal/pcs/pc4.md')
        os.makedirs(os.path.dirname(pc_note))
        with open(pc_note, 'w', encoding='utf-8') as f:
            f.write('## 값\n```yaml\nhome: /remote/home\n```\n')
        self.git(self.a, 'add', '_dure/personal/pcs/pc4.md')
        self.git(self.a, 'commit', '-qm', 'remote PC note')
        self.git(self.a, 'push', '-q')
        agent.edit_registry(lambda lines: agent.set_state(lines, 'H4', '쉼', f'{KEY} · ~/work'),
                            'rest', 'H2', vault=self.a)
        args.cwd = '/remote/home/work'
        with patch.object(agent, 'api', return_value=(200, view)):
            agent.change_kind_row(args, self.b)
            next_id = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
            agent.edit_registry(lambda lines: agent.set_state(lines, 'H4', '쉼', f'{next_id} · ~/work'),
                                'rest agy', 'H2', vault=self.a)
            args.kind = 'claude'
            result = agent.change_kind_row(args, self.b)
        self.assertEqual(result['kind'], 'claude')
        text = self.git(self.b, 'show', 'HEAD:' + args.handoff)
        self.assertIn(KEY, text)
        self.assertIn(next_id, text)
        self.assertTrue(agent.open_row(argparse.Namespace(**result), self.b)['kindChanged'])

    def test_change_kind_cli_follows_open_without_repeating_row_mutation(self):
        from unittest.mock import patch
        body = dict(target='H4', sender='H2', pc='pc1', kind='agy', title='H4: review desk', does='현황판',
                    dept='개발', cwd='/work', project='TP', handoff='admin/tproj/handoff.md')
        with patch.object(agent, 'vault_dir', return_value=self.a), patch.object(agent, 'change_kind_row', return_value=body) as row, \
                patch.object(agent, 'api', return_value=(202, {'job': 'abc'})) as api, \
                patch.object(agent, 'follow', return_value=0) as follow, \
                patch.object(sys, 'argv', ['agent.py', 'agent-change-kind', 'H4', '--from', 'H2', '--kind', 'agy',
                                           '--cwd', '/work', '--handoff', body['handoff']]):
            self.assertEqual(agent.main(), 0)
            row.assert_called_once()
            api.assert_called_once_with('POST', 'agent-open', body)
            follow.assert_called_once_with('abc')

    def rest(self, copy, code, key=KEY):
        return agent.edit_registry(lambda lines: agent.set_state(lines, code, '쉼', f'{key} · ~/w'), f'{code} 쉼', 'T1', vault=copy)

    def test_another_pc_pushed_first(self):
        # b pulls, then a pushes H1 before b pushes H2: b's push is refused, b goes again from the pull, both rows stay
        def change(lines):
            if not change.done:
                change.done = True
                self.rest(self.a, 'H1')
            return agent.set_state(lines, 'H2', '쉼', f'{KEY} · ~/w')
        change.done = False
        agent.edit_registry(change, 'H2 쉼', 'T2', vault=self.b)
        text = self.origin_registry()
        self.assertIn('| H1 | example-host | Claude | H1: catalog | 볼트 운영 | 쉼 |  |', text.replace(f'{KEY} · ~/w', ''))
        self.assertIn('| H2 | example-host | Claude | H2: coordination | 두레 | 쉼 | A9 |', text)
        self.assertEqual(text.count('|---|---|---|---|---|---|---|---|'), 1)
        # b's copy is clean and on origin's commit: its next pull and save are not held up
        self.assertEqual(self.git(self.b, 'status', '--porcelain'), '')
        self.assertEqual(self.git(self.b, 'rev-parse', 'HEAD'), self.git(self.b, 'rev-parse', 'origin/main'))

    def test_two_agents_of_one_copy_at_once(self):
        # agents on a PC share one copy: the lock makes them one after the other, and neither row goes back
        with open(os.path.join(self.a, 'other.md'), 'w', encoding='utf-8') as f:
            f.write('someone is editing this\n')
        errors = []

        def run(code):
            try:
                self.rest(self.a, code)
            except BaseException as error:  # noqa: BLE001 - reported below
                errors.append(error)
        threads = [threading.Thread(target=run, args=(code,)) for code in ('H1', 'H2')]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        text = self.origin_registry()
        self.assertIn(f'| H1 | example-host | Claude | H1: catalog | 볼트 운영 | 쉼 |  | {KEY} · ~/w |', text)
        self.assertIn(f'| H2 | example-host | Claude | H2: coordination | 두레 | 쉼 | A9 | {KEY} · ~/w |', text)
        # another file's edit in the copy stays as it was, uncommitted
        self.assertEqual(self.git(self.a, 'status', '--porcelain').strip(), 'M other.md')

    def test_the_same_twice_commits_once(self):
        self.rest(self.a, 'H2')
        count = self.git(self.a, 'rev-list', '--count', 'HEAD')
        self.rest(self.a, 'H2')
        self.assertEqual(self.git(self.a, 'rev-list', '--count', 'HEAD'), count)

    def test_wake(self):
        self.rest(self.a, 'H2')
        agent.edit_registry(lambda lines: agent.set_state(lines, 'H2', '일함', ''), 'H2 일함', 'T1', vault=self.b)
        self.assertIn('| H2 | example-host | Claude | H2: coordination | 두레 | 일함 | A9 |  |', self.origin_registry())

    def test_push_refused_every_time(self):
        hook = os.path.join(self.origin, 'hooks', 'pre-receive')
        with open(hook, 'w') as f:
            f.write('#!/bin/sh\nexit 1\n')
        os.chmod(hook, 0o755)
        saved = agent.REGISTRY_TRIES
        agent.REGISTRY_TRIES = 2
        try:
            with self.assertRaises(SystemExit):
                self.rest(self.a, 'H2')
        finally:
            agent.REGISTRY_TRIES = saved
        # its commit taken back: the copy is as origin has it
        self.assertEqual(self.git(self.a, 'status', '--porcelain'), '')
        self.assertEqual(self.git(self.a, 'rev-parse', 'HEAD'), self.git(self.a, 'rev-parse', 'origin/main'))


class RegistryGitOutsideTheLock(RegistrySaved):
    """git that does not take the lock (obsidian-git's backups, an agent's own git) and pushes whose answer lies"""

    def setUp(self):
        super().setUp()
        self.real_git = agent.vault_git
        self.saved_tries = agent.REGISTRY_TRIES

    def tearDown(self):
        agent.vault_git = self.real_git
        agent.REGISTRY_TRIES = self.saved_tries
        super().tearDown()

    def on_push(self, before=None, answer=None):
        """vault_git with BEFORE(vault) run just before each push and, when ANSWER is given, its returncode instead"""
        real = self.real_git

        def wrapped(vault, *args):
            if args[:1] == ('push',):
                if before:
                    before(vault)
                done = real(vault, *args)
                return done if answer is None else subprocess.CompletedProcess(done.args, answer, done.stdout)
            return real(vault, *args)
        agent.vault_git = wrapped

    def refuse_pushes(self):
        hook = os.path.join(self.origin, 'hooks', 'pre-receive')
        with open(hook, 'w') as f:
            f.write('#!/bin/sh\nexit 1\n')
        os.chmod(hook, 0o755)

    def test_open_adds_the_new_member_once_to_the_selected_project(self):
        args = self.lead_with_management()
        before = self.git(self.a, 'show', 'HEAD:' + MANAGEMENT)
        self.assertEqual(agent.open_row(args, self.b)['code'], 'H9')
        expected = before.replace('담당: H2, B2, C3', '담당: H2, B2, C3, H9', 1)
        self.assertEqual(self.git(self.b, 'show', 'HEAD:' + MANAGEMENT), expected)
        self.assertEqual(set(self.git(self.b, 'show', '--name-only', '--format=', 'HEAD').splitlines()),
                         {'_dure/agents.md', MANAGEMENT})
        text = agent.duty_text(self.b, 'H9')
        self.assertEqual(text.count('부서에 알리기'), 1)
        self.assertNotIn('ZZ-00', text)
        args.target = 'H9'
        self.assertTrue(agent.open_row(args, self.a)['existing'])
        self.assertEqual(self.git(self.a, 'show', 'HEAD:' + MANAGEMENT), expected)

    def test_open_updates_only_current_standing_part_with_empty_owners(self):
        args = self.lead_with_management()
        legacy = MANAGEMENT.replace('/parts/', '/bundles/')
        old = os.path.join(self.a, legacy)
        os.makedirs(os.path.dirname(old))
        with open(old, 'w', encoding='utf-8') as f:
            f.write(STANDING)
        with open(os.path.join(self.a, MANAGEMENT), 'w', encoding='utf-8') as f:
            f.write(STANDING.replace('담당: A1, B2, C3', '담당:', 1))
        self.git(self.a, 'add', MANAGEMENT, legacy)
        self.git(self.a, 'commit', '-qm', 'management and old copy')
        self.git(self.a, 'push', '-q')
        code = agent.open_row(args, self.b)['code']
        self.assertIn('  - 담당: ' + code + '\n', self.git(self.b, 'show', 'HEAD:' + MANAGEMENT))
        self.assertNotIn(code, self.git(self.b, 'show', 'HEAD:' + legacy))

    def test_report_requires_a_tracked_regular_file(self):
        path = MANAGEMENT
        full = os.path.join(self.a, path)
        os.makedirs(os.path.dirname(full))
        with open(full, 'w', encoding='utf-8') as f:
            f.write(STANDING)
        with self.assertRaisesRegex(SystemExit, '관리하는 파일'):
            agent.add_report_member(self.a, path, 'X1', {})
        os.rename(full, full + '.other')
        os.symlink(full + '.other', full)
        self.git(self.a, 'add', path)
        with self.assertRaisesRegex(SystemExit, '관리하는 파일'):
            agent.add_report_member(self.a, path, 'X1', {})

    def test_open_leaves_unsaved_management_alone(self):
        args = self.lead_with_management()
        before = self.origin_registry()
        with open(os.path.join(self.a, MANAGEMENT), 'a', encoding='utf-8') as f:
            f.write('unfinished\n')
        with self.assertRaisesRegex(SystemExit, 'TP-00_management'):
            agent.open_row(args, self.a)
        self.assertEqual(self.origin_registry(), before)
        self.assertEqual(self.git(self.a, 'status', '--porcelain'), ' M ' + MANAGEMENT + '\n')

    def test_refused_open_rolls_back_both_files(self):
        args = self.lead_with_management()
        self.on_push(before=lambda vault: self.assertIn('담당: H2, B2, C3, H9', self.git(vault, 'show', 'HEAD:' + MANAGEMENT)))
        self.refuse_pushes()
        agent.REGISTRY_TRIES = 1
        base = self.git(self.a, 'rev-parse', 'HEAD')
        with self.assertRaisesRegex(SystemExit, 'nothing changed'):
            agent.open_row(args, self.a)
        self.assertEqual(self.git(self.a, 'rev-parse', 'HEAD'), base)
        self.assertEqual(self.git(self.a, 'status', '--porcelain'), '')

    def test_a_commit_after_mine_is_not_taken_back(self):
        self.refuse_pushes()
        self.on_push(before=lambda vault: self.git(vault, 'commit', '-q', '--allow-empty', '-m', 'vault backup'))
        with self.assertRaises(SystemExit) as caught:
            self.rest(self.a, 'H2')
        mine = self.git(self.a, 'rev-parse', 'HEAD~1').strip()
        self.assertIn('not taken back', str(caught.exception))
        self.assertIn(mine[:9], str(caught.exception))
        # both commits stay as they were: the backup on top of this run's
        self.assertEqual(self.git(self.a, 'log', '--format=%s', '-2').split('\n')[:2], ['vault backup', '[T1@pc] _dure: 명부 H2 쉼'])

    def test_what_others_staged_stays_staged(self):
        with open(os.path.join(self.a, 'other.md'), 'w', encoding='utf-8') as f:
            f.write('staged by another agent\n')
        self.git(self.a, 'add', 'other.md')
        self.refuse_pushes()
        agent.REGISTRY_TRIES = 1
        with self.assertRaises(SystemExit) as caught:
            self.rest(self.a, 'H2')
        self.assertIn('nothing changed', str(caught.exception))
        self.assertEqual(self.git(self.a, 'status', '--porcelain'), 'M  other.md\n')
        self.assertEqual(self.git(self.a, 'rev-parse', 'HEAD'), self.git(self.a, 'rev-parse', 'origin/main'))

    def test_a_push_that_went_in_though_it_said_no_is_not_done_twice(self):
        self.on_push(answer=1)
        # add through edit_registry as agent_add does, on this copy
        def add(lines):
            _, cols, rows = agent.table(lines, '에이전트')
            lines.insert(rows[-1] + 1, agent.row_line(['H9', 'example-host', 'Claude', 'H9: t', '시험', '일함', ''][:len(cols)]))
            return 'H9'
        self.assertEqual(agent.edit_registry(add, 'H 더함', 'T1', vault=self.a), 'H9')
        self.assertEqual(self.origin_registry().count('| H9 |'), 1)
        self.assertEqual(self.git(self.a, 'rev-list', '--count', 'origin/main..HEAD').strip(), '0')

    def test_the_row_as_asked_and_a_commit_left_local_is_pushed(self):
        # an earlier run's commit left in this copy, not pushed
        path = os.path.join(self.a, '_dure', 'agents.md')
        with open(path, encoding='utf-8') as f:
            lines = f.read().split('\n')
        agent.set_state(lines, 'H2', '쉼', f'{KEY} · ~/w')
        with open(path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        self.git(self.a, 'commit', '-q', '-m', 'left', '--', '_dure/agents.md')
        self.assertNotIn('| H2 | example-host | Claude | H2: coordination | 두레 | 쉼', self.origin_registry())
        self.rest(self.a, 'H2')
        self.assertIn('| H2 | example-host | Claude | H2: coordination | 두레 | 쉼', self.origin_registry())
        # that push refused: said, and a failure
        self.git(self.a, 'commit', '-q', '--allow-empty', '-m', 'another left')
        self.refuse_pushes()
        with self.assertRaises(SystemExit) as caught:
            self.rest(self.a, 'H2')
        self.assertIn('push was refused', str(caught.exception))

    def test_a_take_back_that_fails_says_what_stays(self):
        self.refuse_pushes()
        lock = os.path.join(self.a, '.git', 'index.lock')
        self.on_push(before=lambda vault: open(lock, 'w').close())
        sleep = agent.time.sleep
        agent.time.sleep = lambda seconds: None
        try:
            with self.assertRaises(SystemExit) as caught:
                self.rest(self.a, 'H2')
        finally:
            agent.time.sleep = sleep
            os.remove(lock)
        mine = self.git(self.a, 'log', '--format=%H %s', '-1').split(' ', 1)
        said = str(caught.exception)
        self.assertIn('could not be taken back', said)
        self.assertIn('_dure/agents.md', said)
        # whatever git managed, what it says is what the copy holds: HEAD and the registry's state
        self.assertIn(self.git(self.a, 'rev-parse', 'HEAD').strip()[:9], said)
        self.assertTrue(mine[0])

    def test_a_registry_being_edited_asks_to_call_again(self):
        with open(os.path.join(self.a, '_dure', 'agents.md'), 'a', encoding='utf-8') as f:
            f.write('고치는 중\n')
        with self.assertRaises(SystemExit) as caught:
            self.rest(self.a, 'H2')
        self.assertIn('Call again in a few minutes', str(caught.exception))

    def test_pull_changes_registry_path_without_editing_the_previous_file(self):
        os.makedirs(os.path.join(self.a, '_dure', 'personal'))
        with open(os.path.join(self.a, '_dure', 'personal', 'map.md'), 'w', encoding='utf-8') as f:
            f.write('## 지도\n```yaml\nversion: 1\nagents: other.md\n```\n')
        with open(os.path.join(self.a, 'other.md'), 'w', encoding='utf-8') as f:
            f.write(REGISTRY)
        self.git(self.a, 'add', '.')
        self.git(self.a, 'commit', '-qm', 'move registry')
        self.git(self.a, 'push', '-q')
        self.rest(self.b, 'H2')
        self.assertIn(KEY, self.git(self.b, 'show', 'HEAD:other.md'))
        self.assertEqual(self.origin_registry(), REGISTRY)

    def test_pull_leaves_local_edits_to_the_new_registry_alone(self):
        os.makedirs(os.path.join(self.a, '_dure', 'personal'))
        with open(os.path.join(self.a, '_dure', 'personal', 'map.md'), 'w', encoding='utf-8') as f:
            f.write('## 지도\n```yaml\nversion: 1\nagents: other.md\n```\n')
        self.git(self.a, 'add', '.')
        self.git(self.a, 'commit', '-qm', 'select existing registry')
        self.git(self.a, 'push', '-q')
        with open(os.path.join(self.b, 'other.md'), 'w', encoding='utf-8') as f:
            f.write(REGISTRY)
        with self.assertRaisesRegex(SystemExit, 'other.md'):
            self.rest(self.b, 'H2')
        self.assertEqual(self.git(self.b, 'status', '--porcelain'), ' M other.md\n')
        self.assertEqual(self.origin_registry(), REGISTRY)


class RestRefusals(unittest.TestCase):
    NAMES = ('CLAUDE_CODE_ENTRYPOINT', 'HERDR_PANE_ID', 'CODEX_THREAD_ID', 'CLAUDE_CODE_SESSION_ID', 'HERDR_SOCKET_PATH')

    def setUp(self):
        self.saved = {name: os.environ.get(name) for name in self.NAMES}
        self.patched = {name: getattr(agent, name) for name in ('api', 'edit_registry', 'agent_apply', 'LOCAL_ENDPOINT')}

    def tearDown(self):
        for name, value in self.saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        for name, value in self.patched.items():
            setattr(agent, name, value)

    cancel_on_post = False

    def fake_ovis(self, asked):
        """this PC's Ovis as agent_rest asks it: a Codex D0 in pane w7:2 on conversation KEY"""
        def api(method, path, body=None, **where):
            asked.append((method, path, body))
            if path in (f'agent-power?key={KEY}', 'agent-power?pane=w7%3A2'):
                return 200, {'key': KEY, 'kind': 'codex', 'cwd': '/w', 'code': 'D0', 'pane': 'w7:2'}
            if path == 'agent-power?pane=w8%3A1':
                message = '사용자가 끄기를 취소했다. 하던 일을 계속한다'
                return 409, {'error': {'code': 'refused', 'message': message, 'msg': {'code': 'power.held_back'}}}
            if path.startswith('agent-power?'):
                return 409, {'error': {'message': '이 창에는 끌 수 있는 에이전트가 없음'}}
            if path == 'reachable':  # a Codex whose title is no "CODE: …" is not found here
                return 200, {'agents': [{'pane': 'w7:2', 'code': 'Fix the login page'}]}
            if path == 'agent-power' and method == 'POST':
                if self.cancel_on_post:
                    message = '사용자가 끄기를 취소했다. 하던 일을 계속한다'
                    return 409, {'error': {'code': 'refused', 'message': message, 'msg': {'code': 'power.held_back'}}}
                return 200, {'closing': True}
            raise AssertionError(path)
        agent.api = api
        agent.LOCAL_ENDPOINT = 'unix:/nonexistent'

    def test_a_codex_shell_without_its_pane_finds_it_by_its_conversation(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        os.environ['CODEX_THREAD_ID'] = KEY
        asked, saved = [], []
        self.fake_ovis(asked)
        agent.edit_registry = lambda change, message, sender: saved.append(message) or 'D0'
        self.assertEqual(agent.agent_rest(None, None, None, None), 0)
        self.assertEqual(saved, ['D0 쉼'])
        self.assertEqual(asked[0][:2], ('GET', f'agent-power?key={KEY}'))
        self.assertEqual(asked[-1], ('POST', 'agent-power', {'action': 'rest', 'pane': 'w7:2'}))
        # a conversation Ovis does not know: refused, the registry as it was
        os.environ['CODEX_THREAD_ID'] = '99999999-9999-4999-8999-999999999999'
        with self.assertRaises(SystemExit):
            agent.agent_rest(None, None, None, None)
        self.assertEqual(saved, ['D0 쉼'])

    def test_rest_with_own_code_still_closes_this_window_using_ovis_resume(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        os.environ['CODEX_THREAD_ID'] = KEY
        for pane in ('', 'w7:2'):
            os.environ['HERDR_PANE_ID'] = pane
            query = 'pane=w7%3A2' if pane else f'key={KEY}'
            for code, session, cwd, sender in [('D0', None, None, None), ('D0', None, None, 'D0'),
                                               ('D0', 'other-session', '/other', 'D0'), ('d0', None, None, None)]:
                with self.subTest(pane=pane, code=code, session=session, sender=sender):
                    asked = []
                    self.fake_ovis(asked)
                    lines = ['## 에이전트', '', '| 코드 | 상태 | 이어 받기 |', '|---|---|---|', '| D0 | 일함 | |']
                    agent.edit_registry = lambda change, message, sender: change(lines)
                    self.assertEqual(agent.agent_rest(code, session, cwd, sender), 0)
                    self.assertEqual(agent.cells(lines[4]), ['D0', '쉼', f'{KEY} · /w'])
                    self.assertEqual(asked, [('GET', f'agent-power?{query}', None),
                                             ('POST', 'agent-power', {'action': 'rest', 'pane': 'w7:2'})])

    def test_rest_with_another_code_and_resume_edits_only_that_row(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        for name, value in [('CODEX_THREAD_ID', KEY), ('HERDR_PANE_ID', 'w7:2')]:
            with self.subTest(name=name):
                os.environ[name] = value
                asked = []
                self.fake_ovis(asked)
                lines = ['## 에이전트', '', '| 코드 | 상태 | 이어 받기 |', '|---|---|---|', '| D0 | 일함 | |', '| D1 | 쉼 | |']
                agent.edit_registry = lambda change, message, sender: change(lines)
                self.assertEqual(agent.agent_rest('D1', 'other-session', '/other', 'D0'), 0)
                self.assertEqual(agent.cells(lines[4]), ['D0', '일함', ''])
                self.assertEqual(agent.cells(lines[5]), ['D1', '쉼', 'other-session · /other'])
                self.assertEqual([method for method, *_ in asked], ['GET'])
                os.environ.pop(name)

    def test_rest_with_another_code_needs_both_session_and_folder(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        os.environ['CODEX_THREAD_ID'] = KEY
        asked = []
        self.fake_ovis(asked)
        agent.edit_registry = lambda *args: self.fail('must not edit the registry')
        for session, cwd in [(None, None), (KEY, None), (None, '/other')]:
            with self.assertRaises(SystemExit) as caught:
                agent.agent_rest('D1', session, cwd, 'D0')
            for text in ['이 창의 코드는 D0', '인자 없이 `dure agent rest`', '다른 에이전트의 명부 줄만', 'dure agent rest CODE --session ID --cwd DIR']:
                self.assertIn(text, str(caught.exception))
        self.assertEqual([method for method, *_ in asked], ['GET'] * 3)

    def test_rest_with_code_and_resume_still_needs_a_known_window(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        asked = []
        self.fake_ovis(asked)
        agent.edit_registry = lambda *args: self.fail('must not edit the registry')
        os.environ['CODEX_THREAD_ID'] = 'unknown-session'
        for code in ['D0', 'D1']:
            with self.assertRaises(SystemExit):
                agent.agent_rest(code, KEY, '/w', 'D0')
        self.assertEqual([method for method, *_ in asked], ['GET', 'GET'])

    def test_a_cancelled_off_refuses_the_command_before_the_registry(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        os.environ['HERDR_PANE_ID'] = 'w8:1'
        asked, saved = [], []
        self.fake_ovis(asked)
        agent.edit_registry = lambda change, message, sender: saved.append(message) or 'H2'
        with self.assertRaises(SystemExit) as caught:
            agent.agent_rest(None, None, None, None)
        self.assertEqual(str(caught.exception), '사용자가 끄기를 취소했다. 하던 일을 계속한다')
        self.assertEqual(saved, [])
        self.assertEqual([one[:2] for one in asked], [('GET', 'agent-power?pane=w8%3A1')])

    def test_a_cancel_while_the_row_was_saved_puts_it_back(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        os.environ['CODEX_THREAD_ID'] = KEY
        asked, rows = [], {'D0': ('일함', '')}
        self.fake_ovis(asked)
        self.cancel_on_post = True

        def edit(change, message, sender):  # the registry's row, as set_state leaves it
            lines = ['## 에이전트', '', '| 코드 | 상태 | 이어 받기 |', '|---|---|---|', f'| D0 | {rows["D0"][0]} | {rows["D0"][1]} |']
            change(lines)
            row = agent.cells(lines[4])
            rows['D0'] = (row[1], row[2])
            return 'D0'
        agent.edit_registry = edit
        with self.assertRaises(SystemExit) as caught:
            agent.agent_rest(None, None, None, None)
        self.assertEqual(str(caught.exception), '사용자가 끄기를 취소했다. 하던 일을 계속한다')
        self.assertEqual(rows['D0'], ('일함', ''))
        # the row could not be put back: said
        rows['D0'] = ('일함', '')

        def stuck(change, message, sender):
            if '일함' in message:
                raise SystemExit('the push was refused 4 times: nothing changed')
            return edit(change, message, sender)
        agent.edit_registry = stuck
        with self.assertRaises(SystemExit) as caught:
            agent.agent_rest(None, None, None, None)
        self.assertIn('되돌리지 못했다', str(caught.exception))
        self.assertEqual(rows['D0'][0], '쉼')

    def test_wake_says_the_names_failed_not_the_registry(self):
        os.environ.pop('CLAUDE_CODE_ENTRYPOINT', None)
        agent.edit_registry = lambda change, message, sender: 'H2'

        def no_answer(codes, fetch=False):
            raise agent.NoAnswer('connection refused')
        for apply, exit in ((no_answer, agent.WAKE_NAMES_FAILED), (lambda codes, fetch=False: 1, agent.WAKE_NAMES_FAILED), (lambda codes, fetch=False: 0, 0)):
            agent.agent_apply = apply
            self.assertEqual(agent.agent_wake('H2', None), exit)

    def test_a_print_run_is_refused(self):
        os.environ['CLAUDE_CODE_ENTRYPOINT'] = 'sdk-cli'
        for call in (lambda: agent.agent_rest(None, None, None, None), lambda: agent.agent_rest('H2', KEY, '/w', None), lambda: agent.agent_wake('H2', None)):
            with self.assertRaises(SystemExit) as caught:
                call()
            self.assertIn('claude -p', str(caught.exception))

    def test_outside_a_window_only_a_code_with_session_and_folder_edits_the_registry(self):
        for name in self.NAMES:
            os.environ.pop(name, None)
        agent.api = lambda *args, **kwargs: self.fail('must not ask Ovis')
        lines = ['## 에이전트', '', '| 코드 | 상태 | 이어 받기 |', '|---|---|---|', '| H2 | 일함 | |']
        agent.edit_registry = lambda change, message, sender: change(lines)
        with self.assertRaises(SystemExit) as caught:
            agent.agent_rest(None, None, None, None)
        self.assertIn('own window', str(caught.exception))
        # with a code: the session and folder are wanted
        for session, cwd in [(None, None), (None, '/w'), (KEY, None)]:
            with self.assertRaisesRegex(SystemExit, 'CODE --session ID --cwd DIR'):
                agent.agent_rest('H2', session, cwd, None)
        self.assertEqual(agent.agent_rest('H2', KEY, '/outside', None), 0)
        self.assertEqual(agent.cells(lines[4]), ['H2', '쉼', f'{KEY} · /outside'])


class MessageSchedule(unittest.TestCase):
    AT = 1893456000000  # 2030-01-01 00:00:00 UTC
    ID = '7b834477-b4b1-484b-9bc3-a758c584d107'

    def schedule(self, **changes):
        return {'id': self.ID, 'at': self.AT, 'createdAt': self.AT - 1000, 'state': 'pending',
                'text': '다시 확인', 'messageId': None, 'why': None, 'from': 'X0', 'to': 'X1@pc1', **changes}

    def call(self, argv, reply=(200, {}), stdin=''):
        output, errors = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['agent.py', 'msg', '--from', 'X0', *argv]), \
             patch.object(sys, 'stdin', io.StringIO(stdin)), patch.object(agent, 'api', return_value=reply) as api, \
             patch.object(agent.time, 'time', return_value=self.AT / 1000 - 10), \
             redirect_stdout(output), redirect_stderr(errors):
            try:
                code = agent.main()
            except SystemExit as exit:
                code = exit.code
        return code, output.getvalue(), errors.getvalue(), api

    def test_create_parses_offset_and_stdin(self):
        for at in ('2030-01-01T09:00:00+09:00', '2030-01-01T00:00:00Z', '2029-12-31T19:00:00-05:00'):
            code, output, _, api = self.call(['--at', at, 'X1@pc1', '-'], (200, {'schedule': self.schedule()}), '두 줄\n본문\n')
            self.assertEqual(code, 0)
            api.assert_called_once_with('POST', 'message-schedule', {'from': 'X0', 'to': 'X1@pc1', 'text': '두 줄\n본문\n', 'at': self.AT})
            self.assertIn(self.ID, output)
            self.assertIn('예약됨', output)

    def test_list_and_cancel(self):
        sent = self.schedule(state='sent', messageId='0101-1')
        failed = self.schedule(state='failed', why='대상이 없음')
        code, output, _, api = self.call(['--scheduled'], (200, {'schedules': [sent, failed]}))
        self.assertEqual(code, 0)
        api.assert_called_once_with('GET', 'message-schedule?from=X0')
        for expected in ('메시지 생성됨', '#0101-1', '실패', '대상이 없음', '다시 확인'):
            self.assertIn(expected, output)
        code, output, _, api = self.call(['--cancel', self.ID], (200, {'schedule': self.schedule(state='cancelled')}))
        self.assertEqual(code, 0)
        api.assert_called_once_with('POST', 'message-schedule', {'from': 'X0', 'cancel': self.ID})
        self.assertIn('취소됨', output)
        code, output, _, _ = self.call(['--scheduled'], (200, {'schedules': []}))
        self.assertEqual(code, 0)
        self.assertIn('예약한 메시지가 없습니다', output)

    def test_bad_arguments_never_ask_hub(self):
        at = '2030-01-01T09:00:00+09:00'
        for argv in ([], ['X1'], ['--at', at], ['--at', at, 'X1'],
                     ['--at', 'bad', 'X1', 'text'], ['--at', '2030-01-01T09:00:00', 'X1', 'text'],
                     ['--at', '2029-01-01T00:00:00Z', 'X1', 'text'],
                     ['--at', at, '--re', 'x', 'X1', 'text'], ['--scheduled', '--re', 'x'],
                     ['--cancel', self.ID, '--scheduled'], ['--scheduled', 'X1'], ['--cancel', self.ID, 'X1', 'text']):
            with self.subTest(argv=argv):
                code, _, _, api = self.call(argv)
                self.assertEqual(code, 2)
                api.assert_not_called()

    def test_hub_refusal(self):
        code, _, errors, api = self.call(['--cancel', self.ID], (409, {'error': {'message': '이미 전송됨'}}))
        self.assertEqual(code, 2)
        self.assertIn('이미 전송됨', errors)
        api.assert_called_once()

    def test_ordinary_message_and_reply(self):
        reply = (200, {'message': {'id': '0101-2', 'to': 'X1', 'state': 'read'}})
        for argv, body in ((['X1', 'hello', 'world'], {'from': 'X0', 'to': 'X1', 'text': 'hello world'}),
                           (['--re', '0101-1', 'X1', '-'], {'from': 'X0', 'to': 'X1', 'text': 'reply\n', 're': '0101-1'}),
                           (['X1', '--re', '0101-1', 'reply'], {'from': 'X0', 'to': 'X1', 'text': 'reply', 're': '0101-1'}),
                           (['--', 'X1', '--re', 'literal'], {'from': 'X0', 'to': 'X1', 'text': '--re literal'}),
                           (['X1', '--re', '0101-1', '--', '-literal'], {'from': 'X0', 'to': 'X1', 'text': '-literal', 're': '0101-1'})):
            code, output, _, api = self.call(argv, reply, 'reply\n')
            self.assertEqual(code, 0)
            api.assert_called_once_with('POST', 'message', body)
            self.assertIn('읽음', output)


if __name__ == '__main__':
    sys.exit(not unittest.main(exit=False).result.wasSuccessful())
