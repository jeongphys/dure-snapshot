# herdr-guard.sh - sourced from the shell rc (ops/install.sh adds the line; bash or zsh). A `herdr`
# function that refuses the commands that end every pane of a session (server stop, session stop,
# update without --handoff) while that session runs Claude or Codex agents. Such a command in any shell or agent tool could end every agent in the session.
# HERDR_FORCE=1 overrides. Only the subcommand words count: a prompt or command text that says
# "update" or "server stop" (herdr agent prompt x1 "…", herdr pane run …) is payload.
#
# One function and nothing else: Claude Code's Bash tool replays the rc's functions from a snapshot
# that leaves out names starting with "_" (measured 2026-10-18), so a helper would go missing there
# and the check with it. Options are read the way herdr reads them: --session anywhere before `--`
# (the last one wins).
#
# The check asks the session the command itself reaches: the one named on it (--session, --machine,
# `session stop <name>`), else none is added and herdr reads its environment as it does for the command:
# HERDR_SOCKET_PATH, which a pane hands down, before HERDR_SESSION. Until 11-13 the check added
# --session $HERDR_SESSION, so in a pane `HERDR_SESSION=x herdr server stop` was checked against x and
# stopped the pane's own server (the Mac mini's, 11-13 17:32).
herdr() {
  # ops installs herdr in ~/.local/bin, which a Mac's PATH may not hold
  local bin=herdr; [ -x "$HOME/.local/bin/herdr" ] && bin="$HOME/.local/bin/herdr"
  if [ -z "${HERDR_FORCE:-}" ]; then
    local session="" machine="" handoff="" want="" w1="" w2="" name="" n=0 arg ends="" shown=""
    for arg in "$@"; do
      if [ -n "$want" ]; then
        case "$want" in session) session="$arg" ;; machine) machine="$arg" ;; esac
        want=""; continue
      fi
      case "$arg" in
        --) break ;;
        --session) want=session ;;
        --session=*) session="${arg#--session=}" ;;
        --machine) want=machine ;;
        --machine=*) machine="${arg#--machine=}" ;;
        --remote|--remote-keybindings) want=skip ;;
        --handoff) handoff=1 ;;
        -*) ;;
        *) n=$((n + 1)); case "$n" in 1) w1="$arg" ;; 2) w2="$arg" ;; 3) name="$arg" ;; esac ;;
      esac
    done
    case "$w1" in
      server) [ "$w2" = stop ] && ends=1 ;;
      # the session named here, not the one this shell talks to (`session delete` needs a stopped one)
      session) [ "$w2" = stop ] && [ -n "$name" ] && { session="$name"; ends=1; } ;;
      update) [ -z "$handoff" ] && ends=1 ;;
    esac
    if [ -n "$ends" ]; then
      # one word per argument in bash and zsh alike; a saved machine is asked with its own session. No
      # session named: nothing added, the environment decides for the check as for the command
      local -a probe
      if [ -n "$machine" ]; then probe=(--machine "$machine")
      elif [ -n "$session" ]; then probe=(--session "$session")
      else probe=(); fi
      # ${probe[@]+…}: bash 3.2 (a Mac's) under set -u calls an empty "${probe[@]}" unbound, the check fails and the
      # command would run unchecked
      if command "$bin" ${probe[@]+"${probe[@]}"} agent list 2>/dev/null | command grep -qF -e '"agent":"claude"' -e '"agent":"codex"'; then
        shown="$session"
        if [ -z "$shown" ] && [ -n "${HERDR_SOCKET_PATH:-}" ]; then shown="${HERDR_SOCKET_PATH%/*}"; shown="${shown##*/}"; fi
        [ -n "$shown" ] || shown="${HERDR_SESSION:-default}"
        echo "herdr guard: ${machine:+machine $machine, }session $shown runs Claude/Codex agents; this would end them all." >&2
        echo "  Use 'herdr server reload-config' for config, a live handoff for updates, or HERDR_FORCE=1 to do it anyway." >&2
        return 1
      fi
    fi
  fi
  command "$bin" "$@"
}
