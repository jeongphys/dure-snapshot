#!/usr/bin/env python3
"""memory_map.py v1 — 이 서버의 Claude Code 세션 · 메모리 폴더 · 메모리 · 경로 관계를 볼트 노트로 만든다.

  python3 memory_map.py            # 노트 생성 (바뀐 파일만 쓴다, 커밋 안 함)
  python3 memory_map.py --dry-run  # 쓰지 않고 바뀔 목록만 출력
  python3 memory_map.py --commit   # 잠금 → 볼트가 깨끗할 때만 pull → 생성 → 바뀌면 커밋 · push (cron용)

메타데이터만 쓴다. 메모리 본문은 볼트에 옮기지 않고, 본문에서 [[링크]]와 경로만 뽑는다.
표준 라이브러리만 사용 (Python 3.7+). 설명: README.md
"""
import argparse
import datetime
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

VERSION = "1.5"
HOME = Path.home()
VAULT = None  # main이 find_vault()로 정한다(--help는 볼트 없이 된다)
CLAUDE_DIR = Path(os.environ.get("CLAUDE_CONFIG_DIR", str(HOME / ".claude"))).expanduser()
STATE_DIR = HOME / ".cache" / "dure" / "memory-map"     # 잠금, 세션 캐시
LOG_FILE = HOME / ".local" / "state" / "dure" / "logs" / "memory-map.log"
SERVER_FILE = HOME / ".config" / "dure" / "pc"  # 두레 PC 이름 파일(dure init)
GEN_ROOT = "_dure/gen"  # 생성 노트 자리 (볼트)

BAD_NAME = re.compile(r'[*"\\/<>:|?#^\[\]]')
WIKI = re.compile(r"\[\[([^\]|#\n]+)(?:[#|][^\]\n]*)?\]\]")
INDEX_LINK = re.compile(r"\]\(([^)\s]+\.md)\)")
PATH_CHARS = r"[^\s`'\"()\[\]<>,;|]*"
TILDE_RE = re.compile(r"(?<![\w.:/~-])~/" + PATH_CHARS)
ABS_RE = re.compile(r"(?<![\w.:/~-])/[A-Za-z0-9._-]+(?:/" + PATH_CHARS + ")?")
TICK_RE = re.compile(r"`([^`\s]+)`")
PLACEHOLDER = re.compile(r"[<>{}*?…]|\.\.\.|^\.\.$|YYYY|DD-NN")
DOMAIN = re.compile(r"^[\w-]+(\.[\w-]+)*\.(com|org|net|io|ai|kr|edu|gov|dev)$")


# ---------- 공통 ----------

def slugify(p):
    """Claude Code가 ~/.claude/projects/ 아래 폴더 이름을 만드는 방식."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(p))


def tilde(p):
    s, h = str(p), str(HOME)
    if s == h:
        return "~"
    return "~" + s[len(h):] if s.startswith(h + "/") else s


def redact(s):
    s = re.sub(r"(https?://)[^/\s@]+:[^/\s@]+@", r"\1***@", s)
    s = re.sub(r"\b(gh[pousr]_|github_pat_|sk-)[A-Za-z0-9_-]{16,}", r"\1***", s)
    s = re.sub(r"(?i)\b(token|password|passwd|secret|api[_-]?key)=\S+", r"\1=***", s)
    return s


def q(s):
    """YAML 값 (JSON 문자열은 YAML에서도 유효)."""
    return json.dumps(redact(str(s)), ensure_ascii=False)


def link(name):
    return "[[" + name + "]]"


def fm(pairs):
    """frontmatter. 값이 list면 YAML 목록, bool/int는 그대로, 나머지는 문자열."""
    out = ["---"]
    for k, v in pairs:
        if isinstance(v, list):
            if not v:
                out.append(k + ": []")
            else:
                out.append(k + ":")
                out += ["  - " + q(x) for x in v]
        elif isinstance(v, bool):
            out.append(k + ": " + ("true" if v else "false"))
        elif isinstance(v, int):
            out.append(k + ": " + str(v))
        else:
            out.append(k + ": " + q(v))
    out.append("---")
    return "\n".join(out) + "\n"


def find_vault():
    """볼트 자리: $VAULT → $DURE_VAULT(dure 명령이 넘긴다) → ~/.config/dure/vault(dure init과 install이 쓰는 경로 한 줄). 없으면 멈춘다."""
    path = os.environ.get("VAULT") or os.environ.get("DURE_VAULT")
    if not path:
        try:
            with open(os.path.expanduser("~/.config/dure/vault"), encoding="utf-8") as f:
                path = f.readline().strip()
        except OSError:
            path = ""
    path = os.path.expanduser(path) if path else ""
    if not path:
        sys.exit("볼트 자리를 모릅니다: $VAULT·$DURE_VAULT가 없고 ~/.config/dure/vault도 없습니다. dure init으로 적으세요.")
    if not os.path.isdir(path):
        sys.exit("볼트 자리 %s가 없습니다($VAULT·$DURE_VAULT나 ~/.config/dure/vault). dure init으로 고치세요." % path)
    return path


def read_server():
    try:
        name = SERVER_FILE.read_text().strip()
    except OSError:
        name = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        sys.exit("PC 이름이 없습니다: %s 에 이 PC 이름을 한 줄로 적어 주세요(dure init)." % SERVER_FILE)
    return name


class Names:
    """노트 이름 → 원래 키. 이름이 겹치면 ~2, ~3을 붙인다 (정렬 순서대로라 실행마다 같다)."""

    def __init__(self, server):
        self.server, self.used = server, {}

    def make(self, base, key):
        base = BAD_NAME.sub("-", base).strip() or "unnamed"
        if len(base) > 120:
            base = base[:120]
        name, n = base + "@" + self.server, 2
        while name in self.used and self.used[name] != key:
            name, n = "%s~%d@%s" % (base, n, self.server), n + 1
        self.used[name] = key
        return name


# ---------- 수집 ----------

def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def auto_memory_dir(cwd):
    """autoMemoryDirectory 설정 (local > user). projectSettings 값은 Claude Code가 무시한다."""
    for f in (Path(cwd) / ".claude" / "settings.local.json", CLAUDE_DIR / "settings.json"):
        try:
            v = json.loads(f.read_text()).get("autoMemoryDirectory")
        except (OSError, ValueError, AttributeError):
            v = None
        if v:
            return Path(os.path.expanduser(v))
    return None


def memory_dir_for(cwd):
    custom = auto_memory_dir(cwd)
    if custom:
        return custom
    cand = CLAUDE_DIR / "projects" / slugify(cwd) / "memory"
    if not cand.exists():
        try:
            top = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True).stdout.strip()
        except OSError:
            top = ""
        alt = CLAUDE_DIR / "projects" / slugify(top) / "memory" if top else None
        if alt and alt.exists():
            return alt
    return cand


def collect_sessions():
    sessions = []
    for f in sorted((CLAUDE_DIR / "sessions").glob("*.json")):
        try:
            d = json.loads(f.read_text())
            pid = int(d["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if not alive(pid):
            continue
        tmux = d.get("tmux") or ""
        # 이름: 세션 이름의 ":" 앞부분 → 없으면 tmux 세션 이름 → 없으면 pid (herdr 창의 세션에는 tmux 필드가 없다)
        agent = (d.get("name") or "").split(":")[0].strip() or (tmux.split(":")[0] if tmux else "") or "pid%d" % pid
        sessions.append({
            "pid": pid, "agent": agent, "title": d.get("name") or "",
            "cwd": d.get("cwd") or "", "sid": d.get("sessionId") or "",
            "version": d.get("version") or "", "tmux": bool(tmux),
        })
    sessions.sort(key=lambda s: (s["agent"].lower(), s["pid"]))
    return sessions


def decode_slug(slug):
    """폴더 이름(-home-user-project)을 실제 디렉터리로 되돌린다. 못 찾으면 None."""
    def walk(d, rest):
        try:
            entries = sorted(e for e in os.listdir(d) if os.path.isdir(os.path.join(d, e)))
        except OSError:
            return None
        for e in entries:
            s = "-" + slugify(e)
            if rest == s:
                return os.path.join(d, e)
            if rest.startswith(s + "-"):
                hit = walk(os.path.join(d, e), rest[len(s):])
                if hit:
                    return hit
        return None
    return walk("/", slug)


def parse_memory(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    meta, body = {}, text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            head, body = text[3:end], text[end + 4:]
            for line in head.splitlines():
                m = re.match(r"^\s*([A-Za-z_][\w-]*):\s*(.*)$", line)
                if not m or not m.group(2).strip():
                    continue
                k, v = m.group(1), m.group(2).strip()
                if v.startswith('"'):
                    try:
                        v = json.loads(v)
                    except ValueError:
                        v = v.strip('"')
                elif v.startswith("'") and v.endswith("'"):
                    v = v[1:-1]
                meta.setdefault(k, v)
    return meta, body


# ---------- 경로 ----------

def clean_path(raw):
    raw = raw.rstrip(".,:;!)")
    keep = []
    for part in raw.split("/"):
        if PLACEHOLDER.search(part):
            break
        keep.append(part)
    return "/".join(keep).rstrip("/")


class Resolver:
    """상대 경로를 찾는다: ① 기준 폴더에 바로 붙여 보기 ② 기준 폴더 아래 3단계까지 첫 폴더 이름으로 찾기."""

    def __init__(self):
        self.index = {}

    def dirs(self, root):
        root = str(root)
        if root not in self.index:
            idx, stack = {}, [(root, 0)]
            while stack:
                d, depth = stack.pop()
                if depth >= 3:
                    continue
                try:
                    it = list(os.scandir(d))
                except OSError:
                    continue
                for e in it:
                    if e.name.startswith(".") or not e.is_dir(follow_symlinks=False):
                        continue
                    idx.setdefault(e.name, []).append(e.path)
                    stack.append((e.path, depth + 1))
            self.index[root] = idx
        return self.index[root]

    def resolve(self, rel, bases, search_roots):
        for b in bases:
            p = os.path.join(str(b), rel)
            if os.path.exists(p):
                return os.path.normpath(p), "direct"
        first, hits = rel.split("/")[0], []
        for root in search_roots:
            for d in self.dirs(root).get(first, []):
                p = os.path.join(os.path.dirname(d), rel)
                if os.path.exists(p):
                    hits.append(os.path.normpath(p))
        if hits:
            return sorted(set(hits), key=lambda x: (len(x), x))[0], "search"
        return None, "none"


def extract_paths(body, project_dir, resolver):
    """→ [(key, display, exists, kind, match)]"""
    found = {}
    absolute = []
    for raw in TILDE_RE.findall(body) + ABS_RE.findall(body):
        p = clean_path(raw)
        if not p:
            continue
        if p.startswith("/"):
            top = p.split("/")[1]
            if not os.path.isdir("/" + top):
                continue
        full = os.path.normpath(os.path.expanduser(p))
        absolute.append(full)
        found[full] = (full, tilde(full), os.path.exists(full), "absolute", "direct")
    # 기준 폴더: 시작 폴더 → 같은 메모리에 적힌 절대 경로와 그 상위 폴더(홈 아래) → 볼트 → 홈
    mentioned = set()
    for a in absolute:
        d = a if os.path.isdir(a) else os.path.dirname(a)
        if os.path.isdir(d):
            mentioned.add(d)
        d = os.path.dirname(d)
        while d.startswith(str(HOME) + "/") and os.path.isdir(d):
            mentioned.add(d)
            d = os.path.dirname(d)
    bases = ([project_dir] if project_dir else []) + sorted(mentioned, key=lambda x: (-len(x), x)) + [str(VAULT), str(HOME)]
    roots = ([project_dir] if project_dir and project_dir != str(HOME) else []) + [str(VAULT)]
    for tok in TICK_RE.findall(body):
        if "/" not in tok or tok.startswith(("~", "/", "-", "http")) or "://" in tok or "=" in tok:
            continue
        rel = clean_path(tok)
        if not rel:
            continue
        first = rel.split("/")[0]
        if DOMAIN.match(first) or first in (".", ".."):
            continue
        hit, match = resolver.resolve(rel, bases, roots)
        if hit:
            found[hit] = (hit, tilde(hit), True, "relative", match)
            continue
        # 찾지 못한 상대 경로는 경로처럼 생긴 것만 남긴다 (끝이 / · 확장자 · 2단계 이상)
        looks = tok.endswith("/") or rel.count("/") >= 2 or re.search(r"\.[A-Za-z0-9]{1,5}$", rel)
        if looks:
            found["rel:" + rel] = ("rel:" + rel, rel, False, "relative", "none")
    return sorted(found.values())


# ---------- 생성 ----------

def build(server):
    names = Names(server)
    resolver = Resolver()
    out_rel = "%s/%s/memory-map" % (GEN_ROOT, server)
    notes = {}

    # 세션
    sessions = collect_sessions()
    cache_file = STATE_DIR / "session-agents.json"
    try:
        sid_agent = json.loads(cache_file.read_text())
    except (OSError, ValueError):
        sid_agent = {}
    for s in sessions:
        if s["sid"]:
            sid_agent[s["sid"]] = s["agent"]
        s["mem"] = str(memory_dir_for(s["cwd"]))
        s["note"] = names.make(s["agent"], "session:%d" % s["pid"])
    live_agent_note = {}
    for s in sessions:
        live_agent_note.setdefault(s["agent"], s["note"])

    # 메모리 폴더
    folders = {}
    for d in sorted((CLAUDE_DIR / "projects").glob("*/memory")):
        if d.is_dir():
            folders[str(d)] = None
    for s in sessions:
        folders.setdefault(s["mem"], None)
    home_slug = slugify(HOME)
    folder_info = {}
    for d in sorted(folders):
        dp = Path(d)
        slug = dp.parent.name if dp.parent.parent == CLAUDE_DIR / "projects" else ""
        if slug == home_slug:
            short = "home"
        elif slug.startswith(home_slug + "-"):
            short = slug[len(home_slug) + 1:]
        elif slug:
            short = slug.lstrip("-")
        else:
            short = tilde(d).replace("/", "-")
        cwds = sorted({s["cwd"] for s in sessions if s["mem"] == d})
        project_dir = cwds[0] if cwds else (decode_slug(slug) if slug else None)
        folder_info[d] = {
            "note": names.make("mem-" + short, "folder:" + d), "path": dp, "exists": dp.is_dir(),
            "project_dir": project_dir, "sessions": [s["note"] for s in sessions if s["mem"] == d],
            "memories": [],
        }

    # 메모리
    memories = []
    for d, fi in folder_info.items():
        if not fi["exists"]:
            continue
        for f in sorted(fi["path"].glob("*.md")):
            if f.name == "MEMORY.md":
                continue
            meta, body = parse_memory(f)
            m = {
                "file": f, "folder": d, "meta": meta, "body": body,
                "name": meta.get("name") or f.stem,
                "note": names.make(f.stem, "memory:" + str(f)),
            }
            memories.append(m)
            fi["memories"].append(m)
        idx = fi["path"] / "MEMORY.md"
        listed = set()
        if idx.exists():
            listed = {os.path.basename(x) for x in INDEX_LINK.findall(idx.read_text(encoding="utf-8", errors="replace"))}
        fi["has_index"] = idx.exists()
        files = {m["file"].name for m in fi["memories"]}
        fi["index_missing"] = sorted(files - listed) if idx.exists() else sorted(files)
        fi["index_dangling"] = sorted(listed - files)

    def norm(x):
        return x.strip().lower().replace("_", "-")

    # 링크 대상 찾기: name → 파일 이름 → 종류 접두어(feedback_ 등)를 뗀 파일 이름
    by_key = {}
    for m in memories:
        stem = m["file"].stem
        bare = re.sub(r"^(feedback|project|reference|user)[_-]", "", stem)
        for k in (m["name"], stem, bare):
            by_key.setdefault((m["folder"], k), m)
            by_key.setdefault((None, norm(k)), m)
    vault_md = {}
    for p in sorted(VAULT.rglob("*.md")):
        rel = p.relative_to(VAULT)
        if rel.parts[0] in (".git", ".obsidian", ".trash") or str(rel).startswith("_dure/gen/"):
            continue
        vault_md.setdefault(p.stem, str(rel.with_suffix("")))

    # 경로
    paths = {}
    for m in memories:
        fi = folder_info[m["folder"]]
        m["links"], m["vault_links"], m["broken"] = [], [], []
        for target in sorted(set(t.strip() for t in WIKI.findall(m["body"]))):
            hit = by_key.get((m["folder"], target)) or by_key.get((None, norm(target)))
            if hit:
                if hit is not m:
                    m["links"].append(hit["note"])
            elif target in vault_md:
                m["vault_links"].append(vault_md[target])
            else:
                m["broken"].append(target)
        m["paths"] = []
        for key, display, exists, kind, match in extract_paths(m["body"], fi["project_dir"], resolver):
            if key not in paths:
                base = display if not key.startswith("rel:") else "rel-" + display
                paths[key] = {"display": display, "exists": exists, "kind": kind, "match": match,
                              "note": None, "base": base.replace("/", "-"), "refs": []}
            paths[key]["refs"].append(m["note"])
            m["paths"].append(key)
    for key in sorted(paths, key=lambda k: paths[k]["base"]):
        paths[key]["note"] = names.make(paths[key]["base"], "path:" + key)

    # 세션 노트
    for s in sessions:
        fi = folder_info[s["mem"]]
        notes["sessions/%s.md" % s["note"]] = fm([
            ("type", "session"), ("generated_by", "memory-map"), ("server", server),
            ("agent", s["agent"]), ("title", s["title"]), ("cwd", tilde(s["cwd"])),
            ("memory_folder", link(fi["note"])), ("session", s["sid"][:8]),
            ("cc_version", s["version"]),
        ]) + "# %s\n\n시작 폴더 `%s` → 메모리 폴더 %s\n" % (s["note"], tilde(s["cwd"]), link(fi["note"]))

    # 메모리 폴더 노트
    for d, fi in folder_info.items():
        warn = len(fi.get("index_missing", [])) + len(fi.get("index_dangling", []))
        body = ["# %s" % fi["note"], "", "`%s`" % tilde(d), ""]
        if fi["sessions"]:
            body.append("읽는 세션: " + ", ".join(link(n) for n in fi["sessions"]))
        else:
            body.append("읽는 세션: 지금 실행 중인 세션 없음")
        body.append("")
        for m in fi["memories"]:
            body.append("- " + link(m["note"]))
        notes["folders/%s.md" % fi["note"]] = fm([
            ("type", "memory-folder"), ("generated_by", "memory-map"), ("server", server),
            ("path", tilde(d)), ("exists", fi["exists"]),
            ("project_dir", tilde(fi["project_dir"]) if fi["project_dir"] else "unknown"),
            ("memories", len(fi["memories"])), ("sessions", [link(n) for n in fi["sessions"]]),
            ("has_index", fi.get("has_index", False)),
            ("index_missing", fi.get("index_missing", [])), ("index_dangling", fi.get("index_dangling", [])),
            ("warnings", warn),
        ]) + "\n".join(body) + "\n"

    # 메모리 노트
    unknown_authors = []
    for m in memories:
        meta, fi = m["meta"], folder_info[m["folder"]]
        sid = meta.get("originSessionId", "")
        agent = sid_agent.get(sid)
        if agent and agent in live_agent_note:
            author = link(live_agent_note[agent])
        elif agent:
            author = "%s@%s (지난 세션)" % (agent, server)
        else:
            author = "unknown (%s)" % (sid[:8] if sid else "기록 없음")
            unknown_authors.append(m["note"])
        missing = sum(1 for k in m["paths"] if not paths[k]["exists"])
        in_index = m["file"].name not in fi["index_missing"]
        warn = len(m["broken"]) + missing + (0 if in_index else 1)
        mod = datetime.date.fromtimestamp(m["file"].stat().st_mtime).isoformat()
        notes["memory/%s.md" % m["note"]] = fm([
            ("type", "memory"), ("generated_by", "memory-map"), ("server", server),
            ("name", m["name"]), ("description", meta.get("description", "")),
            ("memory_type", meta.get("type", "")), ("folder", link(fi["note"])),
            ("file", tilde(m["file"])), ("written_by", author), ("modified", mod),
            ("links_to", [link(n) for n in sorted(set(m["links"]))]),
            ("vault_notes", [link(n) for n in sorted(set(m["vault_links"]))]),
            ("broken_links", m["broken"]),
            ("paths", [link(paths[k]["note"]) for k in sorted(set(m["paths"]), key=lambda k: paths[k]["note"])]),
            ("paths_missing", missing), ("in_index", in_index), ("warnings", warn),
            ("tags", ["memory-map/warning"] if warn else []),
        ]) + "# %s\n\n폴더 %s · 본문은 서버 파일 `%s`에서 본다.\n" % (m["note"], link(fi["note"]), tilde(m["file"]))

    # 경로 노트
    for key, p in paths.items():
        vault_note = ""
        if p["exists"] and not key.startswith("rel:") and key.startswith(str(VAULT) + "/") and key.endswith(".md"):
            vault_note = link(str(Path(key).relative_to(VAULT).with_suffix("")))
        state = "있음" if p["exists"] else ("찾지 못함 (상대 경로)" if key.startswith("rel:") else "없음")
        notes["paths/%s.md" % p["note"]] = fm([
            ("type", "path"), ("generated_by", "memory-map"), ("server", server),
            ("path", p["display"]), ("exists", p["exists"]), ("kind", p["kind"]), ("match", p["match"]),
            ("vault_note", vault_note), ("referenced_by", [link(n) for n in sorted(set(p["refs"]))]),
            ("tags", [] if p["exists"] else ["memory-map/missing"]),
        ]) + "# %s\n\n`%s` — %s\n" % (p["note"], p["display"], state)

    # 진입 노트
    n_missing = [k for k, p in paths.items() if not p["exists"] and not k.startswith("rel:")]
    n_unres = [k for k, p in paths.items() if not p["exists"] and k.startswith("rel:")]
    broken = [(m["note"], t) for m in memories for t in m["broken"]]
    index_issues = [(fi["note"], f, "MEMORY.md에 없음") for fi in folder_info.values() for f in fi.get("index_missing", []) if fi.get("has_index")]
    index_issues += [(fi["note"], f, "목록에만 있고 파일 없음") for fi in folder_info.values() for f in fi.get("index_dangling", [])]

    L = ["---", "type: memory-map", "generated_by: memory-map", "server: " + server, "---",
         "# 메모리 지도 — %s" % server, "",
         "> 생성 노트. 볼트 도구 memory-map(`memory_map.py`)이 덮어쓰므로 손으로 고치지 않는다. 기준 자료가 아니다 (사실은 서버에서 직접 조회). 마지막으로 바뀐 시각: %s" % link("status@" + server),
         "", "## 요약", "",
         "| 세션 | 메모리 폴더 | 메모리 | 경로 | 없는 경로 | 찾지 못한 상대 경로 | 깨진 링크 | MEMORY.md 불일치 |",
         "|---|---|---|---|---|---|---|---|",
         "| %d | %d | %d | %d | %d | %d | %d | %d |" % (len(sessions), len(folder_info), len(memories), len(paths),
                                                      len(n_missing), len(n_unres), len(broken), len(index_issues)),
         "", "## 세션 → 메모리 폴더", "", "```mermaid", "graph LR"]
    fid = {d: "f%d" % i for i, d in enumerate(folder_info)}
    for d, fi in folder_info.items():
        L.append('  %s["%s<br>메모리 %d"]' % (fid[d], fi["note"], len(fi["memories"])))
    for i, s in enumerate(sessions):
        L.append('  s%d["%s"] --> %s' % (i, s["note"], fid[s["mem"]]))
    L += ["```", "", "## 경고", ""]
    L.append("### 없는 경로 (%d)" % len(n_missing))
    for k in sorted(n_missing, key=lambda k: paths[k]["display"]):
        L.append("- %s ← %s" % (link(paths[k]["note"]), ", ".join(link(n) for n in sorted(set(paths[k]["refs"])))))
    L += ["", "### 찾지 못한 상대 경로 (%d)" % len(n_unres),
          "기준 폴더(시작 폴더, 같은 메모리에 적힌 폴더, 볼트, 홈)에서 찾지 못한 것. 옛 경로이거나 문맥상 다른 폴더 기준일 수 있다."]
    for k in sorted(n_unres, key=lambda k: paths[k]["display"]):
        L.append("- %s ← %s" % (link(paths[k]["note"]), ", ".join(link(n) for n in sorted(set(paths[k]["refs"])))))
    L += ["", "### 깨진 링크 (%d)" % len(broken)]
    for n, t in broken:
        L.append("- %s → `%s`" % (link(n), t))
    L += ["", "### MEMORY.md 목록 불일치 (%d)" % len(index_issues)]
    for n, f, why in index_issues:
        L.append("- %s: `%s` %s" % (link(n), f, why))
    L += ["", "### 작성 세션 불명 (%d, 참고)" % len(unknown_authors),
          "메모리를 처음 만든 세션이 지금 실행 중이 아니고 이 서버의 기록에도 없다."]
    for n in unknown_authors:
        L.append("- " + link(n))
    L += ["", "## 목록", "", "![[%s/memory-map@%s.base]]" % (out_rel, server), "",
          "## 보는 법",
          "- 그래프 뷰: 필터에 `path:%s` → 세션 → 메모리 폴더 → 메모리 → 경로가 선으로 보인다." % out_rel,
          "- 메모리 하나를 열고 로컬 그래프를 보면 그 메모리 주변만 보인다.", ""]
    notes["00-memory-map.md"] = "\n".join(L)

    notes["memory-map@%s.base" % server] = BASE_TEMPLATE.replace("{OUT}", out_rel)

    summary = {"sessions": len(sessions), "folders": len(folder_info), "memories": len(memories),
               "paths": len(paths), "missing": len(n_missing), "unresolved": len(n_unres),
               "broken": len(broken), "index": len(index_issues), "unknown_authors": len(unknown_authors)}
    return notes, summary, sid_agent, cache_file


BASE_TEMPLATE = """filters:
  and:
    - file.inFolder("{OUT}")
views:
  - type: table
    name: 메모리
    filters:
      and:
        - 'note.type == "memory"'
    order:
      - file.name
      - note.memory_type
      - note.written_by
      - note.modified
      - note.warnings
      - note.folder
      - note.description
    sort:
      - property: note.folder
        direction: ASC
  - type: table
    name: 경고
    filters:
      or:
        - 'note.warnings > 0'
        - 'note.exists == false'
    order:
      - file.name
      - note.type
      - note.warnings
      - note.exists
      - note.referenced_by
  - type: table
    name: 경로
    filters:
      and:
        - 'note.type == "path"'
    order:
      - note.path
      - note.exists
      - note.kind
      - note.match
      - note.vault_note
      - note.referenced_by
    sort:
      - property: note.exists
        direction: ASC
  - type: table
    name: 세션
    filters:
      and:
        - 'note.type == "session"'
    order:
      - file.name
      - note.title
      - note.cwd
      - note.memory_folder
      - note.cc_version
"""


# ---------- 쓰기 · 커밋 ----------

def diff(out_dir, notes):
    existing = {}
    if out_dir.exists():
        for p in out_dir.rglob("*"):
            if p.is_file():
                existing[str(p.relative_to(out_dir))] = p
    existing.pop("status@" + out_dir.parent.name + ".md", None)
    added = sorted(k for k in notes if k not in existing)
    changed = sorted(k for k in notes if k in existing and existing[k].read_text(encoding="utf-8") != notes[k])
    removed = sorted(k for k in existing if k not in notes)
    return added, changed, removed


def apply(out_dir, notes, added, changed, removed, server, summary):
    for k in added + changed:
        p = out_dir / k
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(notes[k], encoding="utf-8")
    for k in removed:
        (out_dir / k).unlink()
    for sub in ("sessions", "folders", "memory", "paths"):
        d = out_dir / sub
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()
    now = datetime.datetime.now().astimezone().isoformat(timespec="minutes")
    (out_dir / ("status@%s.md" % server)).write_text(fm([
        ("type", "memory-map-status"), ("generated_by", "memory-map"), ("server", server),
        ("last_changed", now), ("script_version", VERSION),
    ]) + "# status@%s\n\n마지막으로 바뀐 시각 %s. 이번 변경: 추가 %d · 수정 %d · 삭제 %d.\n\n%s\n" % (
        server, now, len(added), len(changed), len(removed),
        " · ".join("%s %d" % (k, v) for k, v in summary.items())), encoding="utf-8")


def git(*args):
    return subprocess.run(["git", "-C", str(VAULT)] + list(args), capture_output=True, text=True)


def log(msg):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    line = "%s %s" % (datetime.datetime.now().astimezone().isoformat(timespec="seconds"), msg)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")
    print(line)


def main():
    ap = argparse.ArgumentParser(description="볼트 메모리 지도 생성")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--dry-run", action="store_true", help="쓰지 않고 바뀔 목록만 출력")
    g.add_argument("--commit", action="store_true", help="pull → 생성 → 바뀌면 커밋 · push")
    args = ap.parse_args()

    global VAULT
    VAULT = Path(find_vault())
    server = read_server()
    out_rel = "%s/%s/memory-map" % (GEN_ROOT, server)
    out_dir = VAULT / out_rel
    STATE_DIR.mkdir(parents=True, exist_ok=True)

    lock = open(STATE_DIR / "memory-map.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("skip: 이미 실행 중")
        return 0

    if args.commit:
        # 볼트 git은 vault-git과 같은 잠금 아래에서 쓴다(같은 사본의 dure vault save와 겹치지 않게). 끝날 때까지 쥔다.
        vlock = open(VAULT / ".git" / "vault-git.lock", "w")
        t0 = time.time()
        while True:
            try:
                fcntl.flock(vlock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.time() - t0 > 180:
                    log("skip: vault-git 잠금을 180초 안에 얻지 못함")
                    return 0
                time.sleep(0.5)
        if git("status", "--porcelain", "--untracked-files=no", "--", ".", ":(exclude)" + out_rel).stdout.strip():
            log("skip: 볼트에 커밋 안 된 변경이 있음")
            return 0
        # 이 스크립트의 폴더에 남은 미커밋 변경(수동 실행 등)은 되돌린다. 아래에서 다시 만든다.
        git("reset", "-q", "--", out_rel)
        git("checkout", "-q", "--", out_rel)
        r = git("pull", "--rebase", "-q")
        if r.returncode != 0:
            if (VAULT / ".git" / "rebase-merge").exists() or (VAULT / ".git" / "rebase-apply").exists():
                git("rebase", "--abort")
            log("error: git pull --rebase 실패 — 사용자에게 보고 필요: " + r.stderr.strip().replace("\n", " ")[:300])
            return 1

    notes, summary, sid_agent, cache_file = build(server)
    if not args.dry_run:
        cache_file.write_text(json.dumps(sid_agent, indent=1, sort_keys=True))
    added, changed, removed = diff(out_dir, notes)

    if args.dry_run:
        print("요약:", json.dumps(summary, ensure_ascii=False))
        print("추가 %d · 수정 %d · 삭제 %d" % (len(added), len(changed), len(removed)))
        for tag, lst in (("+", added), ("~", changed), ("-", removed)):
            for k in lst:
                print(" ", tag, k)
        return 0

    if added or changed or removed:
        apply(out_dir, notes, added, changed, removed, server, summary)
    if not args.commit:
        log("write: 추가 %d · 수정 %d · 삭제 %d (커밋 안 함)" % (len(added), len(changed), len(removed)))
        return 0

    if added or changed or removed:
        git("add", "-A", "--", out_rel)
        msg = "[memory-map@%s] %s: 메모리 지도 갱신 (추가 %d · 수정 %d · 삭제 %d)" % (
            server, GEN_ROOT, len(added), len(changed), len(removed))
        r = git("commit", "-q", "-m", msg)
        if r.returncode != 0:
            log("error: commit 실패: " + r.stderr.strip()[:300])
            return 1
    ahead = git("rev-list", "--count", "@{u}..HEAD").stdout.strip()
    if ahead and ahead != "0":
        r = git("push", "-q")
        if r.returncode != 0:
            log("error: push 실패 (다음 회차에 다시 시도): " + r.stderr.strip().replace("\n", " ")[:300])
            return 1
    log("ok: 추가 %d · 수정 %d · 삭제 %d" % (len(added), len(changed), len(removed)) if (added or changed or removed) else "ok: 변경 없음")
    return 0


if __name__ == "__main__":
    sys.exit(main())
