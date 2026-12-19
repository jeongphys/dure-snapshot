"""Create a project from core/templates. Called by both dure init and dure project open."""
import argparse, datetime, importlib.util, os, re, subprocess, sys, unicodedata
from pathlib import Path

LIB = Path(__file__).resolve().parent
TEMPLATES = LIB.parent / 'core/templates'
spec = importlib.util.spec_from_file_location('agent', LIB / 'agent.py')
agent = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent)


def arguments(argv):
    p = argparse.ArgumentParser(prog='dure project open', allow_abbrev=False,
                                description='프로젝트 첫 장, management 파트, 결정 파일과 팀장 명부를 만듭니다.')
    p.add_argument('project', metavar='GROUP/NAME', help='research, admin, misc 중 한 그룹과 프로젝트 폴더')
    p.add_argument('--code', required=True, type=str.upper, help='프로젝트 코드 (영문 두세 글자)')
    p.add_argument('--lead', required=True, type=str.upper, help='팀장 코드 (새 기호는 0번으로 시작, 예 X0)')
    p.add_argument('--pc', required=True, help='팀장이 일할 PC')
    p.add_argument('--kind', required=True, choices=('codex', 'claude'))
    p.add_argument('--title', help='팀장 표시 이름 (기본은 프로젝트 이름)')
    p.add_argument('--cwd', help='저장 뒤 이 절대 경로에서 팀장을 새 대화로 엽니다. 생략하면 저장만 합니다.')
    p.add_argument('--model')
    p.add_argument('--effort')
    p.add_argument('--max-approved', action='store_true', help=agent.MAX_APPROVAL_HELP)
    p.add_argument('--rc', choices=('new', 'off'), help='Claude만 지정할 수 있습니다.')
    p.add_argument('--apply', action='store_true', help='볼트에 저장 (기본은 미리보기)')
    a = p.parse_args(argv)
    a.project = unicodedata.normalize('NFC', a.project)
    if not re.fullmatch(r'(research|admin|misc)/[^\W_][\w.-]{0,79}', a.project):
        p.error('그룹과 프로젝트 이름을 GROUP/NAME 꼴로 적어 주세요.')
    a.group, a.name = a.project.split('/')
    a.explicit_title = a.title is not None
    a.title = a.name if a.title is None else unicodedata.normalize('NFC', a.title.strip())
    a.does = '팀장'
    if not a.title or a.title.startswith('-') or len(a.title.encode('utf-16-le')) > 120 or re.search(r'[\x00-\x1f\x7f|]', a.title):
        p.error('표시 이름은 | 없이 한 줄에 60자까지 적어 주세요.')
    if not re.fullmatch(r'[A-Z]{2,3}', a.code) or not re.fullmatch(r'[A-Z]+(?:0|[1-9]\d*)', a.lead) or len(a.lead) > 30:
        p.error('프로젝트 코드와 팀장 코드를 확인해 주세요.')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', a.pc):
        p.error('PC 이름을 확인해 주세요.')
    if a.cwd is not None and (not a.cwd.startswith('/') or a.cwd.startswith('//') or a.cwd == '/'
                              or os.path.normpath(a.cwd) != a.cwd or len(a.cwd) > 500
                              or a.cwd.strip() != a.cwd or re.search(r'[\x00-\x1f\x7f]', a.cwd)):
        p.error('시작 폴더를 절대 경로로 적어 주세요.')
    if (a.rc and a.kind != 'claude') or (not a.cwd and any((a.model, a.effort, a.rc))):
        p.error('--model, --effort, --rc는 창을 열 때 지정합니다. --rc는 Claude에서만 씁니다.')
    if (a.model is not None and not re.fullmatch(r'[\w][\w.:-]*(?:\[1m\])?', a.model, re.ASCII)) or (
            a.effort is not None and not re.fullmatch(r'[a-z]+', a.effort)):
        p.error('모델과 effort를 확인해 주세요.')
    agent.require_max_approval(a)
    return a


def git(v, *args):
    r = agent.vault_git(str(v), *args)
    if r.returncode:
        raise SystemExit(f'볼트 git {args[0]} 실패 · {r.stdout.strip()[-300:]}')
    return r.stdout.strip()


def templates(a, seed):
    values = dict(group=a.group, project=a.name, code=a.code, lead=a.lead, pc=a.pc,
                  members=a.lead, date=datetime.date.today().isoformat())

    def render(text):
        return re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], text)

    files = {}
    for template in sorted(TEMPLATES.rglob('*')):
        key = template.relative_to(TEMPLATES).as_posix()
        if not template.is_file() or key == 'README.md' or '{{nn}}' in key:
            continue
        if key.startswith('{{group}}/') or seed:
            files[render(key)] = render(template.read_text(encoding='utf-8'))
    return files


def registry(text, a):
    lines = text.split('\n')
    symbol, number = re.fullmatch(r'([A-Z]+)(\d+)', a.lead).groups()
    header, columns, rows = agent.table(lines, '기호')
    bound = False
    for i in rows:
        row = dict(zip(columns, agent.cells(lines[i])))
        if row['기호'].upper() != symbol:
            continue
        folder = unicodedata.normalize('NFC', row['폴더'].rstrip('/'))
        if folder != a.project:
            raise SystemExit(f'{symbol} 기호는 이미 {folder} 폴더에 묶여 있습니다.')
        bound = True
    if not bound:
        if number != '0':
            raise SystemExit(f'새 기호의 팀장은 0번입니다. --lead {symbol}0으로 지정해 주세요.')
        fields = {'기호': symbol, '폴더': a.project, '뜻': a.name}
        lines.insert((rows[-1] if rows else header + 1) + 1, agent.row_line([fields.get(c, '') for c in columns]))
    _, fields, agents = agent.table(lines, '에이전트')
    for i in agents:
        row = dict(zip(fields, agent.cells(lines[i])))
        if row['코드'] == a.lead:
            if not a.explicit_title:
                a.title = row['표시 이름']
            a.does = row['하는 일']
    agent.registry_add(lines, symbol, a.pc, a.kind, a.title, a.does, int(number), '기획', opener=a.lead)
    return '\n'.join(lines)


def with_lead(files, reg, current, a):
    updated = registry(current, a)
    if updated != current:
        files[reg] = updated
    before = set(current.splitlines())
    return files, [line for line in updated.splitlines() if line not in before]


def preview(files, rows):
    print('만들거나 갱신할 파일\n' + '\n'.join(files) if files else '이미 등록한 프로젝트입니다.')
    if rows:
        print('명부에 더할 줄\n' + '\n'.join(rows))


def safe(v, name):
    path = v / name
    if path.resolve() != path or not name or '..' in Path(name).parts or Path(name).is_absolute():
        raise SystemExit(f'볼트 안의 실제 경로만 쓸 수 있습니다 · {name}')
    return path


def plan(v, a, init):
    reg = agent.registry_file(str(v))
    path = safe(v, reg)
    seed = not path.exists()
    if seed and (not init or reg != '_dure/agents.md' or (v / '_dure').exists()):
        raise SystemExit('명부가 없습니다. 빈 볼트는 dure init으로 시작해 주세요.')
    home = f'{a.project}/00-{a.name}.md'
    page = safe(v, home)
    for candidate in v.glob('*/*/00-*.md'):
        if candidate == page or candidate.name != '00-' + candidate.parent.name + '.md':
            continue
        if agent.duty_user_folder(candidate.relative_to(v).parts[0]) or candidate.resolve() != candidate:
            continue
        meta, _ = agent.duty_note(candidate)
        if meta.get('type') == 'project' and meta.get('code', '').upper() == a.code:
            raise SystemExit(f'{a.code} 코드를 이미 쓰는 프로젝트가 있습니다 · {candidate.relative_to(v)}')
    if git(v, 'status', '--porcelain', '--', reg, home):
        raise SystemExit('명부나 첫 장에 저장하지 않은 변경이 있습니다.')
    if not seed:
        git(v, 'ls-files', '--error-unmatch', '--', reg)
    if page.is_file():
        git(v, 'ls-files', '--error-unmatch', '--', home)
        meta, _ = agent.duty_note(page)
        if seed or meta.get('type') != 'project' or meta.get('group') != a.group or meta.get('code') != a.code \
                or meta.get('lead') not in (a.lead, a.lead + '@' + a.pc) or meta.get('status') in ('closed', '닫힘', '종료'):
            raise SystemExit('기존 프로젝트의 코드, 팀장과 상태를 확인해 주세요.')
        current = path.read_text(encoding='utf-8')
        if registry(current, a) != current:
            raise SystemExit('기존 프로젝트의 팀장 명부를 확인해 주세요.')
        return {}, []
    if page.parent.exists() and any(page.parent.iterdir()):
        raise SystemExit('프로젝트 폴더가 비어 있지 않습니다.')
    files = templates(a, seed)
    if home not in files or not all(k in files for k in (
            f'{a.project}/parts/{a.code}-00_management.md', f'{a.project}/docs/결정.md')):
        raise SystemExit('프로젝트 틀을 확인해 주세요.')
    for name in files:
        if safe(v, name).exists():
            raise SystemExit(f'기존 파일을 그대로 둡니다 · {name}')
    return with_lead(files, reg, files[reg] if seed else path.read_text(encoding='utf-8'), a)


def save(v, a, init):
    if not (v / '.git').is_dir():
        raise SystemExit('볼트 git clone의 맨 위에서 시작해 주세요.')
    with agent.vault_lock(str(v)):
        head = agent.rev(str(v))
        if head and git(v, 'branch', '--show-current') != 'main':
            raise SystemExit('볼트의 main branch에서 열어 주세요.')
        message = f'[{a.lead}@{a.pc}] {a.name}: 프로젝트 열기 ({a.code})'
        if a.apply:
            git(v, 'fetch', '-q', 'origin')
            remote = agent.rev(str(v), 'origin/main')
            if remote and head != remote:
                if not head:
                    raise SystemExit('origin/main을 먼저 받아 주세요.')
                if agent.vault_git(str(v), 'merge-base', '--is-ancestor', head, remote).returncode == 0:
                    git(v, 'merge', '--ff-only', '-q', 'origin/main')
                    head = remote
            if head != remote and (git(v, 'show', '-s', '--format=%s', 'HEAD') != message or
                                    git(v, 'show', '-s', '--format=%P', 'HEAD') != remote):
                raise SystemExit('볼트와 origin/main의 차이를 확인해 주세요.')
            if not head and (git(v, 'status', '--porcelain') or git(v, 'branch', '-r')):
                raise SystemExit('빈 볼트에 저장하지 않은 파일이 있습니다.')
        files, rows = plan(v, a, init)
        if not a.apply:
            preview(files, rows)
            return
        if files:
            git(v, 'var', 'GIT_AUTHOR_IDENT')
            git(v, 'var', 'GIT_COMMITTER_IDENT')
            ignored = agent.vault_git(str(v), 'check-ignore', '--', *files)
            if ignored.returncode != 1:
                raise SystemExit(f'Git이 추적할 수 없는 경로입니다 · {ignored.stdout.strip()}')
            if not head:
                git(v, 'symbolic-ref', 'HEAD', 'refs/heads/main')
            for name, text in files.items():
                path = v / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open('w' if path.exists() else 'x', encoding='utf-8') as out:
                    out.write(text)
            git(v, 'add', '--', *files)
            git(v, 'commit', '-qm', message, '--', *files)
        if agent.rev(str(v)) != remote:
            git(v, 'push', '-qu', 'origin', 'main')
            print(f'{a.project} ({a.code}) · 팀장 {a.lead}@{a.pc} · 볼트에 저장됨')
        else:
            print('이미 등록한 프로젝트입니다.')


def main(argv):
    if not argv or argv[0] not in ('open', 'init'):
        raise SystemExit('dure project open GROUP/NAME --code CODE --lead CODE --pc PC --kind claude|codex [--apply]')
    a = arguments(argv[1:])
    if argv[0] == 'init' and a.cwd:
        raise SystemExit('설치 뒤 dure project open에서 시작 폴더를 지정해 주세요.')
    if argv[0] == 'init' and not a.apply and not Path(os.environ.get('DURE_VAULT', '.')).exists():
        # Before --clone, the remote contents are unknown.
        print('빈 볼트를 기준으로 미리 봅니다.')
        files = templates(a, True)
        reg = '_dure/agents.md'
        preview(*with_lead(files, reg, files[reg], a))
        return 0
    v = Path(agent.vault_dir()).resolve()
    save(v, a, argv[0] == 'init')
    if a.cwd:
        print(f'팀장 {a.lead}@{a.pc} · {a.kind} · 새 대화 · {a.cwd}', flush=True)
        if a.apply:
            body = dict(lead=True, target=a.lead, pc=a.pc, kind=a.kind, cwd=a.cwd, project=a.code,
                        title=a.title, dept='기획', does=a.does)
            body.update({key: vars(a)[key] for key in ('model', 'effort', 'rc', 'max_approved') if vars(a)[key]})
            try:
                return agent.started(*agent.api('POST', 'agent-open', body))
            except agent.NoAnswer:
                print('Hub가 답하지 않습니다. 프로젝트는 볼트에 저장돼 있습니다. 창과 job을 확인한 뒤 같은 인자로 다시 실행해 주세요.',
                      file=sys.stderr)
                return 3
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, KeyError) as e:
        sys.exit(f'프로젝트를 확인하지 못했습니다 · {e}')
