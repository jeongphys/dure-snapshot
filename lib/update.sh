#!/bin/bash
# update.sh - put one dure revision on this PC, or restart or roll back its Ovis. `dure here …` runs it; lib/deploy
# runs it on every PC of a hub.
#
# A dure revision is the whole of what runs: these scripts (this clone's checkout) and the Ovis release that its
# versions.env names (OVIS_REV, a commit on the Ovis repo's branch dure).
#   ~/.local/opt/dure/dure         this clone: its checkout (branch main) is the dure revision that runs
#   ~/.local/opt/dure/ovis         the Ovis clone releases are made from. Its checkout follows origin/dure, so that a PC
#                                  that fetches from this one finds the revision
#   ~/.local/opt/dure/ovis-<rev>   one release worktree per Ovis revision (the running one and the previous one stay)
#   ~/.local/opt/dure/current      the release that runs; ~/.local/state/dure/previous names the dure revision and the
#                                  release before, which a rollback goes back to together
#
# Usage
#   update.sh deploy <rev> [--force] [--no-switch]
#       fetch this clone's origin: <rev> must be on origin/main. Its OVIS_REV must be on the Ovis clone's origin/dure;
#       that release is made when missing (bun install + build) and tested on a throwaway socket with <rev>'s own
#       scripts. Then this clone moves to <rev> and current to the release, and Ovis restarts (when either changed
#       what it runs) and is checked; both go back on failure. Then <rev>'s install.sh --apply keeps the rest of
#       this PC as <rev> says. A <rev> that runs already: its checks and install.sh --apply. Refuses while a restart
#       or recovery job runs here (--force: anyway). --no-switch stops after the test.
#   update.sh rollback       back to the previous dure revision and release, restart, check, install.sh --apply
#   update.sh restart        restart the running Ovis (the tmux loop, or launchd on a Mac, starts it again)
set -euo pipefail
umask 077
# shellcheck disable=SC1091
. "${DURE_HOME:-$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd -P)}/lib/env.sh"
REPO="$DURE_OVIS_REPO"
CUR="$DURE_CURRENT"
PREVIOUS="$DURE_STATE/previous"   # DURE_REV= and RELEASE= of what ran before the last switch
RUN="$DURE_RUN"
STATE="$DURE_STATE"
TOKEN_FILE="$DURE_OVIS_TOKEN"
URL="http://$DURE_WEB_HOST"
export PATH="$NODE_DIR/bin:$BUN_DIR:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
export BUN_INSTALL_CACHE_DIR="$BUN_CACHE" DO_NOT_TRACK=1 HERDR_WEB_TELEMETRY=0
G() { git -C "$REPO" "$@"; }        # the Ovis clone
D() { git -C "$DURE_HOME" "$@"; }   # this clone
die() { echo "error: $*" >&2; exit 1; }
# where a path leads, or nothing when it is not there. A Mac's readlink -f gives nothing for a missing path where GNU's
# still gives the path, so on a Mac's first deploy (no current, no release yet) "" = "" passed for "runs already" and
# the build was passed by: two places are the same only when both are there
canon() { [ -e "$1" ] || [ -L "$1" ] || return 0; readlink -f "$1" 2>/dev/null || printf '%s' "$1"; }
same_place() { local a b; a=$(canon "$1"); b=$(canon "$2"); [ -n "$a" ] && [ "$a" = "$b" ]; }

restart() {   # 1 when Ovis did not come back in 40 s (the caller goes back, or says so)
  local old; old=$(ovis_pid || true)
  [ -n "$old" ] && kill "$old"
  for _ in $(seq 1 40); do sleep 1; local new; new=$(ovis_pid || true); [ -n "$new" ] && [ "$new" != "$old" ] && { echo "Ovis restarted (pid $new) from $(readlink -f "$CUR")"; return 0; }; done
  echo "Ovis did not come back in 40 s; see $DURE_LOGS/ovis.log"; return 1
}

api_checks() {   # $1 = socket. The token goes in a 0600 header file, never on curl's argv (other users can read argv)
  local s=$1 hdr fail=0; hdr=$(mktemp "$RUN/.auth-header.XXXXXX")
  printf 'Authorization: Bearer %s\n' "$(cat "$TOKEN_FILE")" > "$hdr"
  code() { curl -s -o /dev/null -w '%{http_code}' --max-time 10 --unix-socket "$s" "$@"; }
  chk() { local want=$1 got=$2 what=$3; if [ "$got" = "$want" ]; then echo "  ok   $what ($got)"; else echo "  FAIL $what (got $got, want $want)"; fail=1; fi; }
  chk 200 "$(code $URL/api/health)" "health"
  chk 401 "$(code $URL/api/session)" "session without token"
  chk 200 "$(code -H @"$hdr" $URL/api/session)" "session with token"
  chk 200 "$(code -H @"$hdr" $URL/api/machines)" "machines (local PC list)"
  chk 403 "$(code -H @"$hdr" -H 'Content-Type: application/json' -X POST -d '{}' $URL/api/machines/setup)" "remote PC setup refused"
  chk 600 "$(file_mode "$s")" "socket mode"
  rm -f "$hdr"
  return $fail
}

live_checks() {   # the running Ovis: the API checks on a socket host; on a tailscale host, its health as this PC asks it
  if [ "$DURE_LISTEN" != tailscale ]; then api_checks "$RUN/web.sock"; return; fi
  local got; got=$(ovis_get /api/health -s -o /dev/null -w '%{http_code}' --max-time 10)
  if [ "$got" = 200 ]; then echo "  ok   health ($got)"; else echo "  FAIL health (got $got, want 200)"; return 1; fi
}

tree_pids() {   # $1 = a pid: it and every process under it, one per line
  ps -A -o pid= -o ppid= 2>/dev/null | awk -v root="$1" '{ parent[$1] = $2 }
    END { print root; for (p in parent) { q = p; n = 0; while (q != "" && q > 1 && n++ < 64) { if (q == root && p != root) { print p; break } q = parent[q] } } }'
}
new_listeners_of() {   # $1 = the test server's pid, $2 = the listeners before it: the new ones it or a child holds, "; " after each
  local pids line p
  pids=" $(tree_pids "$1" | tr '\n' ' ') "
  comm -13 <(printf '%s\n' "$2" | sort) <(tcp_listeners | sort) | while IFS= read -r line; do
    p=$(printf '%s' "$line" | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2)
    case "$pids" in *" $p "*) [ -n "$p" ] && printf '%s; ' "$line" ;; esac
  done
}

sha_of() { [ -f "$1" ] || return 0; if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

# the Rust PTY host (upstream Ovis 0.5.13 and on: it attaches herdr's terminals, which Ovis only mirrors without one):
# the release's own script fetches it and checks it against the release's manifest, and it is kept only with the
# sha256 <rev>'s versions.env pins for this platform. The ACP keeper and the launcher the script brings too are not
# 두레's: they go. A revision that pins none (before 0.5.13) gets none
pty_host() {   # $1 = release dir, $2 = the dure revision
  local dir="$1" want host="$1/bin/ovis-pty-sidecar"
  want=$(D show "$2:versions.env" | sed -n "s/^OVIS_PTY_HOST_SHA256_${DURE_OS}_${DURE_ARCH}=\([0-9a-f]\{64\}\).*/\1/p" | head -1)
  [ -n "$want" ] || return 0
  if [ "$(sha_of "$host")" != "$want" ]; then
    (cd "$dir" && nice -n 19 bun scripts/pty-sidecar.ts install --strict >/dev/null 2>&1) || { echo "the Rust PTY host could not be fetched into $dir" >&2; return 1; }
    rm -f "$dir/bin/ovis-acp-keeper" "$dir/bin/ovis-acp-keeper.json" "$dir/bin/ovis-launcher" "$dir/bin/ovis-launcher.json"
  fi
  if [ "$(sha_of "$host")" != "$want" ]; then
    rm -f "$host" "$host.json"; echo "the Rust PTY host fetched into $dir is not the one versions.env pins" >&2; return 1
  fi
  # it runs when it answers with its usage; it exits non-zero then, which pipefail would take for the whole check
  local said
  said=$("$host" 2>&1 || true)
  case "$said" in *'pty-sidecar: usage:'*) ;; *) echo "the Rust PTY host in $dir does not run on this PC" >&2; return 1 ;; esac
}

test_release() {   # $1 = release dir, $2 = the dure clone whose scripts start it: on a throwaway socket and state dir,
  # with the API checks
  local dir=$1 home=$2 tsock="$RUN/web-test.sock" tstate before rc=0 pid
  mkdir -p "$STATE" && chmod 700 "$STATE"
  tstate=$(mktemp -d "$STATE/test-state.XXXX")
  before=$(tcp_listeners)
  DURE_HOME="$home" DURE_RELEASE_DIR="$dir" DURE_SOCK="$tsock" DURE_OVIS_STATE_DIR="$tstate" DURE_PASTE_DIR="$tstate/paste" \
    "$home/lib/ovis.sh" > "$tstate/server.log" 2>&1 &
  pid=$!
  for _ in $(seq 1 30); do [ -S "$tsock" ] && break; sleep 1; done
  api_checks "$tsock" || rc=1
  # only what the test server or a process under it opened: this user's other programs open and close their own
  # listeners meanwhile (a MacBook's apps failed the 11-13 deploy so)
  local opened; opened=$(new_listeners_of "$pid" "$before")
  if [ -z "$opened" ]; then echo "  ok   no new TCP listener"; else echo "  FAIL new TCP listener: $opened"; rc=1; fi
  [ $rc = 0 ] || tail -5 "$tstate/server.log" | sed 's/^/  log: /'
  # children first: once bun is gone they would belong to another parent and pkill -P would miss them
  pkill -P "$pid" 2>/dev/null || true; kill "$pid" 2>/dev/null
  # Ovis waits about 2 s for its PTY sidecars before it ends (server/index.ts shutdown): its state dir goes after it
  for _ in $(seq 1 10); do case "$(ps -o stat= -p "$pid" 2>/dev/null)" in ""|Z*) break ;; esac; sleep 1; done
  kill -9 "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true
  rm -f "$tsock"; rm -rf "$tstate"
  return $rc
}

running_jobs() {   # restart and recovery jobs running in this PC's Ovis: a restart of Ovis would end them
  local hdr out
  if [ "$DURE_LISTEN" = tailscale ]; then out=$(ovis_get /api/workspace/dure/agents -s --max-time 30 || true)
  else
    hdr=$(mktemp "$RUN/.auth-header.XXXXXX"); printf 'Authorization: Bearer %s\n' "$(cat "$TOKEN_FILE")" > "$hdr"
    out=$(curl -s --max-time 30 -H @"$hdr" --unix-socket "$RUN/web.sock" "$URL/api/workspace/dure/agents" || true); rm -f "$hdr"
  fi
  printf '%s' "$out" | "$DURE_PYTHON" -I -c 'import json, sys
try: print(sum(1 for job in json.load(sys.stdin).get("jobs", []) if job.get("state") == "running"))
except Exception: print(0)'
}

# the files whose change makes a running Ovis start again: how it is started and the values it is started with
LAUNCHER=(lib/ovis.sh lib/env.sh versions.env)   # and this PC's values: install.sh restarts Ovis when they change

follow_ovis_clone() {   # the Ovis clone's checkout follows origin/dure: a PC that fetches from this one finds it there
  if G merge-base --is-ancestor HEAD origin/dure 2>/dev/null && [ -z "$(G status --porcelain --untracked-files=no)" ]; then
    G merge -q --ff-only origin/dure
  else echo "note: the Ovis clone's checkout ($(G rev-parse --short=7 HEAD)) did not follow origin/dure (not a fast-forward, or local changes)"; fi
}

switch_to() {   # $1 = dure revision, $2 = release dir: this clone and current move there; Ovis restarts when what it runs
  # changed; on failed checks both go back to what ran before
  local rev=$1 dir=$2 old_rev old_dir
  old_rev=$(D rev-parse HEAD); old_dir=$(readlink "$CUR" 2>/dev/null || true)
  mkdir -p "$DURE_STATE"
  printf 'DURE_REV=%s\nRELEASE=%s\n' "$old_rev" "$old_dir" > "$PREVIOUS"
  D checkout -q -B main "$rev"
  ln -sfn "$dir" "$CUR"
  if ! same_place "$dir" "$old_dir" || ! D diff --quiet "$old_rev" "$rev" -- "${LAUNCHER[@]}"; then
    { restart && live_checks; } || { echo "checks failed, going back to $(git -C "$DURE_HOME" rev-parse --short=7 "$old_rev") and $old_dir"; back "$old_rev" "$old_dir"; return 1; }
  else echo "Ovis keeps running: neither its release nor how it is started changed"; fi
}

back() {   # $1 = dure revision, $2 = release dir: go back to them and restart
  D checkout -q -B main "$1"
  [ -n "$2" ] && ln -sfn "$2" "$CUR"
  restart && live_checks
}

apply_install() {   # what install.sh keeps follows the revision as the scripts do: the places, start at
  # boot, the shell rc block, the agents' blocks and hooks, the skill links. Run once the revision runs and passed its
  # checks. What install cannot do is reported (`dure install` and the PC 상태 tab show it again), never undone. The
  # PC's name and vault come to it from its own lib/env.sh, not from this one (env.sh keeps a value it is given)
  local out
  out=$(env -u DURE_PC -u DURE_VAULT "$DURE_HOME/install.sh" --apply 2>&1) || true
  printf '%s\n' "$out" | { grep -vE '^(ok |$)' || true; } | sed 's/^/  install: /'
}

prune_releases() {   # keep the running release and the previous one; other release worktrees go
  local keep_cur keep_prev dir
  keep_cur=$(readlink -f "$CUR"); keep_prev=$(readlink -f "$( (. "$PREVIOUS" 2>/dev/null; echo "${RELEASE:-/nonexistent}") )" 2>/dev/null || true)
  for dir in "$RELEASES/$RELEASE_PREFIX"*; do
    [ -d "$dir" ] || continue
    [ "$(readlink -f "$dir")" = "$keep_cur" ] || [ "$(readlink -f "$dir")" = "$keep_prev" ] && continue
    G worktree remove --force "$dir" && echo "removed old release $dir"
  done
  G worktree prune
}

cmd=${1:-help}; shift || true
case "$cmd" in
  rollback)
    [ -f "$PREVIOUS" ] || die "no previous dure revision recorded ($PREVIOUS)"
    # shellcheck disable=SC1090
    DURE_REV=""; RELEASE=""; . "$PREVIOUS"
    [ -n "$DURE_REV" ] && D cat-file -e "$DURE_REV^{commit}" 2>/dev/null || die "the previous dure revision $DURE_REV is gone"
    [ -z "$RELEASE" ] || [ -d "$RELEASE" ] || die "the previous release $RELEASE is gone"
    if [ "$(D rev-parse HEAD)" = "$DURE_REV" ] && same_place "$CUR" "$RELEASE"; then
      echo "already on the previous revision"
      if [ -f "$DURE_HOME/lib/core-copy" ]; then
        "$DURE_PYTHON" -I "$DURE_HOME/lib/core-copy" "$DURE_HOME" "$DURE_VAULT" apply \
          || echo "경고 · 본체 사본을 갱신하지 못했습니다. 되돌리기는 계속합니다." >&2
      fi
      exit 0
    fi
    before_rollback=$(D rev-parse HEAD)
    back "$DURE_REV" "$RELEASE"
    apply_install
    # Earlier releases already ship the documents, but their installer predates the copy step.
    if [ ! -f "$DURE_HOME/lib/core-copy" ] && [ -d "$DURE_HOME/core/rules" ]; then
      D show "$before_rollback:lib/core-copy" | "$DURE_PYTHON" -I - "$DURE_HOME" "$DURE_VAULT" apply \
        || echo "경고 · 본체 사본을 갱신하지 못했습니다. 되돌리기는 계속합니다." >&2
    fi
    ;;
  restart) restart ;;
  deploy)
    rev=${1:-}; [ -n "$rev" ] || die "deploy needs a dure revision (a commit on origin/main)"
    force=""; noswitch=""
    for opt in "${@:2}"; do case "$opt" in --force) force=1 ;; --no-switch) noswitch=1 ;; *) die "unknown option $opt" ;; esac; done
    [ -z "$(D status --porcelain --untracked-files=no)" ] || die "this clone ($DURE_HOME) has local changes: a deploy moves its checkout"
    D fetch -q origin
    sha=$(D rev-parse -q --verify "$rev^{commit}") || die "unknown dure revision $rev (not in this clone after fetching origin)"
    D merge-base --is-ancestor "$sha" origin/main || die "$rev is not on origin/main: deploy only what was merged"
    ovis=$(D show "$sha:versions.env" | sed -n 's/^OVIS_REV=\([0-9a-f]\{7,40\}\).*/\1/p' | head -1)
    [ -n "$ovis" ] || die "$rev's versions.env names no OVIS_REV"
    G fetch -q origin
    follow_ovis_clone
    osha=$(G rev-parse -q --verify "$ovis^{commit}") || die "unknown Ovis revision $ovis (not in the Ovis clone after fetching origin)"
    G merge-base --is-ancestor "$osha" origin/dure || die "Ovis $ovis is not on origin/dure"
    short=$(D rev-parse --short=7 "$sha"); oshort=$(G rev-parse --short=7 "$osha"); dir="$RELEASES/$RELEASE_PREFIX$oshort"
    if [ -z "$noswitch" ] && [ "$(D rev-parse HEAD)" = "$sha" ] && same_place "$CUR" "$dir"; then
      echo "dure $short (Ovis $oshort) runs already"; rc=0; live_checks || rc=$?; apply_install; exit $rc
    fi
    if [ -z "$noswitch" ] && [ -z "$force" ]; then
      jobs=$(running_jobs)
      [ "$jobs" = 0 ] || die "$jobs restart/recovery job(s) running in this PC's Ovis; a restart would end them (wait, or --force)"
    fi
    if [ ! -d "$dir/dist" ]; then
      [ -e "$dir" ] || G worktree add -q --detach "$dir" "$osha"
      (cd "$dir" && nice -n 19 bun install --frozen-lockfile >/dev/null && nice -n 19 bun run build >/dev/null) || die "build failed in $dir"
      echo "built Ovis $oshort in $dir"
    fi
    pty_host "$dir" "$sha" || die "no Rust PTY host for Ovis $oshort in $dir"
    # the test runs <rev>'s scripts: a throwaway worktree of this clone at <rev>
    trial=$(mktemp -d "$DURE_STATE/trial.XXXX"); rmdir "$trial"
    D worktree add -q --detach "$trial" "$sha"
    rc=0; test_release "$dir" "$trial" || rc=1
    D worktree remove --force "$trial"; D worktree prune
    [ $rc = 0 ] || die "test failed for dure $short (Ovis $oshort); still running $(D rev-parse --short=7 HEAD) and $(readlink -f "$CUR")"
    [ -z "$noswitch" ] || { echo "dure $short (Ovis $oshort) built and tested; not switched (--no-switch)"; exit 0; }
    switch_to "$sha" "$dir" || exit 1
    echo "deployed dure $short (Ovis $oshort) on $DURE_PC"
    apply_install
    prune_releases
    ;;
  *) sed -n '2,24p' "$0"; exit 1 ;;
esac
