# vault-git

볼트 git을 잠금 아래에서 쓰는 명령. 한 볼트 사본을 여러 에이전트가 함께 쓰면 git 명령이 겹쳐 실패하거나(같은 때 fetch → "Cannot rebase onto multiple branches"), 한 에이전트의 커밋에 다른 에이전트가 올려 둔 파일이 섞인다. 2026-10-19 시험 운영으로 시작했고, 쓰면서 고친다.

- 부르기: `dure vault pull|save|run …`(dure 저장소 `tools/vault-git/vault-git`, Python 3.6+, 표준 라이브러리만, Linux·macOS). 볼트는 `$VAULT`, 없으면 `$DURE_VAULT`(dure가 넘긴다), 없으면 `~/.config/dure/vault`에 적힌 경로(`dure init`이 쓴다). 셋 다 없으면 멈춘다.
- `vault-git pull` — 잠금 → `git pull --rebase --autostash`
- `vault-git save -m "<메시지>" -- <경로…>` — 잠금 → 경로만 add → 그 경로만 commit → pull --rebase --autostash → push. 바뀐 것이 없으면 커밋 없이 pull·push.
- `vault-git save -F <메시지 파일> -- <경로…>` — 여러 줄 메시지
- 정리가 끝나면 볼트 `archive/00-archive.md`의 `## 볼트에서 옮긴 것` 절에 표를 둔다. 열은 `옛 자리 | archive 자리 | 이어 받은 프로젝트 | 옮긴 날 | 근거`이고 옛 자리는 볼트 기준 폴더 경로다. 폴더 이름은 두레 저장소에 적지 않는다.
- 첫 줄을 커밋한 다음부터 `save`는 HEAD의 표를 읽고 옛 자리의 새 파일과 `archive/` 안의 추가·수정·삭제를 거절한다. 기존 파일의 원래 자리에서 수정은 가능하다. 여러 경로를 함께 줬을 때 하나라도 걸리면 stage 전에 멈춘다. 이 검사로 Git 명령 자체를 제한하지는 않는다.
- `archive/00-archive.md`는 보관 목록과 옮긴 경로를 계속 적을 수 있게 예외로 둔다. 표가 깨져 다른 파일을 저장할 수 없으면 표를 고친 뒤 `dure vault save -m "보관 목록 복구" -- archive/00-archive.md`로 이 파일만 먼저 저장한다.
- 목록 파일을 저장할 때는 worktree의 표도 검사해 깨진 표를 stage 전에 거절한다. pull 뒤에는 새 HEAD의 표로 rebase된 실제 outgoing 경로를 다시 검사한다. 원격 rename으로 편집 파일이 archive 안으로 옮겨졌으면 push하지 않고 종료 코드 2로 멈춘다. 로컬 commit은 남으며, 변경 없는 save 재시도에도 같은 검사를 한다.
- `vault-git run -- <git 인자…>` — 잠금 아래에서 다른 git 명령 (예: `run -- status -sb`)
- 잠금 파일 `<볼트>/.git/vault-git.lock`, 최대 180초 기다림.
- 충돌: rebase가 막히면 `rebase --abort`로 되돌린 뒤 이번 save가 만든 커밋만 `reset --keep`으로 거둔다. 고침은 `.git/vault-git-recovery/`의 패치에 보존하며 종료 코드 2로 경로를 알린다. `dure vault pull`로 최신을 읽고 패치의 자기 고침을 그 위에 다시 써서 저장한다. 다른 미전송 커밋과 초안은 보존한다. 다른 작업의 stage가 있거나 파일 상태가 달라져 회수할 수 없으면 커밋도 그대로 둔다. 남은 미전송 커밋은 작성자와 팀장에게 알린다. push 거부도 2. force는 쓰지 않는다.
- 시험(10-19, 임시 저장소): 경로만 커밋(남이 올려 둔 파일은 그대로 남음), autostash, 바뀐 것 없음, 지운 파일, 동시 실행 둘의 순서 지키기, 충돌 때 되돌림과 종료 코드 2.
- 알려진 한계(2026-10-19, 도구 관리 담당): 커밋 단위가 파일이다. 한 사본에서 두 에이전트가 같은 파일(예: `parts/EX-01_example.md`의 서로 다른 절)을 동시에 고치고 있으면, 먼저 save한 쪽의 커밋에 다른 쪽의 고치던 내용도 들어간다. 그래서 공유 파일은 자기 절만 고치고 바로 save한다. 지켜보다가 문제가 되면 고친다.
