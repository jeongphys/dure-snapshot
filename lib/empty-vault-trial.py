#!/usr/bin/env python3
"""빈 볼트 설치 시험 (Linux, bubblewrap 필요).

python3 -I lib/empty-vault-trial.py [--ovis-repo PATH] [--ovis-release PATH]
    [--node-dir PATH] [--bun-dir PATH] [--herdr-bin PATH]
    [--live --codex-package PATH] [--login check|interactive]

인자로 준 배포판/코드만 read-only로 빌린다. --live는 임시 herdr·Ovis·Codex를
띄워 로그인 전까지 확인한다(배포판, herdr, Codex standalone release 폴더,
bun, node 인자가 모두 필요하다). 제품의 첫 팀장 열기가 빈 환경의 Codex daemon을
기동하고 다음 팀장 열기가 그 daemon을 유지하는지도 확인한다.
임시 HOME, file:// bare origin, 격리된 PID/network/IPC와 OS 명령 대역을 사용한다.
격리를 만들지 못하면 설치 전에 실패한다. 임시 파일은 성공/실패 모두 지운다.
--login check는 인증 없이 제한된 HTTPS 통로를 검사한다. --login interactive는
사용자가 직접 보는 터미널에서 device login을 한 뒤 제품의 첫 팀장 열기와
기존 작업 완료를 확인한다. 둘 다 --live가 필요하다.
"""
import argparse
from contextlib import contextmanager, nullcontext
import ipaddress
import json
import os
from pathlib import Path
import runpy
import select
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
TRIAL_HOME = '/trial-home'  # Codex refuses to create its helper binaries when CODEX_HOME is under /tmp.
LOGIN_HOSTS = ('auth.openai.com', 'chatgpt.com', 'api.openai.com')
PROXY = 'http://127.0.0.1:17318'
PART = 'admin/demo/parts/XY-01_이어가기.md'
RESULT = 'admin/demo/docs/시험결과.md'
TASK = '남은 합계 확인'


class LoginTunnel(socketserver.StreamRequestHandler):
    """Allow CONNECT to public Codex endpoints, retaining end-to-end TLS and no request logs."""

    def handle(self):
        self.connection.settimeout(20)
        try:
            words = self.rfile.readline(8193).decode('ascii').strip().split()
            if (len(words) != 3 or words[0] != 'CONNECT' or
                    words[1] not in [host + ':443' for host in LOGIN_HOSTS] or
                    words[2] not in ('HTTP/1.0', 'HTTP/1.1')):
                self.connection.sendall(b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n')
                return
            remaining = 65536
            while remaining > 0:
                line = self.rfile.readline(remaining)
                if line == b'\r\n':
                    break
                if not line:
                    return
                remaining -= len(line)
            else:
                return
            host = words[1].split(':')[0]
            for family, socktype, proto, _, address in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
                if not ipaddress.ip_address(address[0]).is_global:
                    continue
                with socket.socket(family, socktype, proto) as upstream:
                    upstream.settimeout(10)
                    try:
                        upstream.connect(address)
                    except OSError:
                        continue
                    self.connection.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                    upstream.settimeout(30)
                    while True:
                        ready, _, _ = select.select([self.connection, upstream], [], [], 180)
                        if not ready:
                            return
                        for source in ready:
                            data = source.recv(65536)
                            if not data:
                                return
                            (upstream if source is self.connection else self.connection).sendall(data)
        except (OSError, UnicodeError, ValueError):
            return


@contextmanager
def login_tunnel(path):
    with socketserver.ThreadingUnixStreamServer(str(path), LoginTunnel) as server:
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield
        finally:
            server.shutdown()
            worker.join()


def prepare_resume(home, dure):
    vault = home / 'vault'
    part = vault / PART
    part.write_text(f'''---
type: part
part: XY-01
status: active
owner: X0@trial
project: demo
opened: 2026-12-19
due:
---
# XY-01 이어가기
> 목표: 이전에 시작한 작은 합계 확인을 끝낸다.
> 끝의 기준: 시험 결과 파일과 완료 작업 줄이 볼트에 저장된다.

## 작업
- [ ] {TASK}
  - 상태: 진행 중
  - 요약: 입력의 첫 수를 확인했음. 남은 수를 더하고 결과를 저장할 차례임.
  - 담당: X0
  - 메모: 볼트의 admin/demo/docs/시험입력.md에 남긴 두 수의 합을 계산한다. {RESULT}에 `합계: <수>` 한 줄을 쓰고 이 작업을 완료로 표시한 뒤 두 파일을 dure vault save로 저장한다. 이 격리 시험의 맡은 작업은 이것 하나이며 계산과 기록은 이미 허용된 범위다.

## 사용자 결정 대기
- 없음
''')
    source = vault / 'admin/demo/docs/시험입력.md'
    source.write_text('첫 수: 17\n남은 수: 25\n')
    page = vault / 'admin/demo/00-demo.md'
    text = page.read_text()
    at = '\n## 후보 파트'
    assert text.count(at) == 1
    page.write_text(text.replace(at, '| [[XY-01_이어가기]] | 합계 저장 | X0 | |\n' + at))
    call(dure, 'vault', 'save', '-m', '[X0@trial] demo: 이전 작업 시험 자료', '--', page, part, source)


def resume_result(home):
    def saved(path):
        result = subprocess.run(['git', '--git-dir', str(home / 'origin.git'), 'show', 'main:' + path],
                                text=True, capture_output=True, timeout=5)
        return result.stdout if result.returncode == 0 else ''

    return (saved(RESULT).strip() == '합계: 42' and
            any(line.strip() in (f'- [x] {TASK}', f'- [X] {TASK}') for line in saved(PART).splitlines()))


def call(*args, expected=0):
    p = subprocess.run([str(a) for a in args], text=True, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=120)
    print(p.stdout, end='', flush=True)
    if expected is not None and p.returncode != expected:
        raise RuntimeError(f'{args[:2]}: 종료 {p.returncode}, 기대 {expected}')
    return p


def inside(live=False, login=None):
    home = Path.home()
    if ROOT != Path('/tmp/trial/repo') or home != Path(TRIAL_HOME) or not (os.statvfs('/').f_flag & os.ST_RDONLY):
        raise RuntimeError('--inside는 read-only root 격리 안에서만 실행할 수 있습니다')
    for name in ('net', 'pid', 'mnt', 'ipc'):
        outer = os.environ.get('TRIAL_OUTER_' + name.upper())
        if not outer or os.readlink('/proc/self/ns/' + name) == outer:
            raise RuntimeError('격리되지 않은 namespace: ' + name)
    if Path('/home').exists() or Path('/root').exists() or any(name != 'lo' for _, name in socket.if_nameindex()):
        raise RuntimeError('실제 홈이나 외부 network가 보입니다')
    print('격리 확인: 독립 root/PID/network/IPC, loopback만 있음, 실제 HOME 없음', flush=True)
    os.chdir(home)
    fake = home / '.local/bin'
    fake.mkdir(parents=True)
    # 실제 명령을 호출하지 않는 명시적인 대역. 허용하지 않은 herdr 호출은 실패한다.
    scripts = {
        'herdr': '''case "$*" in
--version) echo 'herdr 0.9.5';;
'config check'|*'server reload-config') exit 0;;
*) exit 1;; esac''',
        'crontab': '''case "$1" in
-l) cat "$HOME/cron" 2>/dev/null;;
-) cat > "$HOME/cron";;
*) exit 1;; esac''',
        'curl': 'exit 7', 'ss': 'exit 0', 'lsof': 'exit 0',
    }
    for name in ('tmux', 'ssh', 'scp', 'launchctl', 'systemctl', 'service',
                 'tailscale', 'tailscaled', 'rclone', 'npm', 'claude', 'codex', 'agy', 'omp'):
        scripts[name] = 'exit 1'
    for name, body in scripts.items():
        target = fake / name
        target.write_text('#!/bin/sh\nprintf "%s\\n" "' + name + ' $*" >> "$HOME/fake-calls"\n' + body + '\n')
        target.chmod(0o700)
    herdr = Path('/tmp/borrow/herdr_bin')
    if herdr.is_file():
        shutil.copy2(herdr, fake / 'herdr')
    if live:
        standalone = home / '.codex/packages/standalone'
        release = standalone / 'releases' / os.environ['TRIAL_CODEX_RELEASE']
        shutil.copytree('/tmp/borrow/codex_package', release, symlinks=True)
        (standalone / 'current').symlink_to(release, target_is_directory=True)
        (fake / 'codex').unlink()
        (fake / 'codex').symlink_to(standalone / 'current/bin/codex')
        (fake / 'curl').unlink()  # loopback is isolated; actual curl is needed by Ovis and the CLI.
    call('git', 'init', '-q', '--bare', '-b', 'main', home / 'origin.git')
    call('git', 'config', '--global', 'user.name', 'empty-trial')
    call('git', 'config', '--global', 'user.email', 'trial@local')
    vault = home / 'vault'
    dure = ROOT / 'bin/dure'
    init = (dure, 'init', 'trial', vault, '--clone', (home / 'origin.git').as_uri(),
            '--project', 'admin/demo', '--lead', 'X0', '--code', 'XY', '--kind', 'codex')
    call(*init, '--apply')
    if live:
        note = vault / '_dure/personal/pcs/trial.md'
        text = note.read_text().replace('herdr_session: dure', 'herdr_session: trial-live')
        text = text.replace('#port: 7317', 'port: 17317')
        assert 'herdr_session: trial-live' in text and 'port: 17317' in text
        note.write_text(text)
        call(dure, 'vault', 'save', '-m', 'trial: isolated port and session', '--', str(note))
        prepare_resume(home, dure)
    pins = dict(line.split('=', 1) for line in (ROOT / 'versions.env').read_text().splitlines()
                if '=' in line and not line.startswith('#'))
    opt = home / '.local/opt/dure'
    opt.mkdir(parents=True, exist_ok=True)
    targets = {'ovis_repo': opt / 'ovis', 'ovis_release': opt / 'borrowed-release',
               'node_dir': opt / ('node-v' + pins['NODE_VERSION'] + '-linux-x64'),
               'bun_dir': opt / ('bun-' + pins['BUN_VERSION'])}
    for name, target in targets.items():
        source = Path('/tmp/borrow') / name
        if source.exists():
            target.symlink_to(source, target_is_directory=True)
    if targets['ovis_release'].exists():
        (opt / 'current').symlink_to(targets['ovis_release'])
    result = call(dure, 'install', '--apply', expected=None)
    missing = [line for line in result.stdout.splitlines() if line.startswith('MISSING ')]
    # 대역 herdr의 SHA와 선택 인자가 없는 배포판만 부분 검증으로 인정한다.
    allowed = tuple(prefix for prefix, path in (('herdr ', 'herdr_bin'), ('node ', 'node_dir'), ('bun ', 'bun_dir'),
                                                  ('no Ovis clone ', 'ovis_repo'), ('current release missing', 'ovis_release'))
                    if not (Path('/tmp/borrow') / path).exists())
    unexpected = [line for line in missing if not line.split(None, 1)[1].startswith(allowed)]
    if unexpected or result.returncode not in (0, 1) or (result.returncode and not missing):
        raise RuntimeError('설치의 예상 밖 실패: ' + '\n'.join(unexpected))
    revision = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'], text=True).strip()
    guide = f'"$HOME/.local/bin/dure" up && "$HOME/.local/bin/dure" here deploy {revision}'
    assert (guide in result.stdout) == (not targets['ovis_release'].exists()), '첫 배포판 실행 안내 불일치'
    if (opt / 'current/scripts/dure-vault-check.ts').is_file() and (targets['bun_dir'] / 'bun').is_file():
        call(dure, 'vault', 'check')
    else:
        print('미검증: vault check에는 --ovis-release와 --bun-dir가 필요합니다.')
    agent = runpy.run_path(str(ROOT / 'lib/agent.py'))
    duty = agent['duty_text'](str(vault), 'X0')
    assert 'admin/demo/00-demo.md' in duty, duty
    print(duty)
    skills = runpy.run_path(str(ROOT / 'tools/skill-link/skill-link'))
    assert not list(skills['missing_links'](str(vault))), 'skill link 누락'
    for kind in ('.claude', '.codex'):
        for name in ('dept-plan', 'dept-library'):
            link = home / kind / 'skills' / name
            assert link.is_symlink() and link.resolve().is_dir(), str(link)
    assert (home / 'cron').is_file(), 'fake cron에 등록되지 않음'
    assert (vault / '_dure/core').is_dir(), '본체 사본 없음'
    call('git', '-C', vault, 'check-ignore', '_dure/core/REVISION')
    assert '_dure/core/' in (vault / '.gitignore').read_text().splitlines(), '빈 볼트 .gitignore 누락'
    assert not call('git', '-C', vault, 'status', '--porcelain').stdout.strip(), 'install 뒤 볼트에 미저장 파일이 생김'
    print('통과: init → install 실행 → 맡은 일 · Claude/Codex skill link (vault check 결과는 위 출력 참조)')
    if missing:
        print('부분 검증: 다음 설치 조건은 충족하지 못했습니다:\n' + '\n'.join(missing))
    if live:
        live_trial(home, dure, login)
    elif not herdr.is_file():
        print('미검증: 실제 herdr binary와 config 해석(대역 사용).')
    if not live:
        print('미검증: 실제 서비스 시작·계정 로그인·Hub 응답·팀장 창·외부 연결. 대역 또는 격리로 차단했습니다.')


def live_trial(home, dure, login=None):
    herdr = (str(home / '.local/bin/herdr'), '--session', 'trial-live')
    hub_url = 'http://127.0.0.1:17317'
    processes = []
    daemon_socket = home / '.codex/app-server-control/app-server-control.sock'
    daemon_files = [home / '.codex/app-server-daemon' / name for name in ('app-server.pid', 'daemon.pid')]
    local_http = build_opener(ProxyHandler({}))

    def start(name, *argv):
        log = home / (name + '.log')
        with log.open('w') as output:
            proc = subprocess.Popen([str(a) for a in argv], stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        processes.append(proc)
        return proc, log

    def read(route):
        with local_http.open(hub_url + '/api/' + route, timeout=3) as response:
            return json.load(response)

    def snapshot():
        result = subprocess.check_output([*herdr, 'api', 'snapshot'], text=True, stderr=subprocess.PIPE, timeout=5)
        value = json.loads(result)
        value = value.get('result', value)
        value = value.get('snapshot', value)
        if not isinstance(value.get('workspaces'), list):
            raise ValueError('herdr snapshot unavailable')
        return value

    def wait(probe, seconds, name):
        until = time.monotonic() + seconds
        last_error = None
        while time.monotonic() < until:
            try:
                result = probe()
                if result:
                    return result
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                last_error = error
            time.sleep(0.5)
        raise RuntimeError(name + ' 시간 안에 확인하지 못했습니다.' + (f' ({type(last_error).__name__}: {last_error})' if last_error else ''))

    def codex_process(cwd):
        for path in Path('/proc').glob('[0-9]*/cmdline'):
            try:
                argv = [os.fsdecode(a) for a in path.read_bytes().split(b'\0') if a]
                if (argv and Path(argv[0]).name == 'codex' and '-C' in argv and
                        argv[argv.index('-C') + 1] == cwd):
                    return argv
            except (OSError, IndexError):
                continue
        return None

    def daemon_identity():
        if not daemon_socket.is_socket():
            return None
        for path in daemon_files:
            if path.is_file():
                pid = json.loads(path.read_text())['pid']
                stat = (Path('/proc') / str(pid) / 'stat').read_text()
                # The PID is namespace-local; the start tick also rules out reuse of the PID.
                return pid, stat.rpartition(') ')[2].split()[19]
        return None

    try:
        assert not (home / '.codex/auth.json').exists(), '임시 HOME에 로그인 파일이 있습니다'
        start('herdr', *herdr, 'server')
        wait(snapshot, 20, '임시 herdr')
        assert (home / '.config/herdr/sessions/trial-live/herdr.sock').is_socket()
        ovis, _ = start('ovis', ROOT / 'lib/ovis.sh')

        def health():
            if ovis.poll() is not None:
                raise RuntimeError(f'임시 Hub가 종료되었습니다 (종료 {ovis.returncode})')
            return read('health')

        wait(health, 30, '임시 Hub')
        registry = read('workspace/dure/registry')['registry']
        board = read('workspace/dure/board')
        assert len(registry['agents']) == 1 and registry['agents'][0]['code'] == 'X0', registry
        assert registry['agents'][0]['pc'] == 'trial', registry
        projects = [p for g in board['groups'] for p in g['projects']]
        assert len(projects) == 1 and projects[0]['folder'] == 'admin/demo', projects
        assert projects[0]['lead'] == 'X0' and not board['problems'], board['problems']
        pending = next(p for p in projects[0]['parts'] if p['path'] == PART)
        assert any(t['name'] == TASK and not t['done'] and 'X0' in t['owners'] for t in pending['tasks']), pending
        assert registry['rev'] == board['vaultRev'], '명부와 현황판의 볼트 판 불일치'
        print(f'통과: 실제 임시 Hub 명부 X0@trial, admin/demo 팀장 X0, 현황판 문제 0 ({board["vaultRev"]})', flush=True)
        # The first envelope uses the installed absolute path even in a tool shell without ~/.local/bin on PATH.
        duty = call('env', 'PATH=/usr/bin:/bin', home / '.local/bin/dure', 'notices', '--for', 'X0', '--peek').stdout
        assert 'admin/demo/00-demo.md' in duty and 'lead' in duty and PART in duty, duty
        print('통과: 임시 Hub와 dure notices 경로에서 새 팀장의 맡은 일 조회', flush=True)

        if login:
            start('login-tunnel', '/usr/bin/socat', 'TCP-LISTEN:17318,bind=127.0.0.1,reuseaddr,fork',
                  'UNIX-CONNECT:/tmp/borrow/login.sock')

            def proxy_ready():
                with socket.create_connection(('127.0.0.1', 17318), timeout=1):
                    return True

            wait(proxy_ready, 10, '임시 HTTPS 통로')
            cert = '/etc/ssl/certs/ca-certificates.crt'
            proxy_curl = ['curl', '--proxy', PROXY, '--noproxy', '', '--cacert', cert]
            for host in LOGIN_HOSTS:
                call(*proxy_curl, '--max-time', '20', '-sS', '-I', '-o', '/dev/null', '-w', f'{host} HTTPS %{{http_code}}\n', 'https://' + host + '/')
            for target_url in ('https://example.invalid/', 'https://127.0.0.2/'):
                refused = subprocess.run([*proxy_curl, '--max-time', '5', '-sS', '-I', '-o', '/dev/null',
                                          '-w', '%{http_connect}', target_url], text=True, capture_output=True)
                assert refused.returncode == 56 and refused.stdout == '403', '허용하지 않은 연결이 거절되지 않았습니다'
            direct = subprocess.run(['curl', '--max-time', '5', '--noproxy', '*', '-sS', '-I', 'https://auth.openai.com/'],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            assert direct.returncode != 0, '임시 network에서 직접 연결이 가능합니다'
            print('통과: 공개 Codex HTTPS 연결, 다른 도메인 거절, 외부 network 장치 없음', flush=True)
            # Only Codex needs this route. Keep Ovis and herdr's environment the same as the offline trial.
            codex = home / '.local/bin/codex'
            assert codex.is_symlink()
            codex.unlink()
            codex.write_text(f'''#!/bin/sh
export HTTPS_PROXY={PROXY} HTTP_PROXY={PROXY} ALL_PROXY={PROXY}
export https_proxy={PROXY} http_proxy={PROXY} all_proxy={PROXY}
export NO_PROXY=127.0.0.1,localhost,::1 no_proxy=127.0.0.1,localhost,::1
export SSL_CERT_FILE={cert} CODEX_CA_CERTIFICATE={cert}
exec "$HOME/.codex/packages/standalone/current/bin/codex" "$@"
''')
            codex.chmod(0o700)

        if login == 'interactive':
            # Login before opening: the product waits only two minutes for an empty composer.
            codex = home / '.local/bin/codex'
            print('시험 로그인: 터미널의 공식 주소를 브라우저에서 열고 한 번만 로그인하세요. 코드는 본인 브라우저에만 입력하세요.', flush=True)
            subprocess.run([str(codex), 'login', '--device-auth', '-c', 'cli_auth_credentials_store="file"'],
                           check=True, timeout=600)
            assert (home / '.codex/auth.json').is_file(), '시험 로그인 파일이 없습니다'
            status = subprocess.run([str(codex), 'login', 'status'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            assert status.returncode == 0, '시험 로그인 상태를 확인하지 못했습니다'
            print('통과: 시험 HOME에만 로그인됨. 첫 팀장 열기를 실행합니다.', flush=True)

        def open_lead(name, project_code, code):
            cwd = str(home / 'work' / name)
            opening, open_log = start('project-open-' + code, dure, 'project', 'open', 'admin/' + name, '--code', project_code,
                                      '--lead', code, '--kind', 'codex', '--pc', 'trial', '--cwd', cwd,
                                      '--model', 'gpt-6.2-sol', '--effort', 'low', '--apply')

            def opened():
                state = snapshot()
                workspace = next((w for w in state['workspaces'] if w['label'] == name), None)
                tab = next((t for t in state['tabs'] if (t.get('label') or '').lower() == code.lower()), None)
                if opening.poll() is not None and (login != 'interactive' or opening.returncode != 0):
                    raise RuntimeError(f'{code} 팀장 열기 명령이 창 확인 전에 종료했습니다.')
                if workspace is None or tab is None:
                    return None
                pane = next((p for p in state['panes'] if p['tab_id'] == tab['tab_id']), None)
                argv = codex_process(cwd)
                if pane is None or argv is None:
                    return None
                assert pane['workspace_id'] == workspace['workspace_id'] and pane['cwd'] == cwd, pane
                assert any((a.get('name') or '').lower() == code.lower() and a['pane_id'] == pane['pane_id'] for a in state['agents']), state['agents']
                assert '-m' in argv and argv[argv.index('-m') + 1] == 'gpt-6.2-sol', argv
                assert '--remote' in argv and argv[argv.index('--remote') + 1] == 'unix://', argv
                assert 'model_reasoning_effort="low"' in argv and '--dangerously-bypass-approvals-and-sandbox' in argv, argv
                return pane['pane_id']

            pane = wait(opened, 45, code + ' 팀장 탭과 Codex 실행값')
            print(f'통과: 실제 herdr {name} / {code} / {pane}, cwd {cwd}, Codex --remote unix://, gpt-6.2-sol low', flush=True)

            if login == 'interactive':
                assert opening.wait(timeout=420) == 0, '첫 팀장 열기 job 실패'
                print('통과: 제품의 첫 팀장 열기 job 완료', flush=True)
                return

            def login_screen():
                screen = subprocess.check_output([*herdr, 'pane', 'read', pane, '--source', 'visible', '--raw'], text=True, timeout=5).lower()
                # Do not print or use possible authentication information in the pane.
                return next((phrase for phrase in ('sign in with chatgpt', 'sign in with a device code', 'provide your own api key')
                             if phrase in screen), None)

            option = wait(login_screen, 35, code + ' 로그인 화면')
            print(f'{code} Codex 로그인 화면({option}) 확인.', flush=True)
            agent = next(a for a in read('workspace/dure/board')['agents'] if a['code'] == code)
            print(f'로그인 대기 중 현황판 {code} · {agent["status"]} · 창 {agent.get("paneId") or "없음"}', flush=True)
            print(open_log.read_text(), end='', flush=True)

        # No explicit daemon command: the product's first-lead path must start it.
        assert not daemon_socket.exists() and not any(path.exists() for path in daemon_files), '새 HOME에 기존 daemon 상태가 있습니다'
        open_lead('demo', 'XY', 'X0')
        before = wait(daemon_identity, 10, '제품이 기동한 Codex daemon')
        if login:
            env = (Path('/proc') / str(before[0]) / 'environ').read_bytes().split(b'\0')
            assert ('HTTPS_PROXY=' + PROXY).encode() in env, '제품이 기동한 Codex daemon에 시험 통로가 없습니다'
        print(f'통과: 첫 팀장 열기가 임시 daemon 기동 (pid {before[0]})', flush=True)
        if login == 'interactive':
            wait(lambda: resume_result(home), 240, '기존 작업 결과와 완료 표시가 임시 origin에 저장됨')
            remaining = call(dure, 'notices', '--for', 'X0', '--peek').stdout
            assert '안 읽은 공지 없음' in remaining, '팀장이 시작 공지를 읽었는지 확인하지 못했습니다'
            print('통과: 추가 지시 없이 이전 작업의 합계 42와 완료 작업 줄이 임시 원격에 저장됨', flush=True)
        else:
            open_lead('demo-reuse', 'YZ', 'Y0')
            assert daemon_identity() == before, '다음 팀장 열기가 기존 daemon을 교체했습니다'
            print(f'통과: 다음 팀장도 같은 임시 daemon 사용 (pid {before[0]}, 시작 시각 동일)', flush=True)
            print('부분 검증: 로그인·모델 호출·첫 봉투 이후의 응답은 미검증.', flush=True)
    except BaseException:
        if login != 'interactive':
            for name in ('herdr', 'ovis', 'project-open-X0', 'project-open-Y0'):
                log = home / (name + '.log')
                if log.exists():
                    print(f'임시 {name} 로그:\n{log.read_text()[-3000:]}', flush=True)
        raise
    finally:
        for proc in reversed(processes):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()


def terminate(signum, frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ('ovis-repo', 'ovis-release', 'node-dir', 'bun-dir', 'herdr-bin', 'codex-package'):
        parser.add_argument('--' + flag, type=Path)
    parser.add_argument('--live', action='store_true')
    parser.add_argument('--login', choices=('check', 'interactive'))
    args = parser.parse_args()
    if sys.platform != 'linux' or not shutil.which('bwrap'):
        parser.error('Linux bubblewrap 없이는 안전하게 실행할 수 없습니다')
    if args.live and not all(getattr(args, flag) for flag in ('ovis_repo', 'ovis_release', 'node_dir', 'bun_dir', 'herdr_bin', 'codex_package')):
        parser.error('--live에는 배포판, herdr, Codex, node와 bun 경로가 모두 필요합니다')
    if args.login and (not args.live or not Path('/usr/bin/socat').is_file()):
        parser.error('--login에는 --live와 socat이 필요합니다')
    if args.login == 'interactive' and not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.error('사용자가 직접 보는 터미널에서만 --login interactive를 실행할 수 있습니다')
    if args.codex_package and not all((args.codex_package / rel).is_file() for rel in ('codex-package.json', 'bin/codex')):
        parser.error('--codex-package에는 standalone release의 codex-package.json과 bin/codex가 필요합니다')
    signal.signal(signal.SIGTERM, terminate)
    with tempfile.TemporaryDirectory(prefix='dure-empty-trial-') as temp:
        base = Path(temp)
        print(f'임시 시험 폴더: {base}', flush=True)
        home = base / 'home'
        home.mkdir()
        repo = base / 'repo'
        repo.mkdir()
        tracked = subprocess.check_output(['git', '-C', str(ROOT), 'ls-files', '-z'])
        for raw in tracked.split(b'\0'):
            if not raw:
                continue
            rel = Path(os.fsdecode(raw))
            dest = repo / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, dest, follow_symlinks=False)
        # worktree의 외부 git 경로를 끊고, 이 사본만 독립된 저장소로 만든다.
        env = dict(HOME=str(home), PATH='/usr/bin:/bin', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null')
        for cmd in (['git', 'init', '-q', '-b', 'main', str(repo)],
                    ['git', '-C', str(repo), 'add', '.'],
                    ['git', '-C', str(repo), '-c', 'user.name=trial', '-c', 'user.email=trial@local', 'commit', '-qm', 'trial snapshot']):
            subprocess.run(cmd, env=env, check=True, stdout=subprocess.DEVNULL)
        # A new root, with only system programs, libraries, and synthetic identity files. No host user folders,
        # sockets, system configuration, credentials, or other data mounts are visible inside it.
        etc = base / 'etc'
        etc.mkdir()
        (etc / 'passwd').write_text(f'trial:x:{os.getuid()}:{os.getgid()}:trial:{TRIAL_HOME}:/bin/bash\n')
        (etc / 'group').write_text(f'trial:x:{os.getgid()}:\n')
        (etc / 'nsswitch.conf').write_text('passwd: files\ngroup: files\nhosts: files\n')
        (etc / 'hosts').write_text('127.0.0.1 localhost\n')
        if args.login:
            cert = etc / 'ssl/certs/ca-certificates.crt'
            cert.parent.mkdir(parents=True)
            shutil.copyfile('/etc/ssl/certs/ca-certificates.crt', cert)
        command = ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--tmpfs', '/',
                   '--ro-bind', '/usr', '/usr', '--ro-bind', str(etc), '/etc', '--tmpfs', '/run', '--tmpfs', '/tmp',
                   '--proc', '/proc', '--dev', '/dev', '--dir', '/tmp/trial',
                   '--ro-bind', str(repo), '/tmp/trial/repo', '--bind', str(home), TRIAL_HOME,
                   '--clearenv', '--setenv', 'HOME', TRIAL_HOME, '--setenv', 'DURE_HOME', '/tmp/trial/repo',
                   '--setenv', 'PATH', TRIAL_HOME + '/.local/bin:/usr/bin:/bin',
                   '--setenv', 'USER', 'trial', '--setenv', 'LOGNAME', 'trial', '--setenv', 'SHELL', '/bin/bash',
                   '--setenv', 'TERM', 'xterm-256color',
                   '--setenv', 'GIT_CONFIG_NOSYSTEM', '1', '--setenv', 'GIT_ALLOW_PROTOCOL', 'file',
                   '--setenv', 'TMPDIR', '/tmp', '--setenv', 'LANG', 'C.UTF-8', '--chdir', TRIAL_HOME]
        for name in ('bin', 'sbin', 'lib', 'lib64'):
            path = Path('/') / name
            if path.is_symlink():
                command += ['--symlink', os.readlink(path), str(path)]
            elif path.is_dir():
                command += ['--ro-bind', str(path), str(path)]
        for name in ('net', 'pid', 'mnt', 'ipc'):
            command += ['--setenv', 'TRIAL_OUTER_' + name.upper(), os.readlink('/proc/self/ns/' + name)]
        for name, path in vars(args).items():
            if isinstance(path, Path):
                path = path.resolve(strict=True)
                if name.endswith('_bin'):
                    if not path.is_file():
                        parser.error(f'{name}: 실행 파일이 필요합니다')
                elif not path.is_dir():
                    parser.error(f'{name}: 디렉터리가 필요합니다')
                command += ['--ro-bind', str(path), '/tmp/borrow/' + name]
                if name == 'codex_package':
                    command += ['--setenv', 'TRIAL_CODEX_RELEASE', path.name]
        with login_tunnel(base / 'login.sock') if args.login else nullcontext():
            if args.login:
                command += ['--ro-bind', str(base / 'login.sock'), '/tmp/borrow/login.sock']
            mode = '--inside-login-' + args.login if args.login else '--inside-live' if args.live else '--inside'
            command += ['--remount-ro', '/', '/usr/bin/python3', '-I', '/tmp/trial/repo/lib/empty-vault-trial.py', mode]
            interactive = args.login == 'interactive'
            result = subprocess.run(command, stdin=None if interactive else subprocess.DEVNULL,
                                    timeout=1500 if interactive else 400 if args.login else 300 if args.live else 180)
    assert not base.exists(), '시험 폴더가 남았습니다'
    print('임시 HOME 및 시험 폴더 삭제 확인.', flush=True)
    return result.returncode


if __name__ == '__main__':
    if sys.argv[1:] in (['--inside'], ['--inside-live']):
        inside(sys.argv[1] == '--inside-live')
    elif sys.argv[1:] in (['--inside-login-check'], ['--inside-login-interactive']):
        inside(True, sys.argv[1].removeprefix('--inside-login-'))
    else:
        sys.exit(main())
