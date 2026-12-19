---
type: guide
status: active
---
# 문서 규격
> 요약: 프로젝트의 문서를 같은 뼈대로 두는 규격이다. 문서 종류, version 쌓기, 수치와 근거 수준, ID, 볼트와 큰 파일 저장소와 서버의 분담, 결과 로그를 정한다. 문서가 놓이는 자리는 [[vault-format]] 3절 "문서와 자료", 기록과 결정의 쓰는 법은 스킬 vault-record에 있다.

원본은 dure 저장소의 `core/formats/doc-standard.md`이고, 볼트에는 사본 `_dure/core/formats/doc-standard.md`로 온다. 프로젝트마다 다른 것(core document의 종류, 경로 약어, 수치의 등급 정의)은 그 프로젝트의 첫 장에 둔다.

## 1. 문서 종류
모든 노트의 머리: 속성 → `# 제목` → `> 요약: … · 사용자 할 일: …` → 고정 절.

| 종류 | 역할 | owner | 속성 | 고정 절 |
|---|---|---|---|---|
| 첫 장 `00-<프로젝트>` | 프로젝트의 입구. 꼴은 vault-format 3절 | 팀장 | `type: project` 외 vault-format 3절 | 목표 / 프로젝트 규칙 / 팀원 / 열린 파트 / 후보 파트 |
| core document | 정리된 지식. 승인 뒤에는 고치지 않고 새 version을 낸다 | 그 version을 쓴 이 | type: draft, status, owner, date, version, supersedes, project | Changes / 문서별 본문 |
| dated note | 한 시점의 정리(조사, 평가, 구성안, 회의, 발표 노트) | 쓴 이 | type: draft 또는 meeting, status, owner, date, project | 노트마다 다르다. 검토 중에는 쓴 이가 고치고, done 뒤에는 고정한다 |
| 기록과 결정 | 한 일의 기록, 사용자가 정한 것 | 쓴 이 | 로그는 type: log, owner, date, part | 스킬 vault-record |
| working doc | 한 에이전트가 제자리에서 고쳐 가는 계획과 실측 | 그 에이전트 | type: draft, status: active, owner | 자체 형식. 주장에 쓰는 값은 values table로 올린다 |

core document의 머리:
```
---
type: draft
status: review                       # review → active → superseded
owner: <코드>@<pc>
date: YYYY-MM-DD                     # 이 version을 볼트에 낸 날(원문을 쓴 날은 Changes에)
version: v0.2
supersedes: "[[<프로젝트>-<문서>_v0.1]]"
project: "[[00-<프로젝트>]]"
---
# <프로젝트> <문서> v0.2
> 요약: 이 version에서 바뀐 것 · 사용자 할 일: Changes를 보고 승인(status를 active로)
## Changes    ID마다 무엇을, 왜, 근거 기록의 링크
## …          문서별 본문
```
- core document의 이름 앞에는 프로젝트 이름을 붙여 볼트 전체에서 겹치지 않게 한다. 그래서 `_old/`로 옮겨도 이름 링크가 끊기지 않는다.
- core document는 필요해질 때만 만든다. 작은 갈래는 새 프로젝트를 만들지 않고 있는 프로젝트의 `docs/`에 둔다.
- 한 연구 물음의 설계와 진행 문서가 여럿으로 커지면 프로젝트 아래에 연구 단위 폴더를 둔다. 입구는 `00-`가 아니라 working doc `<연구 단위>.md`이고(`00-`는 첫 장), 기록과 결정은 프로젝트의 자리에 그대로 쓴다. 이런 문서의 이름은 다른 프로젝트와 겹칠 수 있으므로 링크는 경로로 쓴다.

## 2. version 쌓기
- 번호는 `_vX.Y`. 새 version마다 Y에 1을 더한다. X는 사용자가 정할 때만 올린다(예: 첫 투고본 v1.0). 원고 파일의 판 번호와는 따로 센다.
- 새 version을 내는 차례:
  1. 근거를 자기 기록에 먼저 쓴다.
  2. pull 뒤 active version을 복사해 다음 번호 파일을 만든다(status review, owner 자기, date 오늘, supersedes 이전 version).
  3. 고치고 Changes를 채운 뒤 save하고, 그 작업 줄의 요약과 `기록:`을 고친다.
- 문서 하나에 review version은 하나만 둔다. 이미 있으면 새 version을 내지 않고, 결과를 기록에 둔 뒤 작업 줄의 메모에 "반영 대기: `<version 이름>` 승인 뒤"라고 적는다. review version은 그것을 쓴 이만 고친다.
- 승인: 사용자가 Obsidian에서 새 version의 status를 active로 바꾼다(쓴 이에게 "승인"이라고 말해도 된다). 처음에는 모든 version을 사용자가 승인한다.
- 지난 version 정리: 새 version을 쓴 이가 다음 작업 때 한 커밋으로 이전 version을 superseded로 바꾸고 `docs/_old/`로 옮긴다. 본문은 그대로 둔다. "남의 노트를 고치지 않는다"의 하나뿐인 예외다.
- 반려: 쓴 이가 같은 version을 고친다. 버리기로 하면 superseded로 `_old/`에 두고 까닭은 쓴 이의 기록에 적는다.
- 끝난 문서 정리: dated note가 끝나면 쓴 이가 done으로 바꾸고 `_old/`로 옮긴다(파트 폴더 안의 것은 그 폴더의 `_old/`). 보류한 working doc도 요약 줄에 보류와 다시 열 때 볼 것을 적고 옮긴다. 본문은 그대로 둔다.
- 지금 기준: 에이전트는 `grep -l '^status: active' docs/*_v*.md`로 찾는다. 번호가 가장 큰 version이 review일 수 있으므로 기준은 언제나 active version이다. active가 둘이면(승인 뒤 정리 전) 번호가 큰 쪽이고, 아직 active가 없으면 review 중인 첫 version을 잠정 기준으로 쓴다.
- 사람은 첫 장에 둔 "Current versions" Base로 본다(`<폴더>`만 바꾼다):
```
filters:
  and:
    - file.inFolder("<폴더>/docs")
    - file.hasProperty("version")
    - 'note.status != "superseded"'
    - '!file.inFolder("<폴더>/docs/_old")'
views:
  - type: table
    name: Current versions
    order: [file.name, note.version, note.status, note.owner, note.date]
    sort:
      - property: file.name
        direction: ASC
      - property: note.date
        direction: DESC
```

## 3. 수치와 근거 수준 (수치가 있는 프로젝트)
- 수치는 active values table 한 곳에 둔다. 원정밀도 표가 다른 core document에 있으면 values table에는 그 표를 가리키는 행만 둔다.
- 행의 열: ID / 양 / 값 / 조건 / 근거 수준 / 등급 / 검증 / 원자료 / 비고. 조건이 다르면 같은 양도 다른 행이다.
- 근거 수준: 계산됨(계산 수준을 함께) / 추정 / 정적 종점만 / 예측 / 해석 / 확인 필요. 본문에는 문단 끝에 `[계산됨, PBE]`처럼 쓴다. 계산 설정 행(격자상수, 유전율, 계산 조건)은 "—".
- 등급(근거 수준과 검증과는 다른 축): 그 값을 낸 계산이 본문에 쓸 만큼 갖춰졌는지를 `production` / `screening` / `미정`으로 적는다. 계산한 에이전트가 매긴다. 각 등급의 정의는 첫 장이 가리킨다. 계산 설정 행은 "—".
- 검증(근거 수준과 다른 축): `잠정`(원자료와 대조 전) / `검증됨`(원자료의 값과 조건을 확인함. 확인한 이와 근거 기록의 링크를 적는다) / `불일치`(원자료와 다른 줄 알지만 보정을 미룸, 비고에 차이). 첫 version은 잠정이나 불일치에서 시작한다. 불일치 값에서 나온 값은 불일치로 두고 비고에 기대는 ID를 적는다.
- retired values 절에 옛 값과 그것을 대신하는 ID를 둔다. 지난 기록과 done인 dated note는 고치지 않는다.
- 다른 문서의 수치는 인용이다. 어긋나면 values table이 기준이다. 새로 넣거나 바꾸는 값에는 `0.95 eV (<코드>-N012)`처럼 ID를 붙이고, 값이 바뀌면 그 ID를 grep해 각 문서의 다음 version에 반영한다.
- 주장과 근거의 대조표는 report 한 곳에만 둔다. 주장의 근거 수준은 그 주장이 기대는 수치 가운데 가장 약한 것보다 높게 쓰지 않는다.

## 4. ID
- 주장 `<코드>-C01`, 수치 `<코드>-N001`, 결정 `^<코드>-d001`. `<코드>`는 프로젝트의 코드다.
- 한 번 준 ID는 뜻을 바꾸거나 다시 쓰지 않는다. 나누거나 버리면 새 ID를 주고 옛 행에 "대체 → …" 또는 "폐기"라고 적는다.

## 5. 결과 로그 (검증과 계산의 결과를 남길 때)
기록의 꼴은 스킬 vault-record 그대로이고, `결과물` 아래를 다섯 소절로 나눈다. 기록 하나에 주제 하나.
- 대상: 주장과 값의 ID, core document
- 방법: 새 계산인지, 있는 자료를 읽은 것인지
- 결과: 관측 / 해석 / 아직 판단할 수 없는 것을 나눠서
- 영향: 바꿔야 할 core document와 ID
- 원자료: 서버 경로, job ID, 확인 명령

## 6. 볼트, 큰 파일 저장소, 서버
| 곳 | 두는 것 | 잇는 법 |
|---|---|---|
| 볼트 | 첫 장, 파트, 기록, 결정, core document, dated note(글로 된 지식) | 볼트 안은 이름 링크 |
| 큰 파일 저장소(예: Drive) | 큰 파일과 정본 원본: 발표 덱, 원고 판, 녹음, 문헌 PDF, 큰 그림 | 첫 장의 표에만 저장소의 링크를 두고, 다른 노트는 저장소 안의 경로로 쓴다 |
| 여러 PC가 함께 고치는 작업 폴더(있을 때) | 자주 바뀌는 작은 작업 파일 | 볼트 안 경로로 쓴다 |
| 서버 | 계산 입출력과 그 README와 결과 파일(원자료), 그 자료를 돌리고 분석하는 코드 | 첫 장에서 경로 약어를 한 번 정하고 `X/…`처럼 쓴다 |
| 공유 원고 저장소(Overleaf 같은 것) | 원고 원문 | 볼트 안 git 제외 폴더에 사본 하나. 에이전트는 로컬 커밋까지, push는 사용자 승인 뒤 |
- 볼트가 큰 파일 저장소와 서버를 가리킨다. 서버의 문서는 볼트의 경로와 ID만 가리키고 결론을 다시 쓰지 않는다.
- 코드는 그 코드가 다루는 자료 곁에 둔다. 서버 자료를 다루는 도구는 서버에, 볼트를 다루는 도구는 dure 저장소 `tools/`에 둔다. 숫자와 해석은 볼트(core document, 기록)에 두고, 그림과 덱 같은 파일은 만든 곳과 큰 파일 저장소에 두어 볼트가 경로로 가리킨다.
- 결론은 볼트 한 곳에 쓴다. 사본을 두지 않는다(볼트 안의 큰 파일, 저장소 안의 볼트 md, 서버 안의 볼트 문서).
- PC마다 이 자리들은 `dure where vault|drive|sync|data`로 묻는다.
- 큰 파일 저장소에서는 복사와 옮기기만 한다. 지우기와 덮어쓰기는 사용자에게 묻는다. 같은 이름이 있으면 멈춘다. 볼트가 쓰는 맨 위 폴더 밖은 건드리지 않는다. 맨 위 폴더의 이름과 그 아래 자리는 개인 규칙에 둔다.
