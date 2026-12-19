# 빈 볼트의 틀

이 폴더는 빈 두레 볼트의 나무를 그대로 둔 것이다. 파일을 열어 보면 그 자리의 꼴이 보인다. 꼴의 규칙은 `core/formats/`([[vault-format]], [[system-files]], [[doc-standard]])에 있고, 이 틀은 그 규칙대로 쓴 첫 판이다.

`dure init`이 이 틀로 빈 볼트를 세우고 첫 프로젝트를 연다. 프로젝트와 파트를 새로 여는 명령도 같은 틀을 쓴다. 틀은 볼트의 `_dure/core/`로 복사하지 않고 dure clone에서 읽는다. 볼트에 같은 이름의 파일이 둘이 되면 이름만 쓴 링크가 갈리기 때문이다.

## 나무
```
CLAUDE.md                                  Claude의 입구
AGENTS.md                                  Codex와 그 밖의 엔진의 입구
_dure/agents.md                            명부(기획, 사서 두 부서로 시작)
_dure/personal/rules/00-access.md          이 볼트만의 규칙
_dure/personal/instructions.md             사용자의 지시(비어 있음)
_dure/personal/notices.md                  공지(비어 있음)
_dure/personal/map.md                      지도(version만)
_dure/personal/00-skills.md                스킬 목록
_dure/personal/기획/skills/dept-plan/      기획 부서의 일하는 법
_dure/personal/사서/skills/dept-library/   사서 부서의 일하는 법
{{group}}/{{project}}/00-{{project}}.md                    첫 장
{{group}}/{{project}}/parts/{{code}}-00_management.md      management 파트
{{group}}/{{project}}/parts/{{code}}-{{nn}}_{{part}}.md    파트(init은 만들지 않는다. 파트를 열 때 쓴다)
{{group}}/{{project}}/docs/결정.md                         결정
```
- PC 노트의 틀은 저장소의 `templates/pc.md`이고, 자리는 `_dure/personal/pcs/<pc>.md`다.
- `log/`는 빈 폴더라 두지 않는다. 기록을 쓸 때 `log/YYYYMM/`을 만든다.
- `_dure/core/`는 업데이트 명령이 저장소의 `core/rules/`와 `core/formats/`로 채운다. `_dure/gen/`은 명령이 만든다.

## 변수
코드가 채우는 것은 `{{이름}}`이다. 파일 이름과 본문 모두에 쓴다. 본문의 `<…>`는 팀장이나 사용자가 손으로 채운다.

| 변수 | 뜻 | 예 |
|---|---|---|
| `{{group}}` | 그룹: `research`, `admin`, `misc` | `research` |
| `{{project}}` | 프로젝트 폴더 이름이자 첫 장의 제목 | `catalysis` |
| `{{code}}` | 프로젝트 코드(영문 대문자 둘이나 셋) | `CT` |
| `{{lead}}` | 팀장의 코드 | `L1` |
| `{{pc}}` | 그 파일을 쓰는 에이전트(첫 장과 management는 팀장, 파트는 파트장)의 PC | `pc1` |
| `{{date}}` | 연 날 `YYYY-MM-DD` | `2026-01-05` |
| `{{members}}` | management "부서에 알리기"의 처음 담당. 코드를 `, `로 잇는다. 적어도 팀장 | `L1, W1` |
| `{{nn}}` | 파트 번호 두 자리(파트 틀만) | `01` |
| `{{part}}` | 파트 제목, 낱말을 하이픈으로(파트 틀만) | `문헌-조사` |
| `{{owner}}` | 파트장의 코드(파트 틀만) | `L2` |
