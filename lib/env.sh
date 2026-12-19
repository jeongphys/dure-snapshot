# env.sh - sourced by every dure script: this PC's name, its values, where things live, portable helpers.
# PC name: ~/.config/dure/pc (dure init writes it on the first PC, dure pc add on the others), never the hostname (a
# server cloned from another keeps that one's). Values: versions.env (every PC) + this PC's values.env, which
# `dure install` writes from the vault's _dure/personal/pcs/<name>.md.
# DURE_HOME is this clone (~/.local/opt/dure/dure), the folder above this file unless the caller names one; zsh has no
# BASH_SOURCE
if [ -z "${DURE_HOME:-}" ]; then
  if [ -n "${BASH_SOURCE[0]:-}" ]; then DURE_HOME="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
  else DURE_HOME="$HOME/.local/opt/dure/dure"; fi
fi
DURE_PC="${DURE_PC:-$(cat "$HOME/.config/dure/pc" 2>/dev/null || true)}"
[ -n "$DURE_PC" ] || { echo "dure: no PC name in ~/.config/dure/pc (the first PC: dure init; another: dure pc add from a PC that runs 두레)" >&2; return 1 2>/dev/null || exit 1; }
# the vault: where ~/.config/dure/vault says (dure init writes it on the first PC, dure pc add on the others). The PC's
# values are read from it, so it is not one of them. No file: no vault (what needs it says so)
DURE_VAULT="${DURE_VAULT:-${VAULT:-$(cat "$HOME/.config/dure/vault" 2>/dev/null || true)}}"

# Places: what 두레 keeps on a PC is under a name with dure in it.
#   ~/.local/opt/dure/    dure (this clone), ovis (the Ovis clone releases are made from), ovis-<rev> (releases),
#                         current (the one that runs), node-v<ver>-<platform>, bun-<ver> (parts). herdr stays a file
#                         at ~/.local/bin/herdr: a Mac's Drive permission (TCC) is the program's path
#   ~/.config/dure/       pc (this PC's name), vault (where its vault is; dure init writes both),
#                         secrets/pcs/<name>.token (attached PCs' tokens, a hub's)
#   ~/.local/state/dure/  ovis (Ovis's own state folder: token, settings, message log, agent records), logs,
#                         previous (the dure revision and release before, for a rollback), values.env (this PC's
#                         values, made by install.sh from the vault)
#   ~/.cache/dure/        bun (build cache), paste (Ovis's pasted files), notices (the notice hook's)
#   ~/.local/run/dure/    web.sock, hub.sock, the up lock
#   start at boot         crontab lines ending "# dure" (Ovis in tmux -L dure, session ovis), or LaunchAgents local.dure.*
DURE_OPT="$HOME/.local/opt/dure"
DURE_CONFIG="$HOME/.config/dure"
DURE_STATE="$HOME/.local/state/dure"
DURE_CACHE="$HOME/.cache/dure"
DURE_RUN="$HOME/.local/run/dure"
DURE_LOGS="$DURE_STATE/logs"
DURE_OVIS_REPO="$DURE_OPT/ovis"
DURE_CURRENT="$DURE_OPT/current"
DURE_OVIS_STATE="$DURE_STATE/ovis"
DURE_OVIS_TOKEN="$DURE_OVIS_STATE/token"
DURE_PC_TOKENS="$DURE_CONFIG/secrets/pcs"           # tokens of attached PCs, <name>.token (0600)
RELEASES="$DURE_OPT" RELEASE_PREFIX=ovis-          # release worktrees <RELEASES>/<RELEASE_PREFIX><rev>
BUN_CACHE="$DURE_CACHE/bun" PASTE_DIR="$DURE_CACHE/paste"
LAUNCHD_HUBUP=local.dure.hub-up LAUNCHD_SERVER=local.dure.ovis LAUNCHD_TUNNEL=local.dure.tunnel-
TMUX_SOCKET=${DURE_TMUX_SOCKET:-dure} TMUX_SESSION=ovis   # DURE_TMUX_SOCKET: a test's own tmux server
DURE_VALUES="${DURE_VALUES_FILE:-$DURE_STATE/values.env}"   # DURE_VALUES_FILE: install.sh's new values in --diff
# install.sh reads the places first: it makes this PC's values from the vault
[ -z "${DURE_ENV_PLACES_ONLY:-}" ] || return 0

# only this PC's values say how it serves Ovis and what it attaches: never a value inherited from whoever runs this
unset DURE_LISTEN DURE_PORT DURE_TAILSCALE_OWNER DURE_ATTACH_PCS DURE_COMPUTE_PCS DURE_TCP_LOOPBACK_OK DURE_SLURM_BIN \
  DURE_VAULT_MAP DURE_MEMORY_MAP_AT DURE_APP_NAME DURE_SLEEPING_PCS DURE_SLEEPS DURE_DRIVE DURE_SYNC DURE_DATA DURE_OMP DURE_AGY
# source, not .: this file is also sourced into interactive shells, and a user's shell may alias . to cd
# shellcheck disable=SC1091
source "$DURE_HOME/versions.env"
if [ -f "$DURE_VALUES" ]; then
  # shellcheck disable=SC1090
  source "$DURE_VALUES"
else
  echo "dure: no values for $DURE_PC: dure install --apply makes them from the vault's _dure/personal/pcs/$DURE_PC.md" >&2
  return 1 2>/dev/null || exit 1
fi
# hub and member PCs run herdr and Ovis; a compute PC runs nothing of 두레's. (Before move step 7 every PC with Ovis
# said hub; the hub was the one with attached PCs.)
case "${DURE_ROLE:-}" in hub|member) DURE_RUNS_OVIS=1 ;; *) DURE_RUNS_OVIS=0 ;; esac
DURE_APP_NAME="${DURE_APP_NAME:-$DURE_PC}"
case "$DURE_OS-$DURE_ARCH" in
  linux-x86_64) NODE_PLATFORM=linux-x64 ;; linux-aarch64) NODE_PLATFORM=linux-arm64 ;;
  macos-aarch64) NODE_PLATFORM=darwin-arm64 ;; macos-x86_64) NODE_PLATFORM=darwin-x64 ;;
  *) NODE_PLATFORM=unknown ;;
esac
NODE_DIR="$DURE_OPT/node-v$NODE_VERSION-$NODE_PLATFORM"
BUN_DIR="$DURE_OPT/bun-$BUN_VERSION"
HERDR_BIN="$HOME/.local/bin/herdr"
HERDR_SESSION_SOCK="$HOME/.config/herdr/sessions/$HERDR_SESSION/herdr.sock"
DURE_LISTEN="${DURE_LISTEN:-unix}"                  # unix | tailscale (ovis.sh)
DURE_PORT="${DURE_PORT:-7317}"                      # tailscale mode: Ovis on 127.0.0.1:$DURE_PORT
# the Host these scripts give Ovis on its socket or port: any *.localhost name passes its check (server/access.ts).
# Use this PC's own name rather than a fixed host
DURE_WEB_HOST="$DURE_PC.localhost:$DURE_PORT"
DURE_ATTACH_PCS="${DURE_ATTACH_PCS:-}"              # hub: "name|local port|that PC's Ovis socket" ...
export DURE_HOME DURE_PC DURE_ROLE DURE_OS HERDR_SESSION DURE_WEB_HOST DURE_VAULT DURE_VAULT_MAP

# portable helpers (GNU on Linux, BSD on macOS). ss and lsof sit in /usr/sbin on some hosts,
# which cron's and launchd's PATH may leave out.
SS=$(command -v ss 2>/dev/null || { [ -x /usr/sbin/ss ] && echo /usr/sbin/ss; } || true)
LSOF=$(command -v lsof 2>/dev/null || { [ -x /usr/sbin/lsof ] && echo /usr/sbin/lsof; } || true)
file_mode() { stat -c %a "$1" 2>/dev/null || stat -f %Lp "$1"; }
tcp_listeners() {   # one line per TCP listener of this user: the address, then the process with pid=N
  # none at all is an empty list, not a failure (grep and lsof exit 1 when they find nothing)
  if [ -n "$SS" ]; then "$SS" -ltnpH 2>/dev/null | { grep users: || true; } | awk '{print $4, $6}' | sort
  elif [ -n "$LSOF" ]; then { "$LSOF" -nP -a -u "$(id -u)" -iTCP -sTCP:LISTEN 2>/dev/null || true; } | awk 'NR>1 {print $9, "pid=" $2 "(" $1 ")"}' | sort -u
  else echo "dure: neither ss nor lsof found" >&2; return 1; fi
}
pid_words() {       # a pid's command line as one line of words: /proc on Linux, else ps (empty when unread)
  if [ -r "/proc/$1/cmdline" ]; then tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null; return 0; fi
  ps -ww -o args= -p "$1" 2>/dev/null || true
}
pid_exe() {         # the program file a pid runs: /proc on Linux, else lsof's first txt entry
  # (macOS `ps -o comm` shows argv[0], so a program started through PATH shows as a bare name)
  readlink "/proc/$1/exe" 2>/dev/null && return
  [ -n "$LSOF" ] && "$LSOF" -a -p "$1" -d txt -Fn 2>/dev/null | sed -n 's/^n//p' | head -1
}
herdr_up() {        # the server answers for $HERDR_SESSION (`status server` exits 0 also when none runs)
  case "$("$HERDR_BIN" --session "$HERDR_SESSION" status server --json 2>/dev/null)" in *'"running":true'*) return 0 ;; esac
  return 1
}
socket_pid() {      # pid listening on a unix socket path. lsof prints the path in NAME: field 8 on macOS
  # (its NODE column is empty for sockets), field 9 followed by type= on Linux
  if [ -n "$SS" ]; then "$SS" -lxpH 2>/dev/null | grep "$1 " | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2
  elif [ -n "$LSOF" ]; then "$LSOF" -nP -a -u "$(id -u)" -U 2>/dev/null | awk -v p="$1" '{for (i = 8; i <= NF; i++) if ($i == p) {print $2; exit}}'; fi
}
tcp_pid() {         # pid of this user's process listening on TCP port $1
  if [ -n "$SS" ]; then "$SS" -ltnpH "sport = :$1" 2>/dev/null | grep -oE 'pid=[0-9]+' | head -1 | cut -d= -f2
  elif [ -n "$LSOF" ]; then "$LSOF" -nP -a -u "$(id -u)" -iTCP:"$1" -sTCP:LISTEN -t 2>/dev/null | head -1; fi
}
ovis_pid() {        # pid of the running Ovis, wherever this PC serves it
  if [ "$DURE_LISTEN" = tailscale ]; then tcp_pid "$DURE_PORT"; else socket_pid "$DURE_RUN/web.sock"; fi
}
ovis_get() {        # ovis_get <path> [curl options...]: ask the running Ovis, as this PC itself
  local path=$1; shift
  if [ "$DURE_LISTEN" = tailscale ]; then curl "$@" "http://127.0.0.1:$DURE_PORT$path"
  else curl "$@" --unix-socket "$DURE_RUN/web.sock" "http://$DURE_WEB_HOST$path"; fi
}
# DETACH: a command prefix that runs a program in a new session, so it outlives the caller's process
# group (a launchd job, a tool's shell). macOS has no setsid(1); python does it there, forking first
# when it is a process group leader (setsid() fails for one).
if command -v setsid >/dev/null 2>&1; then DETACH=(setsid)
else DETACH=("$DURE_PYTHON" -I -c 'import os, sys
if os.getpid() == os.getpgrp() and os.fork(): os._exit(0)
os.setsid(); os.execvp(sys.argv[1], sys.argv[1:])'); fi
