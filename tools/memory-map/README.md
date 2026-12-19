# memory-map

이 서버의 Claude Code 세션 · 메모리 폴더 · 메모리 · 메모리가 가리키는 경로를 볼트 노트로 만든다. 결과는 `_dure/gen/<서버>/memory-map/`, 진입 노트는 `00-memory-map.md`.

## 실행
- `dure memory-map --commit`: 평소 실행 ("볼트 메모리 지도 갱신해"). 자기 잠금과 vault-git 잠금(`<볼트>/.git/vault-git.lock`) → 볼트에 다른 미커밋 변경이 있으면 건너뜀 → `git pull --rebase` → 생성 → 바뀐 게 있으면 `_dure/gen/<서버>/memory-map/`만 커밋 · push.
- `--dry-run`: 쓰지 않고 바뀔 파일 목록만 출력.
- 옵션 없이: 파일만 쓰고 커밋하지 않음 (시험용). 다음 `--commit` 실행 때 되돌린 뒤 다시 만든다.
- 필요한 것: `~/.config/dure/pc`에 PC 이름 한 줄(`dure init`이 쓴다). 볼트는 `$VAULT`, 없으면 `$DURE_VAULT`(dure가 넘긴다), 없으면 `~/.config/dure/vault`에 적힌 경로. 셋 다 없으면 멈춘다. Python 3.7+, 표준 라이브러리만.
- PC 로컬 파일: `~/.cache/dure/memory-map/`(`session-agents.json` 세션 ID → 에이전트 이름 기록, 잠금 파일), 실행 기록 `~/.local/state/dure/logs/memory-map.log`.

## 자동 실행 (cron)
PC마다 하루 1회 `dure memory-map --commit`으로 돌린다. 켤 PC와 시각은 그 PC 노트의 값 `memory_map_at`(crontab 시각, 예 `"0 7 * * *"`)이 정하고, cron 줄은 install.sh가 `# dure` 줄로 둔다(두레 저장소 README "Places on a PC"). 새 PC는 볼트 전용 deploy key가 설정된 뒤에 켠다.

## 무엇을 읽나 (메타데이터만)
| 대상 | 출처 | 노트 폴더 |
|---|---|---|
| 세션 | `~/.claude/sessions/*.json` 중 프로세스가 살아 있는 것. 이름 = 세션 이름의 `:` 앞부분, 없으면 tmux 세션 이름, 없으면 pid | `sessions/` |
| 메모리 폴더 | `~/.claude/projects/*/memory` + 세션 시작 폴더로 정해지는 폴더 (`autoMemoryDirectory` 설정 반영) | `folders/` |
| 메모리 | 폴더 안 `*.md` (MEMORY.md 제외)의 frontmatter: name, description, type, originSessionId. 수정일은 파일 시각 | `memory/` |
| 경로 | 메모리 본문에 적힌 경로 | `paths/` |

메모리 본문은 볼트에 옮기지 않는다. 본문에서는 `[[링크]]`와 경로만 뽑는다. 비밀번호 · 토큰 모양의 문자열은 가린다.

## 판단 규칙
- **작성 에이전트:** originSessionId를 지금 실행 중인 세션, 또는 이 서버에서 전에 본 세션 기록(`session-agents.json`)과 맞춘다. 둘 다 없으면 `unknown`.
- **링크:** `[[x]]`를 같은 폴더의 name → 파일 이름 → 종류 접두어(`feedback_` 등)를 뗀 파일 이름 → 다른 폴더 순으로 찾는다. 메모리가 아니면 볼트 노트 이름에서 찾는다. 못 찾으면 깨진 링크.
- **경로:**
  - 절대 경로 (`~/…`, `/…`): 있음 / 없음.
  - 상대 경로 (백틱 안, `/` 포함): 기준 폴더(시작 폴더 → 같은 메모리에 적힌 폴더와 그 상위 → 볼트 → 홈)에 붙여 본다. 없으면 시작 폴더와 볼트 아래 3단계까지 첫 폴더 이름으로 찾는다 (`match: search`). 그래도 없으면 "찾지 못한 상대 경로". 옛 경로일 수도, 문맥상 다른 폴더 기준일 수도 있어 사람이 판단한다.
  - `<…>`, `{…}`, `*`, `...`, `YYYY` 같은 자리표시가 나오면 그 앞까지만 쓴다.
- **경고:** 없는 경로, 찾지 못한 상대 경로, 깨진 링크, MEMORY.md 목록과 파일 불일치.

## 노트 이름
`<이름>@<서버>`. 경로 노트는 `/`를 `-`로 바꾼다 (예: `~-.claude-scripts@server1`). 찾지 못한 상대 경로는 `rel-`로 시작한다. 실행할 때마다 같은 입력이면 같은 내용이 나오므로, 바뀐 것이 없으면 커밋도 없다. 마지막으로 바뀐 시각은 `status@<서버>.md`에만 적는다.

## 수정 규칙
개발 부서가 볼트 도구의 코드를 고치고, 사서 부서가 볼트 규칙에 맞는지 검토한다. 바꿀 때마다 `tools/CHANGELOG.md`에 덧붙이고, dure 저장소의 branch에서 고쳐 검토 뒤 main에 합친다(저장소 README).
