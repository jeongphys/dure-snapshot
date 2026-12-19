#!/bin/bash
# ovis.sh - run this PC's Ovis (the release `current` points at) in the foreground: the tmux loop (up.sh) or the
# LaunchAgent local.dure.ovis keeps it running. Two ways in, set per PC (its values: listen):
#   unix       a 0600 unix socket and the token; no TCP
#   tailscale  127.0.0.1:$DURE_PORT behind `tailscale serve`, no token: the owner's Tailscale login gets in
#              (Ovis server/access.ts), any other tailnet login or Funnel request does not
# DURE_RELEASE_DIR, DURE_SOCK, DURE_OVIS_STATE_DIR and DURE_PASTE_DIR override the values for a throwaway test
# server (the test step of update.sh deploy), which always runs on a unix socket.
set -euo pipefail
umask 077
# shellcheck disable=SC1091
. "${DURE_HOME:-$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd -P)}/lib/env.sh"
TEST=${DURE_SOCK:+1}                                  # deploy's throwaway test server sets the socket
LISTEN=$DURE_LISTEN; [ -n "$TEST" ] && LISTEN=unix
DURE_RELEASE_DIR="${DURE_RELEASE_DIR:-$DURE_CURRENT}" # release dir (the link by default)
DURE_SOCK="${DURE_SOCK:-$DURE_RUN/web.sock}"
[ "$(file_mode "$DURE_RUN")" = 700 ] || { echo "refusing: $DURE_RUN must be mode 700" >&2; exit 1; }
herdr_up || { echo "refusing: herdr session $HERDR_SESSION is not running" >&2; exit 1; }
export PATH="$NODE_DIR/bin:$BUN_DIR:$HOME/.local/bin:/usr/bin:/bin"
# a Mac's claude and codex (Homebrew, npm) live here, after ~/.local/bin: its tailscale (install.sh) runs the
# Tailscale app's own CLI, so Ovis, which runs the first tailscale on PATH, finds that before a Homebrew one
# (an older client of the app's daemon, maybe)
[ "$DURE_OS" = macos ] && PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
# What the server reads: Ovis's own settings (OVIS_*) and ours (DURE_*; Ovis server/dure/host.ts opsEnv). An Ovis
# setting from outside never reaches it (nor one under upstream's name before OVIS_, HERDR_WEB_*, which it would adopt),
# nor a DURE_PRIMARY or DURE_RUNTIME_PATH that env.sh does not set.
unset PORT HOST DURE_PRIMARY DURE_RUNTIME_PATH
for name in $(compgen -e); do case "$name" in OVIS_*|HERDR_WEB_*) unset "$name" ;; esac; done
# how it is served (a deploy's test server: on a socket) and this PC's name
export DURE_LISTEN="$LISTEN" DURE_PC
# the dure clone: the update runner (lib/deploy), up.sh and the system skills are in it (server/dure/deploy.ts,
# pc-status.ts); the logs the PC 상태 tab reads
export DURE_HOME DURE_LOGS
# Ovis's own node and bun, which no agent's shell has: the server leaves them out of a codex command's PATH
# (server/dure/codex.ts withoutRuntime), which is the user's login-shell PATH, so the agents' codex runs there
export DURE_RUNTIME_PATH="$NODE_DIR/bin:$BUN_DIR"
# SLURM's commands when this PC is a cluster (its values: slurm_bin; these may be outside PATH): the office's
# cluster view runs sinfo and squeue from there (shared/dure/cluster.ts); empty on a PC without one
export DURE_SLURM_BIN="${DURE_SLURM_BIN:-}"
# the compute PCs reached through this PC (its values: notes with role compute and via this PC): the
# office's cluster view reads their load by ssh
export DURE_COMPUTE_PCS="${DURE_COMPUTE_PCS:-}"
# the attached members that sleep (a laptop; their notes' sleeps: true): a team switch on the hub passes one by when it
# does not answer, instead of stopping at it
export DURE_SLEEPING_PCS="${DURE_SLEEPING_PCS:-}"
# the vault map's path in the vault when this PC's differs from the agreed one (shared/dure/skills.ts VAULT_MAP_PATH):
# where the office's skill menu and tools learn the vault's folders and table headers; empty for the agreed one
export DURE_VAULT_MAP="${DURE_VAULT_MAP:-}"
# this PC's server-data place (`dure where data`): the office's cluster view shows that folder's disk, and the home
# when it is empty
export DURE_DATA="${DURE_DATA:-}"
# the release link: the panel says when it moved past the running code
export DURE_CURRENT
[ -n "$TEST" ] || export DURE_PRIMARY=1   # this PC's own Ovis, not a deploy's test server
if [ "$LISTEN" = tailscale ]; then
  export HOST=127.0.0.1 PORT="$DURE_PORT" OVIS_TAILSCALE_SERVE_ONLY=1
  [ -n "${DURE_TAILSCALE_OWNER:-}" ] && export OVIS_TAILSCALE_OWNER="$DURE_TAILSCALE_OWNER"
else
  [ -s "$DURE_OVIS_TOKEN" ] || { echo "refusing: token file missing" >&2; exit 1; }
  [ "$(file_mode "$DURE_OVIS_TOKEN")" = 600 ] || { echo "refusing: token file must be mode 600" >&2; exit 1; }
  export OVIS_UNIX="$DURE_SOCK"
  OVIS_TOKEN="$(cat "$DURE_OVIS_TOKEN")"; export OVIS_TOKEN
fi
export HERDR_SOCKET="$HERDR_SESSION_SOCK" HERDR_SOCKET_PATH="$HERDR_SESSION_SOCK"
export OVIS_HERDR_BIN="$HERDR_BIN"
# the state dir most of all: a server told none moves its state to ~/.config/ovis
export OVIS_STATE_DIR="${DURE_OVIS_STATE_DIR:-$DURE_OVIS_STATE}"
export OVIS_PASTE_DIR="${DURE_PASTE_DIR:-$PASTE_DIR}"
export OVIS_APP_NAME="$DURE_APP_NAME"
export OVIS_TELEMETRY=0 DO_NOT_TRACK=1 OVIS_AUTO_UPDATE=0
# Ovis 0.5: no account, no relay and herdr as the one runtime. "off" leaves out the sign-in on the first
# screen and in the settings and every call to account.ovis.sh; herdr pins the runtime, so Ovis neither looks for nor
# starts herdr-core and refuses to switch. OVIS_ACCOUNT_OPENS_ALL=0 keeps the account's Step 2 off (on by default from
# Ovis 0.5.9), which would open a 127.0.0.1 page for screen approvals (TCP). An older Ovis reads none of them
export OVIS_ACCOUNT_SERVICE_URL=off OVIS_RUNTIME=herdr OVIS_ACCOUNT_OPENS_ALL=0
cd "$DURE_RELEASE_DIR"
exec bun server/index.ts
