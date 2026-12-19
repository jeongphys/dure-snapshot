#!/bin/bash
# up.sh - bring this PC's 두레 up; safe to run again (run at boot and every 5 minutes by cron or launchd; `dure up`).
#   1. the herdr server for $HERDR_SESSION, started detached with a clean environment
#   2. light colours told to herdr (pane programs ask for them; herdr keeps them in memory only)
#   3. a PC with Ovis (hub or member): Ovis in `tmux -L dure` session "ovis", restarted by a loop if it exits
#      (macOS with launchd: the LaunchAgent local.dure.ovis keeps it running instead)
# `up.sh --quiet` (cron or launchd, every 5 min) prints only what it had to start. `up.sh --respawn` (install.sh, when
# Ovis's loop runs another launcher): the running tmux server starts the loop of this clone in its pane again, so the
# loop stays the server's child, not the caller's (an agent's tool ends what it started)
set -euo pipefail
QUIET=""; [ "${1:-}" = --quiet ] && QUIET=1 && shift
RESPAWN=""; [ "${1:-}" = --respawn ] && RESPAWN=1 && shift
note() { [ -n "$QUIET" ] || echo "$@"; }
# shellcheck disable=SC1091
. "${DURE_HOME:-$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd -P)}/lib/env.sh"
mkdir -p "$DURE_LOGS" && chmod 700 "$(dirname "$DURE_LOGS")" "$DURE_LOGS"
mkdir -p "$DURE_RUN" && chmod 700 "$DURE_RUN"
: "${USER:=$(id -un)}"
if [ "$DURE_OS" = macos ]; then
  # zsh is the Mac's login shell; TMPDIR is the per-user temp dir a GUI app would get
  CLEAN_ENV=(env -i HOME="$HOME" USER="$USER" LOGNAME="$USER" SHELL=/bin/zsh LANG=en_US.UTF-8 TERM=xterm-256color
             TMPDIR="$(getconf DARWIN_USER_TEMP_DIR 2>/dev/null || echo /tmp/)")
  SERVER_PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
else
  CLEAN_ENV=(env -i HOME="$HOME" USER="$USER" LOGNAME="$USER" SHELL=/bin/bash LANG=en_US.UTF-8 TERM=xterm-256color
             XDG_RUNTIME_DIR="/run/user/$(id -u)")
  SERVER_PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin"
fi

# one run at a time: @reboot and a */5 run near boot must not both start a server for the session
LOCK="$DURE_RUN/hub-up.lock"   # one up.sh at a time (cron's @reboot and */5 near boot); install.sh takes it too
if command -v flock >/dev/null 2>&1; then
  exec 9>"$LOCK"; flock -n 9 || { note "hub-up already running"; exit 0; }
else   # macOS: a lock directory, taken back when a killed run left it over 10 minutes ago
  [ -z "$(find "$LOCK.d" -maxdepth 0 -mmin +10 2>/dev/null)" ] || rmdir "$LOCK.d" 2>/dev/null || true
  mkdir "$LOCK.d" 2>/dev/null || { note "hub-up already running"; exit 0; }
  trap 'rmdir "$LOCK.d" 2>/dev/null' EXIT
fi

started_herdr=0
if ! herdr_up; then
  # no TMUX/CLAUDECODE/HERDR_* from whoever ran this: panes inherit the server's environment
  "${CLEAN_ENV[@]}" HERDR_SESSION="$HERDR_SESSION" PATH="$SERVER_PATH" \
    nohup "${DETACH[@]}" "$HERDR_BIN" --session "$HERDR_SESSION" server >/dev/null 2>&1 < /dev/null 9>&- &
  # the server answering, not the socket file: a crash leaves the file behind
  for _ in $(seq 1 30); do herdr_up && break; sleep 1; done
  herdr_up || { echo "herdr server did not start" >&2; exit 1; }
  started_herdr=1
  echo "[$(date +%Y-%m-%dT%H:%M:%S)] herdr server started (session $HERDR_SESSION); its panes came back as shells: 에이전트 관리 → 멈춘 에이전트"
fi
if [ "$started_herdr" = 1 ] || [ "${1:-}" = --colours ]; then
  "$DURE_PYTHON" -I "$DURE_HOME/lib/herdr-colors.py" --session "$HERDR_SESSION" --fg "$DURE_HERDR_FG" --bg "$DURE_HERDR_BG" 9>&- \
    || echo "warning: herdr-colors failed; pane programs may pick dark colours" >&2
fi

# a member that sleeps (a laptop) takes up the hub's revision once it is back (lib/catch-up, at most once an hour for one
# that failed): detached, without this run's lock, since its deploy runs install.sh, which takes it
if [ "${DURE_SLEEPS:-0}" = 1 ]; then nohup "$DURE_HOME/lib/catch-up" >> "$DURE_LOGS/hub-up.log" 2>&1 < /dev/null 9>&- & fi
# the vault copy kept at origin's main when nothing is in the way (lib/vault-refresh: at most every 15 minutes, detached)
nohup "$DURE_HOME/lib/vault-refresh" >> "$DURE_LOGS/hub-up.log" 2>&1 < /dev/null 9>&- &

[ "$DURE_RUNS_OVIS" = 1 ] || { note "role $DURE_ROLE: no Ovis on this PC"; exit 0; }
[ "$DURE_AUTOSTART" != launchd ] || { note "Ovis runs as the LaunchAgent $LAUNCHD_SERVER"; exit 0; }
# Ovis's log is ovis.log (hwui.log before 11-13: install.sh moves it, and starts a loop on the old name again)
LOOP="bash -c 'while true; do $DURE_HOME/lib/ovis.sh >> $DURE_LOGS/ovis.log 2>&1; echo \"[\$(date +%Y-%m-%dT%H:%M:%S)] Ovis exited \$?; restart in 5s\" >> $DURE_LOGS/ovis.log; sleep 5; done'"
if tmux -L "$TMUX_SOCKET" has-session -t "$TMUX_SESSION" 2>/dev/null; then
  if [ -z "$RESPAWN" ]; then note "Ovis already running (tmux -L $TMUX_SOCKET)"; exit 0; fi
  tmux -L "$TMUX_SOCKET" respawn-pane -k -t "$TMUX_SESSION" "$LOOP" 9>&-
  echo "[$(date +%Y-%m-%dT%H:%M:%S)] Ovis's loop started again on $DURE_HOME/lib/ovis.sh (tmux -L $TMUX_SOCKET)"; exit 0
fi
"${CLEAN_ENV[@]}" PATH=/usr/local/bin:/usr/bin:/bin \
  tmux -L "$TMUX_SOCKET" new-session -d -s "$TMUX_SESSION" -n web 9>&- "$LOOP"
echo "[$(date +%Y-%m-%dT%H:%M:%S)] Ovis started: tmux -L $TMUX_SOCKET attach -t $TMUX_SESSION"
