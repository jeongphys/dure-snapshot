# dure tools CHANGELOG

공용 툴 변경 기록. 맨 아래에 덧붙이기만 한다. 규칙: [볼트 규칙](../core/rules/vault-rules.md). 지난 항목은 당시의 동작이며 현재 사용법은 각 도구의 README에 있다.
형식: `### 날짜 · 담당 역할 · 툴` 아래에 승인 / 변경 / 이유. 같은 내용을 커밋 메시지에 쓴다.

### 2026-10-13 · 사서 부서 · memory-map
- 승인: 사용자, 메모리 지도 1단계와 사서 부서의 도구 수정 승인.
- 변경: `memory-map/memory_map.py` v1, `memory-map/README.md` 신규. 세션 → 메모리 폴더 → 메모리 → 링크 → 경로(있음/없음) 노트를 `_hub/_gen/<서버>/memory-map/`에 만든다. `--commit` (잠금, 다른 미커밋 변경이 있으면 건너뜀, pull --rebase, 바뀐 경우만 커밋 · push), `--dry-run`.
- 이유: 서버의 에이전트 메모리가 어떻게 퍼져 있고 무엇을 가리키는지, 끊긴 경로가 어디인지 볼트에서 보기 위해 (2026-10-13 설계 결정).

### 2026-10-14 · 사서 부서 · memory-map
- 승인: 사용자, 메모리 지도 1단계 안의 보완과 사용법 정리.
- 변경: `memory_map.py` v1.1 — 진입 노트 제목 `깨진 [[링크]]`를 `깨진 링크`로 (그래프에 없는 노트 "링크"가 생기던 문제). 없는 경로 노트에 태그 `memory-map/missing`, 경고가 있는 메모리 노트에 태그 `memory-map/warning` 추가.
- 이유: 그래프 뷰에서 색 구분을 태그 검색으로 확실하게 하기 위해.

### 2026-10-14 · 사서 부서 · memory-map
- 승인: 사용자, 한 시간 간격의 자동 실행을 하루 한 번으로 변경.
- 변경: `memory-map/README.md`에 자동 실행(cron) 절 추가 — 서버마다 하루 1회(예: 매일 07:00), crontab 한 줄. 스크립트는 바뀌지 않음. 당시 볼트 규칙의 "1시간마다"를 "하루 1회"로.
- 이유: 실행 주기 결정 변경 (1시간 → 하루 1회).

### 2026-10-18 · 사서 부서 · memory-map
- 승인: 사용자, 터미널 멀티플렉서 이전에 따른 메모리 지도 변경.
- 변경: `memory_map.py` 세션의 에이전트 이름을 "세션 이름의 `:` 앞부분 → 없으면 tmux 세션 이름 → 없으면 pid"로 (전에는 tmux 세션 이름 → 세션 이름 전체 → pid). VERSION 1.2. README 세션 행.
- 이유: 에이전트를 herdr로 옮기면 등록 파일에 tmux 필드가 없어 세션의 노트 이름이 바뀔 수 있다. 시험한 세션 10개는 새 규칙에서도 이름이 같았다(10-18 확인).

### 2026-10-19 · 사서 부서 · vault-git (새 도구)
- 승인: 사용자, 여러 에이전트가 쓰는 볼트 Git 잠금 도구의 시험 운영.
- 변경: `_hub/tools/vault-git/`(vault-git, README) 추가. 볼트 git을 `.git/vault-git.lock` 잠금 아래에서 실행하고, save는 준 경로만 커밋한다. 당시의 볼트 규칙에 "에이전트는 볼트 git을 vault-git으로" 등을 더함.
- 이유: 여러 PC에 볼트 사본이 있고 한 사본을 여러 에이전트가 함께 쓴다. 10-18 동시 fetch로 한 에이전트의 `git pull --rebase`가 실패했다.

### 2026-10-20 · 사서 부서 · skill-link (새 도구), _hub/skills
- 승인: 사용자, 스킬 자리 `_hub/skills/<이름>/SKILL.md`, 목록 노트는 사서 부서, 각 PC는 `~/.claude/skills`·`~/.codex/skills`에 link.
- 변경: `_hub/tools/skill-link/`(skill-link, README), `_hub/skills/00-skills.md`(목록 노트) 추가.
- 이유: 공용 스킬 원본을 볼트 한 곳에 두고 PC마다 같은 명령으로 link한다. 10-20 시험 PC에서 Claude Code 2.1.304와 Codex 0.163.0이 symlink된 스킬 폴더를 읽는 것을 임시 스킬로 확인했다.

### 2026-11-09 · 사서 부서 · skill-link, memory-map (두레 5단계 준비)
- 승인: 사용자, 볼트의 `_hub`를 `_dure`로 옮기는 구조 변경.
- 변경: skill-link는 `_dure/skills`가 있으면 그것을, 없으면 `_hub/skills`를 원본으로 쓴다. 두 자리를 가리키는 link를 모두 이 도구의 것으로 보고, `--apply`가 옛 자리 link를 새 자리로 고친다("고침"). memory-map은 `_dure`가 있으면 `_dure/gen/<pc>/`, 없으면 `_hub/_gen/<pc>/`에 쓴다. PC 이름은 `~/.config/dure/pc`(없으면 옛 server 파일)에서 읽는다. VERSION 1.3.
- 이유: 옮기는 커밋 전후 어느 쪽에서 불러도 돌게 하려고. 옮기기 전에는 동작이 같다(시험 PC 확인: skill-link 16개 ok, memory-map은 GEN_ROOT `_hub/_gen`).
- 시험: 빈 시험 볼트에서 `_hub`를 `_dure`로 옮기고 스킬 하나를 지웠다. dry-run은 "옛자리"와 "낡음"을 보였고, `--apply`는 link를 새 자리로 고치고 사라진 스킬의 link를 지웠다.

### 2026-11-09 · 사서 부서 · vault-git, skill-link, memory-map, skills/vault-record → dure 저장소 (두레 6b)
- 근거: 사용자 승인, 공용 도구와 스킬을 본체 저장소에 옮김. 이 파일 위쪽은 볼트 `_hub/tools`·`_dure/tools` 시절의 기록이다.
- 바뀐 것:
  - 세 도구가 볼트를 자기 자리에서 찾지 않는다. `$VAULT` → `$DURE_VAULT`(dure 명령이 넘긴다) → 이전의 고정 볼트 경로 순으로 찾는다.
  - skill-link의 원본이 둘이 되었다. 시스템 스킬은 저장소 `skills/`(`$DURE_HOME`, 없으면 이 파일에서 두 단계 위), 사용자 스킬은 볼트 `_dure/skills/`다. 같은 이름이면 시스템 스킬을 걸고 "겹침"으로 알린다(종료 1). 두 원본과 옛 `_hub/skills`를 가리키는 link는 모두 이 도구의 것이고, `--apply`가 지금 원본으로 고친다.
  - memory-map은 `--commit` 동안 vault-git 잠금을 쥔다. 캐시는 `~/.cache/dure/memory-map/`(옛 이전 볼트 이름을 딴 캐시의 `session-agents.json`을 한 번 옮겨 온다), 로그는 `~/.local/state/dure/logs/memory-map.log`, 출력은 볼트 `_dure/gen/<pc>/`다. VERSION 1.4.
  - skills/vault-record: 볼트 결정 ID 줄과 볼트 링크를 빼고, 규칙은 그대로 두었다.
- 시험(별도 worktree에서): `vault-git run -- status -sb`가 돌았다. skill-link는 dry로 16개(시스템 2, 볼트 14)를 보였고 겹침 2(볼트 사본이 아직 있음)와 옛자리 4를 냈다. memory-map `--dry-run`은 추가 31·수정 25·삭제 18로 돌았다.

### 2026-11-11 · 사서 부서 · vault-git, skill-link, memory-map, skills/vault-record: 설치별 고정값을 뺌 (dure init과 사용자 값 걷기)
- 근거: 본체에서 이전 설치의 고정 경로를 걷어내고 `dure init`으로 설정.
- 바뀐 것:
  - 세 도구가 볼트를 `$VAULT` → `$DURE_VAULT`(dure 명령이 넘긴다) → `~/.config/dure/vault`(경로 한 줄, `dure init`과 install이 쓴다) 순으로 찾고, 없거나 폴더가 아니면 "dure init"을 말하고 멈춘다(종료 1). 이전의 고정 볼트 경로 기본값을 뺐다. 볼트는 `main`에서 찾으므로 `--help`는 볼트 없이 된다.
  - memory-map: PC 이름은 `~/.config/dure/pc`만 읽는다(옛 server 파일 대체를 뺐다). 옛 캐시 옮기기와 `_hub/_gen` 건너뛰기를 뺐다. VERSION 1.5.
  - skill-link: 옛 `_hub/skills`를 이 도구의 link로 보지 않는다. 남은 link가 없음을 이 PC에서 확인했다.
  - skills/vault-record: `<서버>`는 `~/.config/dure/pc`만, 볼트 자리는 `~/.config/dure/vault`(dure 안에서는 `$DURE_VAULT`). 예의 PC·폴더·결정 이름을 일반 이름(server1, mac1, ops, alpha, AB)으로, 메시지 assertion을 `dure msg` 꼴로 바꿨다.
  - README 셋에서 설치별 PC 이름과 볼트 자리를 뺐다.
- 시험(이 worktree): 볼트 설정이 없으면 세 도구가 멈추고 메시지를 낸다. `~/.config/dure/vault`만 있을 때(HOME을 시험 폴더로) vault-git이 그 볼트에서 돈다. 없는 폴더를 적으면 멈춘다. `DURE_VAULT`를 주면 skill-link 출력이 배포판과 같고, memory-map `--dry-run`이 돈다.

### 2026-11-11 · 사서 부서 · skills/vault-record: 이름과 폴더를 명부로
- 근거: 에이전트 공식 이름과 명부 `_dure/agents.md` 도입. agent-message에도 같은 규칙을 적용한다.
- 바뀐 것: 1절 `<에이전트>`는 세션 이름의 `:` 앞이 아니라 명부의 코드다(표시 이름은 자유). 폴더는 자기 기호의 폴더이고 기록도 거기에 둔다(기호 하나 = 폴더 하나).

### 2026-11-11 · 사서 부서 · skills/vault-record: 볼트 자리는 dure where vault
- 근거: 자리 조회는 `dure where`로 하고 스킬에 고정 경로를 넣는 일을 피한다.
- 바뀐 것: 1절과 description의 볼트 자리를 `cat ~/.config/dure/vault`에서 `dure where vault`로.

### 2026-12-17 · 개발 부서 · skill-link
- 근거: 스킬 지도와 시작 안내의 분류를 맞춤.
- 변경: `dure skills map`과 부원의 시작 안내가 같은 함수에서 스킬 이름과 범위, 팀을 읽는다. 팀 안내에는 자기 팀에 속하는 스킬 이름만 넣는다.
- 이유: 스킬을 더하거나 팀을 바꿔도 지도와 시작 안내가 함께 바뀌게 한다.

### 2026-12-17 · 개발 부서 · skill-link
- 근거: 팀을 부서로 부르는 구조 변경.
- 변경: `dure skills map`과 시작 안내에서 범위를 공용과 부서로 나눈다. 예전 범위와 필터에서 팀은 부서로, 부장은 기획 부서로 읽는다. memory-map 설명의 역할 이름도 맞췄다.
- 이유: 볼트의 스킬 정보를 바꾸기 전후에 같은 분류로 보이게 한다.
