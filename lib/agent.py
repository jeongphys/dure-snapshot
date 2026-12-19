#!/usr/bin/env -S python3 -I
"""agent.py - the 에이전트 관리 panel's actions from a shell. `dure status|stopped|restart|recover|job` runs
this (bin/dure) with DURE_ENDPOINT: this PC's Ovis on its unix socket with the token (a member), or on
127.0.0.1 as the PC itself, no token (a hub behind tailscale serve). Run on its own, it takes this PC's socket.
The token is read from its file inside this process: it never appears on a command line (/proc is
readable by every user on a shared host).

  agent.py status                       this PC's PC 상태: each item's level, what it says, how to fix it
  agent.py stopped                      stopped agents: key, name, where it ran, review, options it would use
  agent.py recover KEY [--workspace W] [--rc keep|new|off] [--model M --effort E --bypass|--no-bypass]
                                             start a stopped agent again in herdr; follows the job to its end.
                                             Options are all or nothing: Ovis replaces argv's model, effort and
                                             bypass with what is given, so a lone --effort would drop the model
                                             and bypass. Without them it follows argv and the transcript.
  agent.py restart PANE [--rc keep|new|off] [--wait-idle-min N] [--no-follow]
                                             restart a herdr pane's agent on the same conversation; follows the job
                                             (--no-follow: start it and return, for a session restarting itself)
  agent.py job ID                       follow a job to its end (prints each step once)
  agent.py msg --from ME [--re ID] TO TEXT...   an agent message through the Hub (DURE_ENDPOINT is the Hub's,
                                             DURE_NO_TOKEN=1); TEXT - reads it from stdin. Says where it is
  agent.py msg --from ME --at ISO8601 TO TEXT...   schedule a one-time message to oneself or a team member
  agent.py msg --from ME --scheduled | --cancel ID   list one's schedules or cancel a pending one
  agent.py msgs [--limit N]             the Hub's message log, newest first
  agent.py agents                       every PC's agents a message can go to (the Hub's directory), by their
                                             codes in the agent registry (_dure/agents.md)
  agent.py agent-list                   the agent registry and who of it runs where; live agents it lacks
  agent.py agent-apply [CODE...]        make agents answer to their registry names: herdr's agent name becomes
                                             the code, a Claude's conversation (and RC title) the display name
                                             (/rename, only into an idle agent's empty box). Default: every live one
  agent.py agent-rename OLD NEW [--title T] [--from ME]   the registry row OLD becomes NEW (OLD kept as an old
                                             name; the title's code too unless T), saved to the vault, then applied
  agent.py agent-add SYMBOL --pc PC --kind claude|codex|omp|agy --title T --does D --dept DEPT [--number N] [--from ME]
                                             a new row under SYMBOL with its next number (0 when the symbol has none
                                             yet), saved to the vault; then start the agent in Ovis by that name
  agent.py agent-open SYMBOL|CODE --from LEAD --pc PC --kind claude|codex --does D --dept DEPT --cwd DIR
  agent.py agent-rest [CODE]            from an agent's own window (never a claude -p run): its registry row to 쉼 with
                                             its 이어 받기 (this window's conversation id and folder, from this PC's Ovis),
                                             then Ovis closes the window when this turn ends (the board's 끄기 asks for it);
                                             its own CODE does the same, even with --session and --cwd. A Codex shell
                                             with no HERDR_PANE_ID is found by its CODEX_THREAD_ID
  agent.py agent-rest CODE --session ID --cwd DIR   for another agent, or outside an agent's window (the board's 그냥 닫기),
                                             CODE's row alone to 쉼 with that 이어 받기; no window closes
  agent.py agent-wake CODE              CODE's row to 일함, its 이어 받기 emptied, then its names applied (the board's 켜기);
                                             exit 4 when only the names failed (the row is saved)
                                             The registry is changed under the vault lock: pull, the row, commit, push,
                                             again from the pull when another PC pushed first
  agent.py notices [--for CODE] [--all|--peek] [--hook]
                                             the Hub's notices (공지) for this pane's agent (HERDR_PANE_ID, as this
                                             PC's Ovis at DURE_LOCAL_ENDPOINT knows it) or CODE, on DURE_PC_NAME:
                                             the unread ones, now read; --all every one for it, --peek unread
                                             without marking. First, what the agent is in charge of: its projects'
                                             first pages and open parts by path (vault format v0.2), from this
                                             PC's vault copy. --hook: a Claude hook's JSON on stdout when there are
                                             unread ones, or at SessionStart what it is in charge of, else nothing;
                                             always exit 0, within a few seconds

  agent.py claude-status                the Hub's view of every PC's Claude login: its organization, when it ends, the
                                             organization logins saved on it
  agent.py claude-use ORG [--from ME]  every PC's Claude onto ORG (a name or an org id) from the Hub: every PC
                                             checked first, then agents quit, the login swapped, agents started again;
                                             follows the job. --from ME: an agent the user asked to switch, from its own
                                             pane (HERDR_PANE_ID): the switch waits for its turn to end, and tells ME how
                                             it went in an agent message; returns at once
  agent.py claude-add FOLDER            save the organization login `CLAUDE_CONFIG_DIR=FOLDER claude auth login` made
                                             (this PC's Ovis at DURE_LOCAL_ENDPOINT; `dure org add` runs both)
  agent.py claude-forget ORG           remove a saved organization login from this PC

Exit status: 0 when the job ended done, 1 when it failed, 2 for a refused request, 3 when Ovis did not answer.
msg: 0 when it went in, 1 when it waits for an approval or an input, or failed, 2 when the Hub refused it, 3 when the Hub did not answer.
status: 0 when nothing is an error, 1 when something is.
A job that is still running when this command is stopped keeps running in Ovis; `job ID` picks it up again.
"""
import argparse, calendar, glob, http.client, json, os, re, socket, subprocess, sys, time
from datetime import datetime
from urllib.parse import quote

ENDPOINT = os.environ.get('DURE_ENDPOINT') or 'unix:' + os.path.expanduser('~/.local/run/dure/web.sock')
HOST = os.environ.get('DURE_WEB_HOST', 'localhost')
TOKEN_FILE = os.environ.get('DURE_OVIS_TOKEN') or os.path.expanduser('~/.local/state/dure/ovis/token')
LOCAL_ENDPOINT = os.environ.get('DURE_LOCAL_ENDPOINT')
LOCAL_HOST = os.environ.get('DURE_LOCAL_WEB_HOST', 'localhost')
TIMEOUT = 60


class NoAnswer(Exception):
    """Ovis is not there to ask: no socket, nothing listening, or no answer in time"""


class UConn(http.client.HTTPConnection):
    def __init__(self, host, path):
        super().__init__(host, timeout=TIMEOUT)
        self.socket_path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.socket_path)


def connection(endpoint=None, host=None):
    endpoint, host = endpoint or ENDPOINT, host or HOST
    if endpoint.startswith('unix:'):
        return UConn(host.split(':')[0], endpoint[len('unix:'):])
    address, port = endpoint[len('tcp:'):].rsplit(':', 1)
    return http.client.HTTPConnection(address, int(port), timeout=TIMEOUT)


def api(method, path, body=None, endpoint=None, host=None, token=None, root=False, timeout=None):
    # no Origin: a request with no cookie is a CLI client, not a browser. The token goes only to a socket;
    # on 127.0.0.1 behind tailscale serve this PC asks as itself
    endpoint, host = endpoint or ENDPOINT, host or HOST
    headers = {'Host': host}
    if endpoint.startswith('unix:') and (token if token is not None else os.environ.get('DURE_NO_TOKEN') != '1'):
        with open(TOKEN_FILE) as f:
            headers['Authorization'] = f'Bearer {f.read().strip()}'
    if body is not None:
        headers['Content-Type'] = 'application/json'
    conn = connection(endpoint, host)
    if timeout is not None:
        conn.timeout = timeout
    try:
        conn.request(method, f'/api/{path}' if root else f'/api/workspace/dure/{path}', json.dumps(body) if body is not None else None, headers)
        response = conn.getresponse()
        data = response.read()
    except (OSError, http.client.HTTPException) as error:
        raise NoAnswer(str(error)) from error
    try:
        return response.status, json.loads(data or b'null')
    except ValueError:
        return response.status, {'error': {'message': data[:200].decode('utf8', 'replace')}}


def follow(job_id, **where):
    seen = 0
    while True:
        status, job = api('GET', f'job?id={job_id}', **where)
        if status != 200:
            print(f'job {job_id}: {job.get("error", {}).get("message", status)}', file=sys.stderr)
            return 1
        for step in job['steps'][seen:]:
            print(time.strftime('%H:%M:%S', time.localtime(step['at'] / 1000)), step['text'], flush=True)
        seen = len(job['steps'])
        if job['state'] != 'running':
            if job.get('result') is not None:
                print('result:', json.dumps(job['result'], ensure_ascii=False), flush=True)
            # what stopped it: an organization switch's list of what is in the way is there
            if job['state'] != 'done' and job.get('error'):
                print(f'error: {job["error"]}', file=sys.stderr, flush=True)
            return 0 if job['state'] == 'done' else 1
        time.sleep(2)


def started(status, body, **where):
    if status != 202:
        print(f'refused ({status}): {body.get("error", {}).get("message", body)}', file=sys.stderr)
        return 2
    print(f'job {body["job"]}', flush=True)
    return follow(body['job'], **where)


LEVEL_WORD = {'ok': 'ok   ', 'warn': 'warn ', 'error': 'ERROR'}
# shared/dure/messages.ts msg.state.*: where a message is; answered when a message answers it
STATE_WORD = {'sending': '전송 중', 'queued': '전달됨', 'read': '읽음', 'answered': '답장 받음', 'held': '승인 필요',
              'stalled': '입력 필요', 'failed': '실패'}
# herdr's agent_status, as the panel says it
STATUS_WORD = {'working': '작업 중', 'idle': '대기', 'done': '대기', 'blocked': '막힘', 'unknown': '알 수 없음'}


def state_of(message):
    return 'answered' if message.get('answers') else message['state']


def clock(ms):
    return time.strftime('%H:%M', time.localtime(ms / 1000))


def text_of(msg):
    return msg.get('text', msg.get('code', '')) if isinstance(msg, dict) else str(msg or '')


def send_message(args):
    text = sys.stdin.read() if args.text == ['-'] else ' '.join(args.text)
    body = {'from': args.sender, 'to': args.to, 'text': text}
    if args.re:
        body['re'] = args.re
    status, reply = api('POST', 'message', body)
    if status != 200:
        print(f'refused ({status}): {text_of(reply.get("error", {}).get("msg")) or reply.get("error", {}).get("message", reply)}', file=sys.stderr)
        return 2
    message = reply['message']
    where = ', '.join(part for part in (message.get('agent'), message.get('pc')) if part)
    print(f'#{message["id"]} → {message["to"]}{f" ({where})" if where else ""}: {STATE_WORD.get(message["state"], message["state"])}')
    if message.get('why'):
        print(f'    {text_of(message["why"])}')
    if message['state'] == 'queued':
        print('    상대가 작업 중이라 곧 읽습니다. Hub가 이어서 확인하고, dure msgs에 읽음으로 바뀝니다')
    if message['state'] == 'held':
        print('    받는 Claude가 승인 창을 띄웠습니다: 그 PC에 crossSessionInbound: accept가 없습니다(사용자에게 알립니다)')
    if message['state'] == 'stalled':
        print('    Codex가 쉬는데 queue가 멈췄습니다(Esc 뒤). 그 창에 사람이 한 번 입력해야 읽습니다(사용자에게 알립니다)')
    if message['state'] == 'failed' and message.get('nextTry'):
        print(f'    Hub가 {clock(message["nextTry"])}에 다시 보냅니다. 다시 보내지 않습니다')
    return 1 if message['state'] in ('held', 'stalled', 'failed') else 0


def schedule_time(text):
    try:
        at = datetime.fromisoformat(text[:-1] + '+00:00' if text.endswith('Z') else text)
        if at.utcoffset() is None:
            raise ValueError('offset required')
        ms = calendar.timegm(at.utctimetuple()) * 1000 + at.microsecond // 1000
    except (ValueError, OverflowError):
        raise argparse.ArgumentTypeError('시간대까지 적어 주세요 (예: 2026-12-19T04:15:00+09:00)') from None
    if ms <= time.time() * 1000:
        raise argparse.ArgumentTypeError('미래 시각을 적어 주세요')
    return ms


SCHEDULE_WORD = {'pending': '예약됨', 'sent': '메시지 생성됨', 'cancelled': '취소됨', 'failed': '실패'}


def print_schedule(schedule):
    at = datetime.fromtimestamp(schedule['at'] / 1000).astimezone().isoformat(timespec='milliseconds')
    state = SCHEDULE_WORD.get(schedule['state'], schedule['state'])
    message = f' · 메시지 #{schedule["messageId"]}' if schedule.get('messageId') else ''
    print(f'{schedule["id"]} · {at} · {schedule["from"]} → {schedule["to"]} · {state}{message}')
    if schedule.get('why'):
        print(f'    {schedule["why"]}')
    for line in schedule['text'].splitlines():
        print(f'    {line}')


def message_schedule(args):
    if args.scheduled:
        status, reply = api('GET', 'message-schedule?from=' + quote(args.sender, safe=''))
    elif args.cancel is not None:
        status, reply = api('POST', 'message-schedule', {'from': args.sender, 'cancel': args.cancel})
    else:
        text = sys.stdin.read() if args.text == ['-'] else ' '.join(args.text)
        status, reply = api('POST', 'message-schedule', {'from': args.sender, 'to': args.to, 'text': text, 'at': args.at})
    if status != 200:
        print(f'refused ({status}): {error_text(reply, status)}', file=sys.stderr)
        return 2
    schedules = reply['schedules'] if args.scheduled else [reply['schedule']]
    for schedule in schedules:
        print_schedule(schedule)
    if not schedules:
        print('예약한 메시지가 없습니다.')
    return 0


def send_notify(args):
    text = sys.stdin.read() if args.text == ['-'] else ' '.join(args.text)
    status, reply = api('POST', 'notify', {'from': args.sender, 'text': text, 'asked': bool(args.asked)})
    if status != 200:
        print(f'refused ({status}): {error_text(reply, status)}', file=sys.stderr)
        return 2
    notice = reply['notice']
    print(f'알림 보냄 → 사용자의 폰: {notice["title"]}{" (사용자가 시킨 알림)" if notice.get("asked") else ""}')
    if not notice.get('pane'):
        print('    Hub가 이 에이전트의 창을 찾지 못해, 알림을 누르면 현황판이 열립니다')
    return 0


def show_messages(limit):
    status, reply = api('GET', f'messages?limit={limit}')
    if status != 200:
        print(f'messages: {text_of(reply.get("error", {}).get("msg")) or reply.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    for message in reply['messages']:
        at = time.strftime('%m-%d %H:%M', time.localtime(message['at'] / 1000))
        re = f' re #{message["re"]}' if message.get('re') else ''
        answers = f'  답장 {", ".join("#" + one for one in message["answers"])}' if message.get('answers') else ''
        read = f' {clock(message["readAt"])}' if message.get('readAt') and not message.get('answers') else ''
        print(f'{at} #{message["id"]} {message["from"]}→{message["to"]}{re}  {STATE_WORD.get(state_of(message), message["state"])}{read}{answers}')
        print(f'    {message["text"].splitlines()[0][:150] if message["text"] else ""}')
        if message.get('why'):
            print(f'    {text_of(message["why"])}')
    if not reply['messages']:
        print('no messages yet')
    return 0


def reset_clock(iso):
    """an ISO time as MM-DD HH:MM in this PC's time zone; '-' when there is none or it cannot be read"""
    if not iso:
        return '-'
    try:
        import datetime
        when = datetime.datetime.fromisoformat(re.sub(r'Z$', '+00:00', re.sub(r'\.\d+', '', iso)))
        if when.tzinfo is None:
            when = when.replace(tzinfo=datetime.timezone.utc)
        return when.astimezone().strftime('%m-%d %H:%M')
    except ValueError:
        return '-'


def show_usage():
    """one line per usage window the Hub knows (GET /api/usage): provider, window, percent used, when it frees up.
    The account (an e-mail) is not shown"""
    status, reply = api('GET', 'usage', root=True)
    if status != 200:
        print(f'usage: {text_of(reply.get("error", {}).get("msg")) or reply.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    for provider in reply.get('providers') or []:
        problem = f'  {text_of(provider["problem"])}' if provider.get('problem') else ''
        windows = provider.get('windows') or []
        if not windows:
            print(f'{provider["id"]}{problem}')
        for one in windows:
            name = ('5h' if one.get('kind') == 'session' else one.get('kind') or '?') + (f' {one["scope"]}' if one.get('scope') else '')
            used = one.get('used_percent')
            shown = '-' if used is None else f'{used:g}%'
            print(f'{provider["id"]}  {name}  {shown}  {reset_clock(one.get("resets_at"))}{problem}')
    if not reply.get('providers'):
        print('no usage yet')
    return 0


def show_agents():
    status, reply = api('GET', 'directory')
    if status != 200:
        print(f'agents: {text_of(reply.get("error", {}).get("msg")) or reply.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    for index, pc in enumerate(reply['pcs']):
        link = pc.get('link')
        tunnel = '' if not link else '  reverse tunnel ' + ('연결됨' if link.get('present') and link.get('answers') else '응답 없음' if link.get('present') else '없음')
        print(f'{pc["pc"]}{" (Hub)" if index == 0 else ""}{tunnel}{"" if pc["ok"] else "  응답 없음: " + pc.get("why", "")}')
        for agent in sorted((one for one in reply['agents'] if one['pc'] == pc['pc']), key=lambda one: one['code'].lower()):
            status_word = STATUS_WORD.get(agent.get('status') or '', agent.get('status') or 'herdr 밖')
            twin = f'  이름이 겹침: {agent["code"]}@{agent["pc"]}로 보냅니다' if agent.get('duplicate') else ''
            unlisted = '  명부에 없음' if agent.get('registered') is False else ''
            kind_word = {'claude': 'Claude', 'codex': 'Codex', 'omp': 'OMP', 'agy': 'agy'}.get(agent['kind'], agent['kind'])
            print(f'  {agent["code"]:<8} {kind_word:<6}  {status_word:<6} {agent["name"]}{twin}{unlisted}')
    return 0


def in_own_herdr():
    """the pane is in this PC's herdr session, the one its Ovis serves. A pane of another session (a test one, run
    with --session) has pane ids of its own, w2:p1 like a real agent's, and must not pass for that agent.
    The pane hands down its server's socket, .../sessions/<name>/herdr.sock; HERDR_SESSION here is this PC's
    (env.sh exports values.env's over the pane's). No socket in the pane: as before, the pane id alone"""
    sock = os.environ.get('HERDR_SOCKET_PATH')
    want = os.environ.get('HERDR_SESSION')
    if not sock or not want:
        return True
    return os.path.basename(os.path.dirname(sock)) == want


def own_code(session=None):
    """this pane's agent's code: this PC's Ovis knows its agents' panes. None outside an agent's pane, and in a
    pane of another herdr session. Reuse the session's cached code only while it is current in the local registry."""
    pane = os.environ.get('HERDR_PANE_ID')
    if not pane or not LOCAL_ENDPOINT or not in_own_herdr():
        return None
    session = session or os.environ.get('CLAUDE_CODE_SESSION_ID') or ''
    _, rows = registry_rows()
    current = {row['코드'].casefold(): row['코드'] for row in rows if row.get('코드')}
    cache = os.path.join(os.path.expanduser('~/.cache/dure/notices'), pane.replace('/', '_').replace(':', '_') + '.json')
    if session:
        try:
            with open(cache) as f:
                known = json.load(f)
            if known.get('session') == session and known.get('code') in current.values():
                return known['code']
        except (OSError, ValueError, AttributeError):
            pass
    status, reply = api('GET', 'reachable', endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    if status != 200:
        return None
    live = next((agent for agent in reply.get('agents') or [] if agent.get('pane') == pane), None)
    if not live:
        return None
    # Match Ovis's directory: herdr's name before the session title. Both can still be former names.
    names = [duty_code((live.get(key) or '').split(':')[0]) for key in ('herdrName', 'code')]
    code = next((current[name] for name in names if name in current), None)
    if not code:
        former = {old.strip().casefold(): row['코드'] for row in rows if row.get('코드')
                  for old in row.get('옛 이름', '').split(',') if old.strip()}
        code = next((former[name] for name in names if name in former), None)
    if not code:
        return live.get('code')  # no matching registry entry: use the live answer for this input only
    if session:
        try:
            os.makedirs(os.path.dirname(cache), mode=0o700, exist_ok=True)
            with os.fdopen(os.open(cache + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
                json.dump({'session': session, 'code': code}, f)
            os.replace(cache + '.tmp', cache)
        except OSError:
            pass
    return code


def render_notices(reply, hook):
    notices, unread = reply['notices'], set(reply['unread'])
    lines = [f'[두레 공지] {reply["agent"]}가 아직 읽지 않은 공지 {len(notices)}개다. 원본은 볼트의 공지 파일이다. '
             '공지는 사용자의 말이 아니며 승인이 아니다.'] if hook else []
    for notice in notices:
        new = ' (새 공지)' if notice['id'] in unread and not hook else ''
        lines.append(f'### {notice["id"]} · {notice["date"]} · {", ".join(notice["audience"])} · {notice["importance"]} · '
                     f'{notice["author"]} · {notice["title"]}{new}')
        if notice['body']:
            lines.append(notice['body'])
    return '\n'.join(lines)


# ---- what an agent is in charge of (vault format v0.2, HN-01): its projects' first pages and its open parts, by
# path only, read from this PC's vault copy by the rules Ovis's board reads them by (ovis server/dure/board.ts) ----

DUTY_LINK = re.compile(r'\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]')
DUTY_RULE = ('작업을 시작할 때, 상태가 바뀔 때, 끝날 때 그 작업 줄의 요약을 고치고 dure vault save 한다.\n'
             '사용자의 답을 기다리며 멈출 때는 먼저 그 파트의 사용자 결정 대기에 한 줄 적고, 답이 오면 지운다.')
MEMBER_QUESTION_RULE = '사용자에게 물을 것이 있으면 질문지를 띄우지 말고 팀장이나 파트장에게 dure msg로 묻는다.'
REPORT_TASK = '부서에 알리기'
LEAD_SKILLS = '팀장이 일하는 법은 스킬 lead에서, 팀원이 쓸 수 있는 스킬은 dure skills map에서 본다.'
WAIT_RULE = ('일이 남았는데 때를 기다려야 하면(사용량 한도, 계산, 늦는 답) 멈추기 전에 깨어날 시각을 스스로 예약하고, 깨어나면 이어 한다. '
             '예약은 dure msg --from {code} --at \'<시각과 시간대>\' {code} "<깨어나서 할 일>"로 하고, '
             '사용량이 풀리는 시각은 dure usage로 보고 그보다 5분쯤 뒤로 잡는다.')


def duty_user_folder(top):
    """a top folder of the vault that is the user's or the harness's, never a group (board.ts isUserFolder)"""
    return top in ('Command', 'Personal', '_inbox', '_sync', '_dure', 'archive') or top.startswith(('_', '.'))


def in_archive(vault, path):
    return any(os.path.relpath(resolve(path), resolve(vault)).split(os.sep)[0] == 'archive'
               for resolve in (os.path.abspath, os.path.realpath))


def duty_note(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        return note_parts(f.read())


def note_parts(text):
    """a note's frontmatter as its `key: value` lines (quotes taken off) and the text after it (board.ts frontmatter)"""
    head = re.match(r'---\r?\n([\s\S]*?)\r?\n---[ \t]*(?:\r?\n|$)', text)
    if not head:
        return {}, text
    meta = {}
    for line in re.split(r'\r?\n', head.group(1)):
        pair = re.match(r'([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*)$', line)
        if pair:
            meta[pair.group(1)] = re.sub(r'^(["\'])(.*)\1$', r'\2', pair.group(2).strip())
    return meta, text[head.end():]


def duty_prop(meta, key):
    return (meta.get(key) or '').strip() or None


def duty_plain(text):
    """one plain line: a link by its alias, else its note's name; no markup"""
    text = DUTY_LINK.sub(lambda m: m.group(2) if m.group(2) is not None else m.group(1).strip().rsplit('/', 1)[-1], text)
    return re.sub(r'\s+', ' ', re.sub(r'\*\*|__|`', '', text)).strip()


def duty_code(value):
    """an agent's code in `lead:`, `owner:` (X2@pc: X2) or `담당:`, for comparing"""
    return (value or '').split('@')[0].strip().casefold()


def duty_tasks(body):
    """the tasks of a part's "## 작업" (board.ts parseTasks): each top-level checkbox line (its words its name, done
    when checked) and the codes of the first `- 담당:` among the lines one step under it"""
    lines, inside = [], False
    for index, line in enumerate(body.split('\n')):
        if line.startswith(('## ', '# ')):
            inside = line.startswith('## ') and line[3:].strip() == '작업'
            continue
        if inside:
            lines.append((index, line.rstrip('\r')))
    tasks, task, seen, step = [], None, False, None
    for index, line in lines:
        if not line.strip():
            continue
        indent = len(re.match(r'[ \t]*', line).group(0).replace('\t', '    '))
        if indent == 0:
            box = re.match(r'-\s+\[([ xX])\]\s+(.*)$', line)
            task = {'name': re.sub(r'\s*[—–]\s*$', '', duty_plain(box.group(2))), 'done': box.group(1) != ' ', 'owners': []} if box else None
            if task:
                tasks.append(task)
            seen, step = False, None
            continue
        if task is None:
            continue
        step = indent if step is None else step
        pair = re.match(r'[ \t]*[-*+]\s+([^:：]+?)\s*[:：][ \t]*(.*)$', line) if indent == step else None
        if not pair or pair.group(1).strip() != '담당' or seen:
            continue
        seen = True
        task['owner_line'] = index
        task['owners'] = [code for code in (duty_plain(one) for one in re.split(r'[,，、]', pair.group(2)))
                          if code and not re.match(r'없음(?:$|[^가-힣A-Za-z0-9])', code)]
    return tasks


def report_count(body):
    """Top-level items still waiting for a librarian, without the empty section's placeholder."""
    section = re.search(r'^##[ \t]+부서에 알릴 것[ \t]*\r?$(.*?)(?=^#{1,2}[ \t]|\Z)', body, re.M | re.S)
    if not section:
        return 0
    return sum(1 for line in section[1].splitlines() if line.startswith('- ') and line[2:].strip() not in ('', '없음'))


def on_project_page(body, me):
    """A member can have no open tasks yet. The first column may say e.g. 'A7 (pc1)'."""
    lines = body.splitlines()
    try:
        _, columns, rows = table(lines, '팀원')
    except SystemExit:
        return False
    return columns[0] == '팀원' and any(duty_code(duty_plain(cells(lines[i])[0]).split(' ')[0]) == me for i in rows)


def part_files(home):
    """The project format keeps its parts only in the parts directory."""
    folder = glob.escape(os.path.dirname(home))
    return sorted(glob.glob(os.path.join(folder, 'parts', '*.md')))


def duties(vault, code, management=None, members=None):
    """what CODE is in charge of in the vault: the first pages `<group>/<project>/00-<project>.md` with `type: project`
    and a `group` key whose `lead:` is CODE (a closed project's left out), and of those projects' parts the
    ones not done whose `owner:` is CODE, and the others' tasks not done with CODE in their `담당:`. Only these two
    paths' files are read. Returns first pages [(path, name, code)], parts [(path, project code, lead)] and
    tasks [(part path, [names])]. Also collect open management parts and membership by first page when requested."""
    me = duty_code(code)
    leads, owned, assigned = [], [], []
    for home in sorted(glob.glob(os.path.join(glob.escape(vault), '*', '*', '00-*.md'))):
        rel = os.path.relpath(home, vault).replace(os.sep, '/')
        m = re.match(r'([^/]+)/([^/]+)/00-([^/]+)\.md$', rel)
        if not m or m.group(2) != m.group(3) or duty_user_folder(m.group(1)) or in_archive(vault, home):
            continue
        try:
            meta, body = duty_note(home)
        except OSError:
            continue
        if duty_prop(meta, 'type') != 'project' or 'group' not in meta \
                or (duty_prop(meta, 'status') or '').lower() in ('closed', '종료', '닫힘'):
            continue
        project = duty_prop(meta, 'code')
        lead = (meta.get('lead') or '').split('@')[0].strip()
        member = me and (lead.casefold() == me or on_project_page(body, me))
        reports = []
        if me and lead.casefold() == me:
            title = next((line[2:] for line in body.split('\n') if re.match(r'#\s+\S', line)), '')
            leads.append((rel, duty_plain(title) or m.group(2), project))
        for part in part_files(home):
            if in_archive(vault, part):
                continue
            try:
                meta, body = duty_note(part)
            except OSError:
                continue
            if (duty_prop(meta, 'status') or '').lower() in ('done', 'closed', '닫힘'):
                continue
            path = os.path.relpath(part, vault).replace(os.sep, '/')
            owner = me and duty_code(meta.get('owner')) == me
            tasks = [task for task in duty_tasks(body) if not task['done']]
            names = [task['name'] for task in tasks if me and me in map(duty_code, task['owners'])]
            member = member or owner or bool(names)
            if management is not None and duty_prop(meta, 'standing') == 'true':
                reports.append((path, any(task['name'] == REPORT_TASK for task in tasks), report_count(body)))
                names = [name for name in names if name != REPORT_TASK]
            if owner:
                owned.append((path, project, lead))
                continue
            if me and names:
                assigned.append((path, names))
        if member and members is not None:
            members.append(rel)
        for path, active, count in reports:
            management[path] = (rel, active and member, count)
    return leads, owned, assigned


def part_contact(owned, project=None):
    """Whom a part owner can ask to open a teammate, once per project even with several open parts."""
    contacts = {}
    for path, short, lead in owned:
        if project and (short or '').casefold() != project.casefold():
            continue
        if CODE.fullmatch(lead):
            contacts[short or path.split('/')[1]] = lead
    if not contacts:
        return ''
    leads = set(contacts.values())
    if len(leads) == 1:
        return f'팀장 {leads.pop()}'
    return '해당 프로젝트의 팀장(' + ', '.join(f'{name} {lead}' for name, lead in contacts.items()) + ')'


def with_particle(word, after_final, after_vowel):
    """WORD and the particle its last sound takes, a code read in English (X2는, X3가, M1은)"""
    last = word[-1:].lower()
    final = (ord(last) - 0xAC00) % 28 != 0 if '가' <= last <= '힣' else last in '179lmnr'
    return word + (after_final if final else after_vowel)


def registry_rows(vault=None):
    """Read this PC's registry for hooks, which also run before the vault is available."""
    try:
        vault = vault or vault_dir()
        with open(os.path.join(vault, registry_file(vault)), encoding='utf-8') as f:
            lines = f.read().split('\n')
        _, cols, rows = table(lines, '에이전트')
        return cols, [dict(zip(cols, cells(lines[i]))) for i in rows]
    except (OSError, ValueError, IndexError, SystemExit):
        return [], []


def registry_start(vault, code):
    """The agent's kind and department at startup."""
    cols, rows = registry_rows(vault)
    for row in rows:
        if row.get('코드', '').lower() == code.lower():
            return row.get('종류', ''), row.get('부서', '')
    return '', ''


def dept_line(vault, dept):
    """Read the same catalog as dure skills map, without running link or parsing its display text."""
    import runpy
    tool = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), 'tools', 'skill-link', 'skill-link')
    try:
        entries, _, _ = runpy.run_path(tool)['skill_catalog'](vault)
        names = sorted({name for name, _, info in entries if info.get('scope') == '부서' and info.get('dept') == dept})
        skills = ', '.join(names) or '등록된 스킬 없음'
    except (OSError, ValueError, KeyError):
        skills = '스킬 목록을 읽지 못함'
    return f'{dept} 부서 · {skills} · 공용 스킬은 누구나 쓴다.'


def new_member_report(code):
    """The Hub saved the new member and the task together. A different PC may still have the previous copy."""
    try:
        status, board = api('GET', 'board', timeout=3)
        if status == 200:
            me = duty_code(code)
            dept = next((a.get('dept') for a in board['agents'] if duty_code(a['code']) == me), None)
            parts = (b for g in board['groups'] for p in g['projects'] for b in p.get('parts', []))
            paths = [b['path'] for b in parts if b.get('standing') and b['open'] and not b['path'].startswith('archive/') and
                     any(not t['done'] and t['name'] == REPORT_TASK and me in map(duty_code, t['owners']) for t in b['tasks'])]
            return paths, dept
    except (NoAnswer, OSError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return [], None


def duty_text(vault, code, *, check_board=False):
    """a few lines for CODE's agent as it starts: its first pages and open parts by path, the tasks it is only
    named on, and the rule for a task line when it leads or owns; '' when it has none"""
    management = {}
    members = []
    leads, owned, assigned = duties(vault, code, management, members)
    lines = []
    if leads:
        names = ', '.join(f'{name}({short})' if short else name for _, name, short in leads)
        lines.append(f'{with_particle(code, "은", "는")} {names}의 팀장이다. 첫 장: {", ".join(path for path, _, _ in leads)}')
    if owned:
        paths = ', '.join(path for path, _, _ in owned)
        lines.append(('' if lines else f'{with_particle(code, "이", "가")} ') + '파트장으로 맡은 열린 파트: ' + paths)
        if not leads and (contact := part_contact(owned)):
            lines.append(f'팀원이 더 필요하면 {contact}에게 요청한다. 팀원은 팀장이 연다.')
    if assigned:
        work = '; '.join(f'{", ".join(names)} — {path}' for path, names in assigned)
        lines.append(('' if lines else f'{with_particle(code, "이", "가")} ') + '담당인 작업: ' + work)
    if leads or owned:
        lines.append(DUTY_RULE)
    kind, dept = registry_start(vault, code)
    paths = [path for path, (_, report, _) in management.items() if report]
    if check_board and not (kind or dept or paths) and os.path.isdir(vault):
        paths, dept = new_member_report(code)
    if (members or paths) and not (leads or owned):
        lines.append(MEMBER_QUESTION_RULE)
    if paths:
        lines.append(f'{REPORT_TASK} — {", ".join(paths)}')
        lines.append('맡은 작업을 닫을 때 부서에 알릴 규칙이나 노하우가 있으면 “부서에 알릴 것”에 한 줄로 적는다.')
    if leads:
        lines.append(LEAD_SKILLS)
        lines.append(WAIT_RULE.format(code=code.split('@', 1)[0].strip()))
    elif dept:
        lines.append(dept_line(vault, dept))
    if dept == '사서':
        for path, (home, _, count) in management.items():
            if count:
                lines.append(f'부서에 알릴 것: {os.path.basename(os.path.dirname(home))} {count}줄 — {path}')
    if not lines:
        return ''
    return '[두레 맡은 일, 경로는 볼트 기준] ' + '\n'.join(lines)


def own_duties(code):
    """duty_text from this PC's vault copy; '' when the vault is not known here or anything goes wrong"""
    try:
        return duty_text(vault_dir(), code, check_board=True)
    except (Exception, SystemExit):  # noqa: BLE001 - never in the way of the agent's start or of its notices
        return ''


def notices_hook():
    """a Claude hook (UserPromptSubmit, SessionStart): the unread notices as its JSON, then marked read, and at
    SessionStart what the agent is in charge of (own_duties) before them; else nothing. Always 0, within a few
    seconds: no answer, or anything wrong, is no notice, never a held agent"""
    global TIMEOUT
    TIMEOUT = 3
    # a `claude -p` run started inside an agent's window is not that agent: no duties, no notices, nothing marked read
    if os.environ.get('CLAUDE_CODE_ENTRYPOINT') == 'sdk-cli':
        return 0
    try:
        try:
            given = json.load(sys.stdin)
        except (ValueError, OSError):
            given = {}
        given = given if isinstance(given, dict) else {}
        host = os.environ.get('DURE_PC_NAME') or ''
        code = own_code(given.get('session_id'))
        if not code or not host:
            return 0
        agent = f'{code}@{host}'
        event = given.get('hook_event_name') or 'UserPromptSubmit'
        # what it is in charge of at the start only (startup, resume, clear, compact): at every input it would pile up
        parts = [own_duties(code)] if event == 'SessionStart' else []
        try:
            status, reply = api('GET', f'notices?agent={quote(agent)}')
        except Exception:  # noqa: BLE001 - no notices then, the rest still goes in
            status, reply = None, None
        if status != 200 or not isinstance(reply, dict) or not reply.get('notices'):
            reply = None
        else:
            parts.append(render_notices(reply, True))
        context = '\n\n'.join(part for part in parts if part)
        if not context:
            return 0
        sys.stdout.write(json.dumps({'hookSpecificOutput': {'hookEventName': event, 'additionalContext': context}}, ensure_ascii=False) + '\n')
        sys.stdout.flush()
        if reply is None:
            return 0
        # read only now, and only what it was shown: a hook that gave up earlier finds them unread next time. A refused
        # mark leaves them unread, shown again before every input: say so where a person looking finds it
        marked, answer = api('POST', 'notices', {'agent': agent, 'ids': [notice['id'] for notice in reply['notices']]})
        if marked != 200:
            print(f'dure notices: marking read refused ({marked}): {error_text(answer, marked) if isinstance(answer, dict) else answer}', file=sys.stderr)
    except Exception:  # noqa: BLE001 - a hook never fails the agent's input
        pass
    return 0


def show_notices(args):
    if args.hook:
        return notices_hook()
    host = os.environ.get('DURE_PC_NAME') or ''
    try:
        code = args.agent or own_code()
    except (NoAnswer, OSError):
        code = None
    if not code or not host:
        print('notices: 이 창의 에이전트를 알 수 없다(herdr 창 밖이거나 Ovis가 모른다). --for <이름>을 준다', file=sys.stderr)
        return 2
    agent = f'{code}@{host}'
    duty = own_duties(code)
    if duty:
        print(duty + '\n', flush=True)
    status, reply = api('GET', f'notices?agent={quote(agent)}' + ('&all=1' if args.all else ''))
    if status != 200 or not isinstance(reply, dict):
        error = (reply or {}).get('error', {}) if isinstance(reply, dict) else {}
        print(f'notices: {text_of(error.get("msg")) or error.get("message", status)}', file=sys.stderr)
        return 2
    if reply.get('readError'):
        print(f'공지를 읽지 못했다: {reply["readError"]}', file=sys.stderr)
    for problem in reply.get('problems') or []:
        print(f'꼴이 맞지 않아 읽지 못한 공지: {problem["heading"]} ({problem["why"]})', file=sys.stderr)
    if not reply['notices']:
        print(f'{agent}: ' + ('공지 없음' if args.all else '안 읽은 공지 없음'))
        return 0
    print(render_notices(reply, False), flush=True)
    if not args.all and not args.peek:
        api('POST', 'notices', {'agent': agent, 'ids': [notice['id'] for notice in reply['notices']]})
    return 0


def ends_text(iso):
    if not iso:
        return '?'
    try:
        at = calendar.timegm(time.strptime(iso[:19], '%Y-%m-%dT%H:%M:%S'))  # Claude's times are UTC (…Z)
    except ValueError:
        return iso
    days = (at - time.time()) / 86400
    when = time.strftime('%m-%d %H:%M', time.localtime(at))
    return f'{when}에 끝남' if days <= 0 else f'{when}까지 ({days:.0f}일)' if days >= 1 else f'{when}까지 ({days * 24:.0f}시간)'


def claude_view():
    status, view = api('GET', 'claude-login')
    if status != 200:
        print(f'claude-login: {view.get("error", {}).get("message", status)}', file=sys.stderr)
        return None
    return view


def claude_status():
    view = claude_view()
    if view is None:
        return 2
    orgs = set()
    for pc in view['pcs']:
        if not pc['installed']:
            print(f'{pc["label"]:<10} Claude 없음')
            continue
        orgs.add(pc.get('orgId'))
        now = f'{pc.get("orgName") or "?"} · {ends_text(pc.get("loginExpiresAt"))}' if pc['loggedIn'] else '로그인 안 됨'
        if pc.get('accountShows'):
            now += f' (계정 표시는 {pc["accountShows"]}: 전환 때 맞춤)'
        print(f'{pc["label"]:<10} {now}{"" if pc["reachable"] else " (답 없음: 마지막으로 읽은 것)"}')
        for saved in pc.get('saved') or []:
            print(f'{"":10}   저장: {saved["orgName"]} · {ends_text(saved.get("loginExpiresAt"))}')
    if len(orgs) > 1 or None in orgs:
        print('PC마다 조직이 다르거나 로그인이 안 된 PC가 있습니다')
    return 0


def org_id(view, requested):
    for pc in view['pcs']:
        for org, name in [(pc.get('orgId'), pc.get('orgName'))] + [(t['orgId'], t['orgName']) for t in pc.get('saved') or []]:
            if org and (requested == org or (name or '').lower() == requested.lower()):
                return org, name
    return None, None


def claude_use(requested, asker=None):
    view = claude_view()
    if view is None:
        return 2
    org, name = org_id(view, requested)
    if not org:
        print(f'{requested}: 어느 PC에도 그 조직 로그인이 없습니다 (dure org status)', file=sys.stderr)
        return 2
    body = {'orgId': org}
    if asker:
        # the asking agent is at work running this: the Hub waits for its turn to end, so this must not wait on the job
        pane, pc = os.environ.get('HERDR_PANE_ID', ''), os.environ.get('DURE_PC_NAME', '')
        if not pane or not pc:
            print('org use --from: herdr 창 안의 에이전트가 씁니다 (HERDR_PANE_ID, DURE_PC_NAME이 없음)', file=sys.stderr)
            return 2
        body['requester'] = {'pc': pc, 'pane': pane, 'name': asker}
    print(f'모든 PC를 {name} 조직으로 바꿉니다', flush=True)
    status, reply = api('POST', 'org', body)
    if not asker or status != 202:
        return started(status, reply)
    print(f'job {reply["job"]}: {asker}의 차례가 끝나면 시작합니다(최대 5분). 끝나면 {asker}에게 메시지로 알립니다', flush=True)
    return 0


def claude_follow():
    """a PC that sleeps (lib/catch-up; a laptop): onto the organization the Hub's last switch went to, when nothing is in the way"""
    try:
        view = claude_view()
    except NoAnswer:
        return 0
    target = (view or {}).get('target') or {}
    org, name = target.get('orgId'), target.get('orgName') or target.get('orgId')
    if not org:
        return 0
    here = {'endpoint': LOCAL_ENDPOINT, 'host': LOCAL_HOST, 'token': True}
    try:
        status, check = api('GET', f'org-check-pc?orgId={org}', **here)
    except NoAnswer:
        return 0
    if status != 200:
        print(f'org follow: {text_of(check.get("error", {}).get("msg")) or check.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    # said once while it stays the same (catch-up asks every 5 minutes while the user works here)
    last = os.path.join(os.environ.get('DURE_STATE') or os.path.expanduser('~/.local/state/dure'), 'claude-follow.last')
    if check.get('already'):
        if os.path.exists(last):
            os.remove(last)
        return 0
    why = ([text_of(check['problem'])] if check.get('problem') else []) + [f'{b["agent"]}({b["why"]})' for b in check.get('busy') or []] \
        + [f'herdr 밖 Claude {o}' for o in check.get('outside') or []]
    if why:
        said = f'org follow: {name} 조직으로 맞추지 않음, 다음에 다시 봄: {", ".join(why)}'
        try:
            with open(last, encoding='utf-8') as file:
                before = file.read()
        except OSError:
            before = ''
        if said != before:
            print(said, flush=True)
            with open(last, 'w', encoding='utf-8') as file:
                file.write(said)
        return 0
    if os.path.exists(last):
        os.remove(last)
    print(f'org follow: Hub의 마지막 전환이 간 {name} 조직으로 이 PC를 맞춥니다', flush=True)
    status, reply = api('POST', 'org-pc', {'orgId': org}, **here)
    return started(status, reply, **here)


def claude_add(folder):
    status, body = api('POST', 'org-add', {'configDir': folder}, endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    if status != 200:
        print(f'org add: {text_of(body.get("error", {}).get("msg")) or body.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    name = body.get('org')
    print(f'{name} 조직 로그인을 이 PC에 저장했습니다 ({ends_text(body.get("ends"))})')
    return 0


def claude_forget(requested):
    status, mine = api('GET', 'claude-login-pc', endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    org = next((t['orgId'] for t in (mine.get('saved') or []) if requested in (t['orgId'], t['orgName']) or t['orgName'].lower() == requested.lower()), None) if status == 200 else None
    if not org:
        print(f'{requested}: 이 PC에 저장된 그 조직 로그인이 없습니다', file=sys.stderr)
        return 2
    status, body = api('POST', 'org-forget', {'orgId': org}, endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    if status != 200:
        print(f'org forget: {body.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    print(f'{requested} 조직 로그인을 이 PC에서 지웠습니다')
    return 0


def show_status():
    status, body = api('GET', 'pc-status?force=1')
    if status != 200:
        print(f'pc-status: {body.get("error", {}).get("message", status)}', file=sys.stderr)
        return 2
    print(f'PC 상태 ({body.get("host") or "?"}): {body["level"]}')
    for item in body['items']:
        print(f'  {LEVEL_WORD.get(item["level"], item["level"])} {item["group"]:<9} {item["msg"].get("text", item["msg"]["code"])}')
        if item.get('hint'):
            print(f'{"":18}→ {item["hint"].get("text", item["hint"]["code"])}')
    return 1 if body['level'] == 'error' else 0


# ---- the agent registry (_dure/agents.md) ----

REGISTRY_PATH = '_dure/agents.md'
CODE = re.compile(r'^[A-Za-z]+[0-9]+(?:-[a-z])?$')
KINDS = {'claude': 'Claude', 'codex': 'Codex', 'omp': 'OMP', 'agy': 'agy'}
MAX_APPROVAL_REQUIRED = 'effort max는 사용자의 승인이 필요합니다. 승인받은 경우에만 --max-approved를 붙여 주세요.'
MAX_APPROVAL_HELP = '사용자가 effort max를 승인했을 때 지정합니다.'


def require_max_approval(args):
    effort = (getattr(args, 'effort', None) or '').strip().lower()
    model = (getattr(args, 'model', None) or '').strip().lower()
    if (effort == 'max' or (args.kind == 'agy' and model.endswith('-max'))) \
            and getattr(args, 'max_approved', False) is not True:
        raise SystemExit(MAX_APPROVAL_REQUIRED)


def error_text(reply, status):
    return text_of(reply.get('error', {}).get('msg')) or reply.get('error', {}).get('message', status)


def agent_list():
    status, reply = api('GET', 'registry')
    if status != 200:
        print(f'agent list: {error_text(reply, status)}', file=sys.stderr)
        return 2
    registry, live = reply['registry'], reply['live']
    if registry.get('readError'):
        print(f'명부를 읽지 못함: {registry["readError"]}')
    by_code = {}
    for agent in live:
        if agent.get('registered'):
            by_code.setdefault(agent['code'].lower(), []).append(agent)
    print(f'명부 {registry.get("path") or REGISTRY_PATH} (볼트 {registry.get("rev") or "?"}): 에이전트 {len(registry["agents"])}')
    for agent in registry['agents']:
        seen = by_code.get(agent['code'].lower(), [])
        if seen:
            one = seen[0]
            herdr = '' if (one.get('herdrName') or '') == agent['code'].lower() else f'  herdr 이름 {one.get("herdrName") or "없음"}'
            title = '' if one['name'] == agent['title'] else f'  제목 "{one["name"]}"'
            state = f'{STATUS_WORD.get(one.get("status") or "", one.get("status") or "herdr 밖")} @{one["pc"]}{herdr}{title}'
        else:
            state = '돌지 않음'
        print(f'  {agent["code"]:<7} {agent["pc"]:<8} {agent["kind"]:<6} {agent["status"]:<4} {state}')
    others = [agent for agent in live if not agent.get('registered')]
    for agent in others:
        print(f'  명부에 없음: {agent["seen"]}@{agent["pc"]} ({agent["name"]})')
    for problem in registry.get('problems') or []:
        print(f'  읽지 않은 줄: {problem}')
    return 0


TITLE_WORD = {'renamed': '제목 바꿈', 'same': '제목 그대로', 'busy': '제목: 작업 중이라 못함(쉴 때 다시)', 'codex': '제목: Codex는 그대로', 'omp': '제목: OMP는 그대로', 'agy': '제목: agy는 그대로',
              'none': '', 'failed': '제목 실패'}


def agent_apply(codes, fetch=False):
    if not codes:
        status, reply = api('GET', 'registry')
        if status != 200:
            print(f'agent apply: {error_text(reply, status)}', file=sys.stderr)
            return 2
        live = {agent['code'].lower() for agent in reply['live'] if agent.get('registered')}
        codes = [agent['code'] for agent in reply['registry']['agents'] if agent['code'].lower() in live]
    worst = 0
    for index, code in enumerate(codes):
        status, reply = api('POST', 'agent-names', {'code': code, 'fetch': fetch and index == 0})
        if status != 200:
            print(f'  {code:<7} {error_text(reply, status)}')
            worst = max(worst, 1)
            continue
        done = reply['done']
        herdr = {'renamed': 'herdr 이름 바꿈', 'same': 'herdr 이름 그대로', 'failed': 'herdr 이름 실패'}[done['herdr']]
        tab = {'renamed': '탭 바꿈', 'other': '탭은 다른 이름이라 둠'}.get(done.get('tab') or '', '')
        parts = [herdr, tab, TITLE_WORD.get(done['title'], done['title'])]
        print(f'  {code:<7} @{done["pc"]:<8} {" · ".join(part for part in parts if part)}{"  " + done["why"] if done.get("why") else ""}')
        if done.get('left'):
            print(f'  주의: {code}의 입력칸에 친 /rename이 남았을 수 있다. 그 창({done.get("pane") or "?"})을 보고 지운다')
            worst = max(worst, 1)
        if done['herdr'] == 'failed' or done['title'] in ('busy', 'failed'):
            worst = max(worst, 1)
    return worst


def vault_dir():
    vault = os.environ.get('DURE_VAULT') or ''
    if not vault:
        try:
            with open(os.path.expanduser('~/.config/dure/vault')) as f:
                vault = f.read().strip()
        except OSError:
            pass
    if not vault or not os.path.isdir(vault):
        raise SystemExit('the vault is not known here (~/.config/dure/vault)')
    return os.path.expanduser(vault)


def registry_file(vault):
    # 지도를 지정했으면 그 파일만 본다. 새 지도에 agents가 없으면 규격 자리다.
    override = os.environ.get('DURE_VAULT_MAP', '').strip()
    paths = [override or '_dure/personal/map.md']
    for path in paths:
        if os.path.isabs(path) or '..' in path.split('/') or in_archive(vault, os.path.join(vault, path)):
            raise SystemExit(f'볼트 안의 지도 경로를 적어 주세요: {path}')
        try:
            with open(os.path.join(vault, path), encoding='utf-8') as f:
                found = re.search(r'^agents:[ \t]*([^#\s]+)', f.read(), re.M)
        except FileNotFoundError:
            continue
        if found:
            name = found.group(1).strip('\'"')
            if name and not os.path.isabs(name) and '..' not in name.split('/'):
                if in_archive(vault, os.path.join(vault, name)):
                    raise SystemExit('archive 안의 파일을 명부로 지정할 수 없습니다.')
                return name
        break
    if in_archive(vault, os.path.join(vault, REGISTRY_PATH)):
        raise SystemExit('archive 안의 파일을 명부로 지정할 수 없습니다.')
    return REGISTRY_PATH


def cells(line):
    return [cell.strip() for cell in line.strip().strip('|').split('|')]


def row_line(values):
    return '| ' + ' | '.join(values) + ' |'


def table(lines, heading):
    """the header line's index, its column names and the rows' indexes of the first table under '## heading'"""
    start = next((i for i, line in enumerate(lines) if re.match(rf'^##\s+{heading}\s*$', line)), None)
    if start is None:
        raise SystemExit(f'the registry has no "## {heading}" section')
    for i in range(start + 1, len(lines) - 1):
        if re.match(r'^#{1,2}\s', lines[i]):
            break
        if lines[i].lstrip().startswith('|') and re.match(r'^\s*\|[\s:|-]+\|\s*$', lines[i + 1]):
            rows, j = [], i + 2
            while j < len(lines) and lines[j].lstrip().startswith('|'):
                rows.append(j)
                j += 1
            return i, cells(lines[i]), rows
    raise SystemExit(f'no table under "## {heading}"')


REGISTRY_TRIES = 4
LOCK_WAIT = 180


def vault_git(vault, *args):
    return subprocess.run(['git', '-C', vault, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, check=False)


def vault_lock(vault):
    """the lock vault-git (tools/vault-git) and memory-map take, <vault>/.git/vault-git.lock: held, no other git work of
    this vault copy runs (agents on a PC share one copy)"""
    import fcntl
    handle = open(os.path.join(vault, '.git', 'vault-git.lock'), 'w')
    began = time.time()
    while True:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle
        except BlockingIOError:
            if time.time() - began > LOCK_WAIT:
                handle.close()
                raise SystemExit(f'the vault lock was not had in {LOCK_WAIT} s: nothing changed')
            time.sleep(0.5)


def rev(vault, what='HEAD'):
    """a commit's full hash in the vault, '' when git does not name one"""
    found = vault_git(vault, 'rev-parse', '--verify', '-q', what)
    return found.stdout.strip() if found.returncode == 0 else ''


def ahead(vault):
    """this copy has commits its upstream lacks (one an earlier run left, one of anybody's)"""
    count = vault_git(vault, 'rev-list', '--count', '@{u}..HEAD')
    return count.returncode == 0 and count.stdout.strip() not in ('', '0')


def take_back(vault, paths, base, mine):
    """this run's commit MINE taken out of the copy after a refused push: HEAD back to BASE with --soft (what others
    staged stays staged) and the edited files as BASE has them, then checked. Git outside the lock (obsidian-git's backups, an
    agent's own git) may have committed after MINE: then nothing is taken back. Stops (SystemExit) saying what stays
    local whenever the copy is not as it was"""
    head = rev(vault)
    if head != mine:
        raise SystemExit(f'the push was refused and another commit ({head[:9]}) came after this one in this copy: not taken back. '
                         f'{mine[:9]} (the registry change) stays local, not pushed; the next dure vault save pushes both')
    for attempt in range(3):
        vault_git(vault, 'reset', '-q', '--soft', base)
        vault_git(vault, 'checkout', '-q', base, '--', *paths)
        if rev(vault) == base and vault_git(vault, 'diff', '--quiet', base, '--', *paths).returncode == 0 \
                and vault_git(vault, 'diff', '--cached', '--quiet', base, '--', *paths).returncode == 0:
            return
        time.sleep(1 + attempt)
    head = rev(vault)
    state = vault_git(vault, 'status', '--porcelain', '--', *paths).stdout.strip() or 'as in HEAD'
    raise SystemExit(f'the push was refused and this run\'s commit {mine[:9]} could not be taken back: HEAD is {head[:9]}'
                     f'{" (that commit, local only)" if head == mine else ""}, {", ".join(paths)}: {state}. Look before the next vault save')


def edit_registry(change, message, sender, vault=None, *, opening=False):
    """Pull, change and save under the vault lock. Only open can include a management part in the registry commit.
    A push refused (another PC pushed meanwhile) is first checked against origin (it may have gone in, its
    answer lost: then it is done); else this commit is taken back (take_back) and it goes again from the pull, up to
    REGISTRY_TRIES times: change runs on the registry as it is then, so two agents' rows both stay. A change that leaves
    the file as it is commits nothing, but pushes what this copy has ahead of origin (an earlier run's commit), as
    vault-git save does. change(lines) returns what to say"""
    vault = vault or vault_dir()
    me = sender or own_code() or 'dure'
    note = f'[{me}@{os.environ.get("DURE_PC_NAME") or os.environ.get("DURE_PC") or "pc"}] _dure: 명부 {message}'
    lock = vault_lock(vault)
    try:
        for attempt in range(REGISTRY_TRIES):
            path = registry_file(vault)
            if vault_git(vault, 'status', '--porcelain', '--', path).stdout.strip():
                raise SystemExit(f'{path} has changes not committed in the vault (its rules may be being edited): nothing changed. Call again in a few minutes')
            pulled = vault_git(vault, 'pull', '--rebase', '--autostash', '-q')
            if pulled.returncode != 0:
                if any(os.path.isdir(os.path.join(vault, '.git', name)) for name in ('rebase-merge', 'rebase-apply')):
                    vault_git(vault, 'rebase', '--abort')
                raise SystemExit(f'vault pull failed: nothing changed ({pulled.stdout.strip()[-200:]})')
            # pull로 지도가 바뀌었으면 새 명부에도 미저장 변경이 없는지 다시 확인한다.
            current = registry_file(vault)
            if current != path and vault_git(vault, 'status', '--porcelain', '--', current).stdout.strip():
                raise SystemExit(f'{current} has changes not committed in the vault: nothing changed')
            path = current
            with open(os.path.join(vault, path), encoding='utf-8') as f:
                before = f.read()
            lines = before.split('\n')
            files = {}
            said = change(lines, files) if opening else change(lines)
            after = '\n'.join(lines)
            if after != before:
                files[path] = after
            if not files:
                if ahead(vault) and vault_git(vault, 'push', '-q').returncode != 0:
                    raise SystemExit(f'{path} is as asked in this copy, but the copy has commits origin lacks and their push was refused: '
                                     'the board reads origin, so it does not show it yet')
                return said
            base = rev(vault)
            if opening:
                state = vault_git(vault, 'status', '--porcelain', '--', *files)
                if state.returncode or state.stdout.strip():
                    raise SystemExit(f'볼트의 변경 사항을 확인하고 저장한 뒤 다시 열어 주세요. 아무것도 바꾸지 않았습니다.\n{state.stdout.strip()}')
            written = []
            try:
                for name, text in files.items():
                    with open(os.path.join(vault, name), 'w', encoding='utf-8') as f:
                        written.append(name)
                        f.write(text)
            except OSError:
                if written:
                    vault_git(vault, 'checkout', '-q', base, '--', *written)
                raise
            committed = vault_git(vault, 'commit', '-q', '-m', note, '--', *files)
            mine = rev(vault)
            if committed.returncode != 0 or mine == base:
                vault_git(vault, 'checkout', '-q', base, '--', *files)
                raise SystemExit(f'commit failed: nothing changed ({committed.stdout.strip()[-200:]})')
            if vault_git(vault, 'push', '-q').returncode == 0:
                return said
            # a push that says it failed may have gone in all the same (its answer lost): done, not done twice
            vault_git(vault, 'fetch', '-q')
            if vault_git(vault, 'merge-base', '--is-ancestor', mine, '@{u}').returncode == 0:
                return said
            take_back(vault, files, base, mine)
            time.sleep(0.5 + attempt)
        raise SystemExit(f'the push was refused {REGISTRY_TRIES} times: nothing changed')
    finally:
        lock.close()


RESUME_COLUMN = '이어 받기'


def resume_text(key, cwd):
    """the registry's 이어 받기 cell: the conversation and the folder it starts in ("<id> · ~/example-vault")"""
    home = os.path.expanduser('~')
    shown = '~' + cwd[len(home):] if cwd == home or cwd.startswith(home + '/') else cwd
    if not re.match(r'^[0-9A-Za-z-]{8,64}$', key or ''):
        raise SystemExit(f'{key}: not a conversation id')
    if not shown or '|' in shown or '\n' in shown:
        raise SystemExit(f'{cwd}: not a folder the registry can hold')
    return f'{key} · {shown}'


def set_state(lines, code, state, resume):
    """CODE's row of the registry: its 상태 to STATE and its 이어 받기 to RESUME ('' empties it), nothing else. A table
    without the 이어 받기 column gets it at its end, in the header, the rule under it and every row. Done twice, the same"""
    head, cols, rows = table(lines, '에이전트')
    if RESUME_COLUMN not in cols:
        lines[head] = row_line(cols + [RESUME_COLUMN])
        lines[head + 1] = '|' + '|'.join([*cells(lines[head + 1]), '---']) + '|'
        for i in rows:
            lines[i] = row_line(cells(lines[i]) + [''])
        cols = cols + [RESUME_COLUMN]
    at = {name: cols.index(name) for name in ('코드', '상태', RESUME_COLUMN)}
    target = next((i for i in rows if cells(lines[i])[at['코드']].lower() == code.lower()), None)
    if target is None:
        raise SystemExit(f'{code}: no such code in the registry')
    row = cells(lines[target])
    row += [''] * (len(cols) - len(row))
    if row[at['상태']] == '그만둠':
        raise SystemExit(f'{code}: 그만둠 in the registry (not turned on or off)')
    row[at['상태']], row[at[RESUME_COLUMN]] = state, resume
    lines[target] = row_line(row)
    return row[at['코드']]


def refuse_print_run():
    """a `claude -p` run started inside an agent's window is not that agent (as notices_hook)"""
    if os.environ.get('CLAUDE_CODE_ENTRYPOINT') == 'sdk-cli':
        raise SystemExit('refused: a claude -p run is no agent (run it in the agent\'s own window)')


REST_FORMS = ('자기 창을 끌 때는 인자 없이 `dure agent rest`를 씁니다.\n'
              '다른 에이전트의 명부 줄만 고칠 때는 `dure agent rest CODE --session ID --cwd DIR`를 씁니다.')


def rest_registry_only(code, session, cwd, sender):
    """Fill in a resting agent's 이어 받기, or save its row for the board's 그냥 닫기."""
    resume = resume_text(session, cwd)
    done = edit_registry(lambda lines: set_state(lines, code, '쉼', resume), f'{code} 쉼', sender)
    print(f'명부: {done} 쉼, 이어 받기 {resume}')
    return 0


def agent_rest(code, session, cwd, sender):
    """쉼 in the registry. From the agent's own window: its conversation and folder from this PC's Ovis,
    the registry row, then Ovis told to close the window when this turn ends. The window by HERDR_PANE_ID; a Codex of
    the shared daemon runs its shell with none, only CODEX_THREAD_ID, the conversation Ovis knows: its pane
    from Ovis then; its code too, as Ovis reads it from the agent's names (a Codex's title is no "CODE: …"). Ovis is
    asked before the registry is touched: its refusal (the user cancelled the 끄기 while the agent was in its turn on it)
    is shown as Ovis words it, and nothing changes. With this window's code, --session and --cwd never override Ovis.
    For another code or outside a window, only the registry row changes, from --session and --cwd."""
    refuse_print_run()
    pane = os.environ.get('HERDR_PANE_ID') or ''
    thread = '' if pane else os.environ.get('CODEX_THREAD_ID') or ''
    valid_code = CODE.fullmatch(code or '')
    if code and not (pane or thread):
        if not valid_code or not session or not cwd:
            raise SystemExit('dure agent rest CODE --session ID --cwd DIR')
        return rest_registry_only(code, session, cwd, sender)
    refused = 'refused: dure agent rest runs in an agent\'s own window (dure agent rest CODE --session ID --cwd DIR from elsewhere)'
    if not (pane or thread) or not LOCAL_ENDPOINT:
        raise SystemExit(refused)
    ask = f'pane={quote(pane)}' if pane else f'key={quote(thread)}'
    status, reply = api('GET', f'agent-power?{ask}', endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    if status == 409 and ((reply or {}).get('error') or {}).get('msg', {}).get('code') == 'power.held_back':
        raise SystemExit(reply['error']['message'])
    if status != 200:
        raise SystemExit(f'this window\'s conversation was not found: {error_text(reply, status)}')
    pane = pane or reply.get('pane') or ''
    me = reply.get('code') or ''
    if not CODE.match(me) or not pane:
        raise SystemExit(f'{refused}: Ovis knows no registry code of this window ({me or "?"})')
    if code is not None and (not valid_code or code.lower() != me.lower()):
        if not valid_code or not session or not cwd:
            raise SystemExit(f'이 창의 코드는 {me}입니다.\n{REST_FORMS}')
        return rest_registry_only(code, session, cwd, sender or me)
    resume = resume_text(reply.get('key') or '', reply.get('cwd') or '')
    done = edit_registry(lambda lines: set_state(lines, me, '쉼', resume), f'{me} 쉼', sender or me)
    status, reply = api('POST', 'agent-power', {'action': 'rest', 'pane': pane}, endpoint=LOCAL_ENDPOINT, host=LOCAL_HOST, token=True)
    if status == 409 and ((reply or {}).get('error') or {}).get('msg', {}).get('code') == 'power.held_back':
        # the user cancelled the 끄기 while the row was being saved: the row back to 일함, 이어 받기 emptied (names untouched)
        try:
            edit_registry(lambda lines: set_state(lines, me, '일함', ''), f'{me} 일함 (끄기 취소)', sender or me)
        except SystemExit as error:
            raise SystemExit(f'{reply["error"]["message"]}\n(명부의 {done} 줄을 일함으로 되돌리지 못했다: {error}. 쉼으로 남았다)')
        raise SystemExit(reply['error']['message'])
    if status not in (200, 202):
        print(f'명부: {done} 쉼으로 고쳤지만 Ovis가 창 닫기를 받지 않았다: {error_text(reply, status)}', file=sys.stderr)
        return 1
    print(f'명부: {done} 쉼, 이어 받기 {resume}. 이 차례가 끝나면 이 창이 닫힌다')
    return 0


WAKE_NAMES_FAILED = 4  # agent_wake: the registry's row changed, only its names not applied (Ovis agent-power.ts reads it)


def agent_wake(code, sender):
    """일함 in the registry, its 이어 받기 emptied (the board's 켜기 runs it once the agent is up), then its names applied.
    Names that fail once the row is saved say so and end with WAKE_NAMES_FAILED, not as a registry that failed"""
    refuse_print_run()
    if not CODE.match(code or ''):
        raise SystemExit('dure agent wake CODE')
    done = edit_registry(lambda lines: set_state(lines, code, '일함', ''), f'{code} 일함', sender)
    print(f'명부: {done} 일함')
    try:
        applied = agent_apply([done], fetch=True)
    except NoAnswer as error:
        print(f'  {done:<7} Ovis does not answer ({ENDPOINT}): {error}')
        applied = 1
    if applied:
        print(f'이름 맞추기 실패 (명부는 고쳤다): dure agent apply {done} 로 다시 한다', file=sys.stderr)
        return WAKE_NAMES_FAILED
    return 0


def agent_rename(old, new, title, sender):
    if not CODE.match(new):
        raise SystemExit(f'{new}: not <symbol><number>[-<branch>]')

    def change(lines):
        _, symbol_cols, symbol_rows = table(lines, '기호')
        symbols = {cells(lines[i])[symbol_cols.index('기호')].lower() for i in symbol_rows}
        if re.match(r'^[A-Za-z]+', new).group(0).lower() not in symbols:
            raise SystemExit(f'{new}: its symbol is not in the 기호 table')
        _, cols, rows = table(lines, '에이전트')
        at = {name: cols.index(name) for name in ('코드', '표시 이름', '옛 이름')}
        taken = {}
        for i in rows:
            row = cells(lines[i])
            for name in [row[at['코드']], *[one.strip() for one in row[at['옛 이름']].split(',') if one.strip()]]:
                taken[name.lower()] = i
        target = next((i for i in rows if cells(lines[i])[at['코드']].lower() == old.lower()), None)
        if target is None:
            raise SystemExit(f'{old}: no such code in the registry')
        if new.lower() in taken and taken[new.lower()] != target:
            raise SystemExit(f'{new}: another agent has that name')
        row = cells(lines[target])
        olds = [one.strip() for one in row[at['옛 이름']].split(',') if one.strip()]
        if row[at['코드']].lower() not in (one.lower() for one in olds) and row[at['코드']].lower() != new.lower():
            olds.append(row[at['코드']])
        row[at['옛 이름']] = ', '.join(one for one in olds if one.lower() != new.lower())
        row[at['표시 이름']] = title if title else re.sub(rf'^{re.escape(row[at["코드"]])}(?=\b|:)', new, row[at['표시 이름']])
        row[at['코드']] = new
        lines[target] = row_line(row)
        return row

    row = edit_registry(change, f'{old} → {new}', sender)
    print(f'명부: {old} → {new} ("{row[3] if len(row) > 3 else ""}")')
    return agent_apply([new], fetch=True)


def require_department(dept):
    if not dept.strip():
        raise SystemExit('부서 이름을 --dept로 적어 주세요.')


def registry_add(lines, symbol, pc, kind, title, does, number, dept, opener=None, existing_code=None):
    """Under edit_registry's lock. Only an open by explicit code can use an identical, active row."""
    require_department(dept)
    if not re.fullmatch(r'[A-Za-z]+', symbol):
        raise SystemExit(f'{symbol}: a symbol is letters only')
    _, symbol_cols, symbol_rows = table(lines, '기호')
    folders = {cells(lines[i])[symbol_cols.index('기호')].lower(): cells(lines[i])[symbol_cols.index('폴더')]
               for i in symbol_rows}
    if symbol.lower() not in folders:
        raise SystemExit(f'{symbol}: not in the 기호 table (a new symbol and its folder go there first)')
    header, cols, rows = table(lines, '에이전트')
    column = '부서'
    if column not in cols:
        raise SystemExit('명부에 부서 칸이 없습니다.')
    entries = [dict(zip(cols, cells(lines[i]))) for i in rows]
    codes = [row['코드'] for row in entries]
    olds = {old.strip().lower() for row in entries for old in row['옛 이름'].split(',') if old.strip()}
    used = [int(m.group(1)) for code in codes if (m := re.match(rf'^{symbol}([0-9]+)', code, re.I))]
    code = existing_code or f'{symbol}{number if number is not None else max(used, default=-1) + 1}'
    values = {'코드': code, 'PC': pc, '종류': KINDS[kind],
              '표시 이름': title or code, '하는 일': does, '상태': '일함', '옛 이름': '', column: dept}
    if any(re.search(r'[|\x00-\x1f\x7f]', v) for v in values.values()):
        raise SystemExit('명부의 각 칸에는 | 없이 한 줄만 적어 주세요.')
    found = [row for row in entries if row['코드'].lower() == code.lower()]
    if existing_code and not found:
        raise SystemExit(f'{code}: 명부에 이미 있는 분기 코드만 다시 열 수 있습니다.')
    if code.lower() in olds or (found and not (opener and number is not None and len(found) == 1)):
        raise SystemExit(f'{code}: taken (numbers are not used twice)')
    if found:
        if any(found[0].get(key) != val for key, val in values.items() if key != '옛 이름') or found[0].get('이어 받기'):
            raise SystemExit(f'{code}의 명부 내용이나 상태가 다릅니다. 기존 줄을 확인해 주세요.')
    else:
        lines.insert((rows[-1] if rows else header + 1) + 1, row_line([values.get(name, '') for name in cols]))
    # Only the registry's owner receives the report. Use the locked snapshot even on a retry.
    librarians = []
    if opener:
        meta, _ = note_parts('\n'.join(lines))
        owner = duty_code(meta.get('owner'))
        for entry in entries:
            name = entry['코드']
            if (name.lower() == owner and owner not in (opener.lower(), code.lower()) and CODE.fullmatch(name)
                    and entry.get(column) == '사서' and entry.get('상태') == '일함'):
                librarians.append(name)
                break
    new_dept = bool(dept) and not any(row.get(column) == dept and re.match(rf'^{symbol}\d', row['코드'], re.I)
                                      for row in entries)
    return {'code': code, 'librarians': librarians, 'existing': bool(found),
            'workspace': folders[symbol.lower()].rstrip('/').split('/')[-1], 'newDept': new_dept}


def agent_add(symbol, pc, kind, title, does, number, sender, dept):
    require_department(dept)
    def change(lines):
        return registry_add(lines, symbol, pc, kind, title, does, number, dept)['code']

    code = edit_registry(change, f'{symbol} 더함', sender)
    print(f'명부에 {code}@{pc}를 더했다. Ovis에서 그 PC에 새 에이전트를 띄우고 herdr 이름을 {code.lower()}로, 제목을 "{title or code}"로 한다')
    print(f'이미 띄웠다면: dure agent apply {code}')
    return 0


def add_report_member(vault, path, code, files):
    """Keep the ordinary comma-separated owners used by the board, including on an explicit-code retry."""
    full = os.path.join(os.path.realpath(vault), path)
    if os.path.realpath(full) != full or vault_git(vault, 'ls-files', '--error-unmatch', '--', path).returncode:
        raise SystemExit(f'볼트에서 관리하는 파일인지 확인해 주세요. {path}')
    with open(full, encoding='utf-8', newline='') as f:
        text = f.read()
    task = next((t for t in duty_tasks(text) if not t['done'] and t['name'] == REPORT_TASK), None)
    if task is None or duty_code(code) in map(duty_code, task['owners']):
        return
    if 'owner_line' not in task:
        raise SystemExit(f'{path}의 {REPORT_TASK} 작업에 담당 줄을 적어 주세요.')
    lines = text.split('\n')
    i = task['owner_line']
    line = lines[i].rstrip()
    prefix = line + ', ' if task['owners'] else re.sub(r'([:：]).*$', r'\1 ', line, count=1)
    lines[i] = prefix + code + lines[i][len(line):]
    files[path] = '\n'.join(lines)


def open_row(args, vault):
    """The Hub runs this part of open once. Check the lead after each pull, on the same copy as the row."""
    target = re.fullmatch(r'([A-Za-z]+)(?:(0|[1-9][0-9]*)(-[a-z])?)?', args.target)
    lead = re.fullmatch(r'([A-Za-z]+)[0-9]+(?:-[a-z])?', args.sender)
    symbol_error = '팀장과 같은 기호나 그 기호의 코드를 적어 주세요.'
    if not target or not lead:
        raise SystemExit(symbol_error)
    symbol = target[1].upper()
    number = int(target[2]) if target[2] else None
    branch = f'{symbol}{number}{target[3]}' if target[3] else None

    def change(lines, files):
        management = {}
        leads, owned, _ = duties(vault, args.sender, management)
        leads = [item for item in leads if not args.project or (item[2] or '').casefold() == args.project.casefold()]
        if not leads and (contact := part_contact(owned, args.project)):
            raise SystemExit(f'팀원은 팀장이 엽니다. {contact}에게 요청하세요.')
        if lead[1].lower() != target[1].lower():
            raise SystemExit(symbol_error)
        if not leads:
            raise SystemExit(f'{args.sender}가 팀장인 열린 프로젝트가 없습니다.')
        if len(leads) > 1:
            raise SystemExit('맡은 프로젝트가 여럿입니다. --project로 프로젝트 코드를 적어 주세요.')
        path, name, project = leads[0]
        row = registry_add(lines, symbol, args.pc, args.kind, args.title, args.does, number, args.dept, opener=args.sender, existing_code=branch)
        # A newly opened teammate may already own an open part (e.g. an engine handoff).
        # Compute the launch policy while the same vault snapshot is locked.
        opened_leads, opened_parts, _ = duties(vault, row['code'])
        row['questionMember'] = not (opened_leads or opened_parts)
        handoff = getattr(args, 'handoff', None)
        if handoff:
            text = handoff_text(vault, path, handoff)
            if not row['existing'] or not transition_record(text, row['code'], args.kind, args.cwd):
                raise SystemExit('저장한 엔진 전환 기록과 명부 줄을 확인해 주세요.')
            row['kindChanged'] = True
        for part, (home, report, _) in management.items():
            if home == path and report:
                add_report_member(vault, part, row['code'], files)
        return dict(row, project=project or name or path)

    return edit_registry(change, f'{symbol} 열기', args.sender, vault=vault, opening=True)


def agent_open(args):
    require_max_approval(args)
    if args.registry_json:
        print(json.dumps(open_row(args, vault_dir()), ensure_ascii=False))
        return 0
    body = {key: value for key, value in vars(args).items() if key not in ('command', 'registry_json') and value}
    return started(*api('POST', 'agent-open', body))


def handoff_text(vault, project_page, path):
    """An existing tracked note under the team leader's project is the handoff, not a new agent's memory."""
    project = os.path.dirname(project_page)
    if (not path.startswith(project + '/') or not path.endswith('.md') or len(path) > 500
            or os.path.normpath(path) != path or re.search(r'[<>|`\\\x00-\x1f\x7f]', path)):
        raise SystemExit('그 프로젝트 안에 저장된 인계 글 경로를 적어 주세요.')
    full = os.path.join(os.path.realpath(vault), path)
    if (os.path.realpath(full) != full or not os.path.isfile(full)
            or vault_git(vault, 'ls-files', '--error-unmatch', '--', path).returncode
            or vault_git(vault, 'status', '--porcelain', '--', path).stdout.strip()):
        raise SystemExit(f'먼저 인계 글을 볼트에 저장해 주세요. {path}')
    with open(full, encoding='utf-8') as f:
        return f.read()


def transition_record(text, code, kind, cwd):
    """The last recorded transition for this code allows a retry, including a return to a previously used engine."""
    prefix = f'- {code} 엔진 전환 · '
    record = next((line for line in reversed(text.splitlines()) if line.startswith(prefix)), '')
    return bool(record and record.endswith(f' · 새 종류 {KINDS[kind]} · 시작 폴더 `{cwd}`'))


def change_kind_row(args, vault):
    require_max_approval(args)
    if not CODE.fullmatch(args.code) or not CODE.fullmatch(args.sender) or args.code.lower() == args.sender.lower():
        raise SystemExit('자기와 다른 팀원의 등록된 코드를 적어 주세요.')
    if (not args.cwd.startswith('/') or args.cwd == '/' or args.cwd.startswith('//') or os.path.normpath(args.cwd) != args.cwd
            or args.cwd.strip() != args.cwd or len(args.cwd) > 500 or re.search(r'[|`\x00-\x1f\x7f]', args.cwd)):
        raise SystemExit('기존 시작 폴더의 절대 경로를 적어 주세요.')
    if ((args.rc and args.kind != 'claude') or (args.model and not re.fullmatch(r'[\w][\w.:-]*(?:\[1m\])?', args.model, re.ASCII))
            or (args.effort and not re.fullmatch(r'[a-z]+', args.effort))):
        raise SystemExit('새 종류의 모델, effort, RC 인자를 확인해 주세요.')
    if args.kind == 'agy' and args.model and (not args.model.startswith('gemini-') or 'orchestrator' in args.model):
        raise SystemExit('agy는 Gemini 단독 모델을 씁니다.')
    symbol = re.match(r'^[A-Za-z]+', args.code).group(0).lower()
    if symbol != re.match(r'^[A-Za-z]+', args.sender).group(0).lower():
        raise SystemExit('팀장과 같은 기호의 코드를 적어 주세요.')

    def change(lines, files):
        leads, _, _ = duties(vault, args.sender)
        leads = [item for item in leads if not args.project or (item[2] or '').casefold() == args.project.casefold()]
        if len(leads) != 1:
            raise SystemExit('팀장인 열린 프로젝트 하나를 --project로 확인해 주세요.')
        project_page, _, project = leads[0]
        _, symbols, symbol_rows = table(lines, '기호')
        folders = {cells(lines[i])[symbols.index('기호')].lower(): cells(lines[i])[symbols.index('폴더')] for i in symbol_rows}
        if folders.get(symbol, '').rstrip('/') != os.path.dirname(project_page):
            raise SystemExit('명부 기호가 맡은 프로젝트의 인계 글을 선택해 주세요.')
        text = handoff_text(vault, project_page, args.handoff)
        _, cols, rows = table(lines, '에이전트')
        required = ('코드', 'PC', '종류', '표시 이름', '하는 일', '상태', '부서', RESUME_COLUMN)
        if any(key not in cols for key in required):
            raise SystemExit('명부의 종류, 상태와 이어 받기 칸을 확인해 주세요.')
        pos = cols.index('코드')
        matches = [index for index in rows if cells(lines[index])[pos].lower() == args.code.lower()]
        if len(matches) != 1:
            raise SystemExit(f'{args.code}: 명부에서 코드 하나를 찾지 못했습니다.')
        index = matches[0]
        row = dict(zip(cols, cells(lines[index])))
        code, pc, old_kind = row['코드'], row['PC'], row['종류']
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', pc):
            raise SystemExit('명부의 PC 이름을 확인해 주세요.')
        title, does, dept = row.get('표시 이름', ''), row.get('하는 일', ''), row.get('부서', '')
        if (not (title and does and dept) or title.startswith('-') or len(title.encode('utf-16-le')) > 120
                or any(len(value) > 500 or re.search(r'[<>|\x00-\x1f\x7f]', value) for value in (does, dept))
                or re.search(r'[|\x00-\x1f\x7f]', title)):
            raise SystemExit('표시 이름, 하는 일과 부서가 있는 명부 줄을 확인해 주세요.')
        # Ask the Hub before a registry change. A disconnected PC is not evidence that a window has closed.
        status, view = api('GET', 'registry', timeout=10)
        if status != 200 or view.get('registry', {}).get('readError') or not any(
                one.get('ok') and one.get('pc', '').casefold() == pc.casefold() for one in view.get('pcs', [])):
            raise SystemExit(f'{pc}의 창 목록을 확인하지 못했습니다. 명부는 그대로입니다.')
        live = [one for one in view.get('live', []) if code.casefold() in {
            str(one.get(key) or '').split('@')[0].casefold() for key in ('code', 'seen', 'herdrName')}]
        new_kind = KINDS[args.kind]
        already = (old_kind == new_kind and row['상태'] == '일함' and not row.get(RESUME_COLUMN)
                   and transition_record(text, code, args.kind, args.cwd))
        if already:
            if len(live) > 1 or any(one.get('duplicate') or one.get('kind', '').casefold() != args.kind
                                   or one.get('pc', '').casefold() != pc.casefold() for one in live):
                raise SystemExit('새 종류와 창이 일치하지 않습니다. 직접 확인해 주세요.')
        else:
            if old_kind == new_kind:
                raise SystemExit('같은 종류입니다. 저장한 엔진 전환 기록이 없습니다.')
            if live or row['상태'] != '쉼' or old_kind.casefold() not in KINDS:
                raise SystemExit('기존 창을 정상적으로 닫고 명부 상태를 쉼으로 맞춘 뒤 다시 불러 주세요.')
            old_resume = row.get(RESUME_COLUMN, '')
            previous = re.fullmatch(r'([0-9A-Za-z-]{8,64}) · (.+)', old_resume)
            if not previous:
                raise SystemExit('이전 대화 ID와 시작 폴더를 명부의 이어 받기 칸에 먼저 저장해 주세요.')
            old_cwd = previous[2]
            if old_cwd == '~' or old_cwd.startswith('~/'):
                note = os.path.join(vault, '_dure/personal/pcs', pc + '.md')
                try:
                    with open(note, encoding='utf-8') as f:
                        home = re.search(r'^home:[ \t]*([^#\n]+)', f.read(), re.M)
                    if home:
                        old_cwd = home[1].strip().strip('\'"').rstrip('/') + old_cwd[1:]
                except OSError:
                    pass
            if old_cwd != args.cwd:
                raise SystemExit(f'기존 시작 폴더와 다릅니다. 명부의 이어 받기 값을 확인해 주세요 ({previous[2]}).')
            headings = re.findall(r'^## (.+)$', text, re.M)
            title = '\n' if headings and headings[-1] == '엔진 전환 기록' else '\n## 엔진 전환 기록\n'
            files[args.handoff] = text + ('' if text.endswith('\n') else '\n') + title + (
                f'- {code} 엔진 전환 · 이전 종류 {old_kind} · 이전 대화 `{old_resume}`'
                f' · 새 종류 {new_kind} · 시작 폴더 `{args.cwd}`\n')
            row['종류'], row['상태'], row[RESUME_COLUMN] = new_kind, '일함', ''
            lines[index] = row_line([row.get(key, '') for key in cols])
        result = dict(target=code, sender=args.sender, pc=pc, kind=args.kind, title=row['표시 이름'],
                      does=row['하는 일'], dept=row['부서'], cwd=args.cwd, project=project,
                      handoff=args.handoff, model=args.model, effort=args.effort, rc=args.rc)
        if getattr(args, 'max_approved', False):
            result['max_approved'] = True
        return result

    return edit_registry(change, f'{args.code} 종류 전환', args.sender, vault=vault, opening=True)


def agent_change_kind(args):
    body = change_kind_row(args, vault_dir())
    print(f'명부 {body["target"]}: {KINDS[body["kind"]]} · 이전 대화는 {body["handoff"]}에 저장됨', flush=True)
    try:
        result = started(*api('POST', 'agent-open', {key: value for key, value in body.items() if value}))
    except NoAnswer:
        print('명부 저장은 끝났습니다. 창과 job을 확인한 뒤 같은 인자로 다시 불러 주세요.', file=sys.stderr)
        raise
    if result != 0:
        print('명부 저장은 끝났습니다. 창을 확인한 뒤 같은 인자로 다시 불러 주세요.', file=sys.stderr)
        return result
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    sub.add_parser('stopped')
    recover = sub.add_parser('recover')
    recover.add_argument('key')
    recover.add_argument('--workspace')
    recover.add_argument('--rc', choices=['keep', 'new', 'off'])
    recover.add_argument('--model')
    recover.add_argument('--effort')
    recover.add_argument('--bypass', action='store_true', default=None)
    recover.add_argument('--no-bypass', dest='bypass', action='store_false')
    restart = sub.add_parser('restart')
    restart.add_argument('pane')
    restart.add_argument('--rc', choices=['keep', 'new', 'off'])
    restart.add_argument('--wait-idle-min', type=int, default=0)
    restart.add_argument('--no-follow', action='store_true')
    job = sub.add_parser('job')
    job.add_argument('id')
    msg = sub.add_parser('msg')
    msg.add_argument('--from', dest='sender', required=True)
    modes = msg.add_mutually_exclusive_group()
    modes.add_argument('--re')
    modes.add_argument('--at', type=schedule_time, metavar='ISO8601', help='예약 시각 (시간대 포함, 한 번만)')
    modes.add_argument('--scheduled', action='store_true', help='내 예약과 전송 결과 보기')
    modes.add_argument('--cancel', metavar='ID', help='내 대기 중인 예약 취소')
    msg.add_argument('to', nargs='?')
    msg.add_argument('text', nargs='*')
    notify = sub.add_parser('notify')
    notify.add_argument('--from', dest='sender', required=True)
    notify.add_argument('--asked', action='store_true')
    notify.add_argument('text', nargs='+')
    msgs = sub.add_parser('msgs')
    msgs.add_argument('--limit', type=int, default=20)
    sub.add_parser('agents')
    sub.add_parser('usage')
    sub.add_parser('agent-list')
    apply = sub.add_parser('agent-apply')
    apply.add_argument('codes', nargs='*')
    rename = sub.add_parser('agent-rename')
    rename.add_argument('old')
    rename.add_argument('new')
    rename.add_argument('--title')
    rename.add_argument('--from', dest='sender')
    add = sub.add_parser('agent-add')
    add.add_argument('symbol')
    add.add_argument('--pc', required=True)
    add.add_argument('--kind', choices=['claude', 'codex', 'omp', 'agy'], required=True)
    add.add_argument('--title', default='')
    add.add_argument('--does', required=True)
    add.add_argument('--number', type=int)
    add.add_argument('--dept', required=True, help='부서 이름')
    add.add_argument('--from', dest='sender')
    opening = sub.add_parser('agent-open', prog='dure agent open',
                             description='프로젝트 팀장이 같은 기호의 팀원을 엽니다. '
                                         '모델과 effort는 일의 무게와 사용량(dure usage)을 보고 팀장이 고릅니다. '
                                         '명부를 맡은 사서가 일하고 있으면 진행 결과를 알립니다.',
                             epilog='중간에 멈추면 출력된 코드와 같은 인자로 다시 부르세요. 기호만 주면 새 번호를 붙입니다.')
    opening.add_argument('target', metavar='SYMBOL|CODE', help='기호 또는 코드 (예: X 또는 X9)')
    opening.add_argument('--from', dest='sender', required=True, help='프로젝트 첫 장의 팀장 코드(lead)')
    opening.add_argument('--project', help='프로젝트 코드 (맡은 프로젝트가 여럿이면 필수)')
    opening.add_argument('--pc', required=True, help='창을 열 PC')
    opening.add_argument('--kind', choices=['claude', 'codex', 'agy'], required=True)
    opening.add_argument('--does', required=True, help='하는 일 한 줄')
    opening.add_argument('--dept', required=True, help='부서 이름')
    opening.add_argument('--cwd', required=True, help='대상 PC의 시작 폴더 절대 경로 (없으면 만듭니다)')
    opening.add_argument('--title', default='', help='표시 이름 (60자까지, 기본은 코드)')
    opening.add_argument('--model', help='기본 모델은 Claude claude-opus-5-5[1m], Codex gpt-6.2-sol, agy gemini-4-neon-medium입니다.')
    opening.add_argument('--effort', help='기본값은 Claude·Codex xhigh, agy medium입니다.')
    opening.add_argument('--max-approved', action='store_true', help=MAX_APPROVAL_HELP)
    opening.add_argument('--rc', choices=['new', 'off'], help='Claude RC (기본은 new)')
    opening.add_argument('--why', help='사서에게 알릴 까닭 한 줄')
    opening.add_argument('--registry-json', action='store_true', help=argparse.SUPPRESS)
    opening.add_argument('--handoff', help=argparse.SUPPRESS)
    changing = sub.add_parser('agent-change-kind', prog='dure agent change-kind',
                              description='쉰 팀원의 종류를 바꾸고 같은 코드로 새 대화를 엽니다. 기존 대화 ID는 인계 글에 남깁니다.')
    changing.add_argument('code', metavar='CODE')
    changing.add_argument('--from', dest='sender', required=True, help='프로젝트 팀장 코드')
    changing.add_argument('--project', help='프로젝트 코드 (맡은 프로젝트가 여럿이면 필수)')
    changing.add_argument('--kind', choices=['claude', 'codex', 'agy'], required=True)
    changing.add_argument('--cwd', required=True, help='기존 시작 폴더의 절대 경로')
    changing.add_argument('--handoff', required=True, help='볼트에 저장한 프로젝트의 인계 글 경로')
    changing.add_argument('--model')
    changing.add_argument('--effort')
    changing.add_argument('--max-approved', action='store_true', help=MAX_APPROVAL_HELP)
    changing.add_argument('--rc', choices=['new', 'off'], help='Claude만 지정할 수 있습니다.')
    rest = sub.add_parser('agent-rest', prog='dure agent rest', formatter_class=argparse.RawDescriptionHelpFormatter,
                          description=REST_FORMS,
                          epilog='자기 코드를 주면 --session과 --cwd가 있어도 Ovis의 대화와 폴더를 쓰고 창을 닫습니다.\n'
                                 '창 밖에서는 CODE와 --session, --cwd를 모두 주면 명부만 고칩니다.')
    rest.add_argument('code', nargs='?', metavar='CODE')
    rest.add_argument('--session', metavar='ID')
    rest.add_argument('--cwd', metavar='DIR')
    rest.add_argument('--from', dest='sender')
    wake = sub.add_parser('agent-wake')
    wake.add_argument('code')
    wake.add_argument('--from', dest='sender')
    notices = sub.add_parser('notices')
    notices.add_argument('--for', dest='agent')
    shown = notices.add_mutually_exclusive_group()
    shown.add_argument('--all', action='store_true')
    shown.add_argument('--peek', action='store_true')
    notices.add_argument('--hook', action='store_true')
    sub.add_parser('claude-status', prog='dure org status')
    sub.add_parser('claude-follow', prog='dure org follow')
    for name, what in (('claude-use', 'org'), ('claude-add', 'folder'), ('claude-forget', 'org')):
        added = sub.add_parser(name, prog='dure org ' + name.split('-')[1])
        added.add_argument(what, help="Claude 조직 이름 또는 ID" if what == "org" else None)
        if name == 'claude-use':
            added.add_argument('--from', dest='asker')
    if sys.argv[1:2] == ['msg']:
        # Preserve options between TO and TEXT now that both positionals are optional for list/cancel.
        words = sys.argv[2:]
        separator = words.index('--') if '--' in words else len(words)
        args = msg.parse_intermixed_args(words[:separator])
        args.command = 'msg'
        literal = words[separator + 1:]
        if args.to is None and literal:
            args.to = literal.pop(0)
        args.text.extend(literal)
    else:
        args = parser.parse_args()

    if args.command == 'status':
        return show_status()
    if args.command == 'claude-status':
        return claude_status()
    if args.command == 'claude-follow':
        return claude_follow()
    if args.command == 'claude-use':
        return claude_use(args.org, args.asker)
    if args.command == 'claude-add':
        return claude_add(args.folder)
    if args.command == 'claude-forget':
        return claude_forget(args.org)
    if args.command == 'msg':
        if args.scheduled or args.cancel is not None:
            if args.to is not None:
                msg.error('--scheduled와 --cancel에는 받는 이와 본문을 적지 않습니다')
            return message_schedule(args)
        if args.to is None or not args.text:
            msg.error('받는 이와 본문을 적어 주세요')
        if args.at is not None:
            return message_schedule(args)
        return send_message(args)
    if args.command == 'msgs':
        return show_messages(args.limit)
    if args.command == 'notify':
        return send_notify(args)
    if args.command == 'agents':
        return show_agents()
    if args.command == 'usage':
        return show_usage()
    if args.command == 'agent-list':
        return agent_list()
    if args.command == 'agent-apply':
        return agent_apply(args.codes)
    if args.command == 'agent-rename':
        return agent_rename(args.old, args.new, args.title, args.sender)
    if args.command == 'agent-add':
        return agent_add(args.symbol, args.pc, args.kind, args.title, args.does, args.number, args.sender, args.dept)
    if args.command == 'agent-open':
        return agent_open(args)
    if args.command == 'agent-change-kind':
        return agent_change_kind(args)
    if args.command == 'agent-rest':
        return agent_rest(args.code, args.session, args.cwd, args.sender)
    if args.command == 'agent-wake':
        return agent_wake(args.code, args.sender)
    if args.command == 'notices':
        return show_notices(args)
    if args.command == 'stopped':
        status, body = api('GET', 'agents')
        if status != 200:
            print(f'agents: {body.get("error", {}).get("message", status)}', file=sys.stderr)
            return 1
        for agent in body['stopped']:
            where = f'tmux {agent["tmux"]}' if agent.get('tmux') else f'herdr {agent.get("workspace") or ""} {agent.get("paneId") or ""}'.strip()
            print(f'{agent["key"]}  {agent["kind"]}  {agent["name"]}  ({where}, cwd {agent["cwd"]})')
            print(f'    rc was on: {agent["rcWas"]}, ultracode: {agent["ultracode"]}, options it starts from: {json.dumps(agent.get("prefill"), ensure_ascii=False)}')
            if agent.get('startingPid'):
                print(f'    a process already opens this conversation: pid {agent["startingPid"]}')
            for reason in agent.get('review') or []:
                print(f'    needs options: {reason.get("text", reason) if isinstance(reason, dict) else reason}')
        if not body['stopped']:
            print('no stopped agents')
        return 0
    if args.command == 'recover':
        body = {'key': args.key}
        if args.workspace:
            body['workspace'] = args.workspace
        if args.rc:
            body['rc'] = args.rc
        if args.model or args.effort or args.bypass is not None:
            if not (args.model and args.effort and args.bypass is not None):
                print('refused: give --model, --effort and --bypass or --no-bypass together, or none of them', file=sys.stderr)
                return 2
            body['options'] = {'model': args.model, 'effort': args.effort, 'bypass': args.bypass}
        return started(*api('POST', 'recover', body))
    if args.command == 'restart':
        body = {'pane_id': args.pane}
        if args.rc:
            body['rc'] = args.rc
        if args.wait_idle_min:
            body['wait_idle_min'] = args.wait_idle_min
        status, reply = api('POST', 'restart', body)
        if args.no_follow and status == 202:
            print(f'job {reply["job"]} (not followed; `dure job {reply["job"]}` reads it)', flush=True)
            return 0
        return started(status, reply)
    return follow(args.id)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except NoAnswer as error:
        print(f'Ovis does not answer ({ENDPOINT}): {error}', file=sys.stderr)
        sys.exit(3)
