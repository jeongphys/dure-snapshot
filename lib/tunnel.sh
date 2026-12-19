#!/bin/bash
# tunnel.sh NAME PORT REMOTE_SOCKET HUB_SOCKET HUB_PORT - the hub's ssh to an attached PC, run by launchd
# (local.dure.tunnel-NAME; ops/install.sh fills the arguments from DURE_ATTACH_PCS). One connection, two ways:
#   -L 127.0.0.1:PORT -> that PC's Ovis socket           the hub shows and drives that PC's agents
#   -R HUB_SOCKET     -> this hub's 127.0.0.1:HUB_PORT    that PC's agents send their messages
# Nothing listens on TCP on that PC: both of its ends are unix sockets (sshd makes them 0600). A socket file
# a dropped connection left there makes the -R bind fail, and sshd does not remove it (StreamLocalBindUnlink
# is off by default), so it goes first. ExitOnForwardFailure covers both ways: a way back that cannot be
# bound ends the whole connection, the hub's view of that PC with it, and launchd tries again in 10 s (PC 상태
# says so). exec keeps launchd's pid; never a control master (its fork would leave launchd).
set -u
[ $# = 5 ] || { echo "usage: tunnel.sh NAME PORT REMOTE_SOCKET HUB_SOCKET HUB_PORT" >&2; exit 2; }
name=$1 port=$2 remote=$3 hubsock=$4 hubport=$5
case "$hubsock" in /*) ;; *) echo "tunnel.sh: HUB_SOCKET is not an absolute path: $hubsock" >&2; exit 2 ;; esac
case "$hubsock" in *[!A-Za-z0-9._/-]*) echo "tunnel.sh: HUB_SOCKET has characters a path here never has: $hubsock" >&2; exit 2 ;; esac
common=(-o BatchMode=yes -o ControlMaster=no -o ControlPath=none)
# a PC that sleeps (the hub's DURE_SLEEPING_PCS: a laptop) and does not answer is tried once a minute, and said once,
# not every 10 s
# shellcheck disable=SC1091
. "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/env.sh" >/dev/null 2>&1 || true
mark="${DURE_RUN:-$HOME/.local/run/dure}/tunnel-$name.asleep"
if ! /usr/bin/ssh "${common[@]}" -o ConnectTimeout=10 "$name" "/bin/rm -f '$hubsock'" </dev/null 2>/dev/null; then
  case " ${DURE_SLEEPING_PCS:-} " in
    *" $name "*)
      [ -e "$mark" ] || { echo "tunnel.sh: $name does not answer (a PC that sleeps): tried once a minute until it does"; : > "$mark"; }
      sleep 50; exit 1 ;;
  esac
  echo "tunnel.sh: could not clear $hubsock on $name; the -R bind may fail" >&2
fi
[ ! -e "$mark" ] || { rm -f "$mark"; echo "tunnel.sh: $name answers again"; }
exec /usr/bin/ssh -N "${common[@]}" -o ConnectTimeout=10 -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=4 \
  -L "127.0.0.1:$port:$remote" -R "$hubsock:127.0.0.1:$hubport" "$name"
