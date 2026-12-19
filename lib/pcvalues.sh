# pcvalues.sh - a PC's values from the vault: its note _dure/personal/pcs/<pc>.md, the first ```yaml block of its "## 값"
# section. Sourced by install.sh, which writes
# ~/.local/state/dure/values.env from them for lib/env.sh. A value is one line of text: a list is comma-separated, a
# value with * or : in it is in double quotes (templates/pc.md says so to the people who write them). No python here:
# a PC's python is one of its values. bash 3.2.

# the keys 두레 knows; any other is left out with a warning (a value may come before the code that reads it)
PCV_KEYS="version role os arch home ssh python shell_rc autostart herdr_session listen port loopback_ok tunnel_port slurm_bin memory_map_at vault_map via sleeps drive sync data omp agy"
PCV_NAME='^[A-Za-z0-9][A-Za-z0-9._-]*$'   # a name a value may be: a herdr session, an ssh name
PCV_PATH='^/[A-Za-z0-9._/-]+$'          # an absolute path a value may be
# the four features' places: a path from / or ~ that may hold spaces (a Mac's "My Drive"), or
# for Drive an rclone remote and its path (remote:folder). They go into values.env quoted, never a rc or plist
PCV_PLACE='^(/|~$|~/)[^"'"'"'`$\\]*$'
PCV_REMOTE='^[A-Za-z0-9_-]+:[^"'"'"'`$\\]*$'

# Read only the current vault's personal PC notes, in stable name order.
pcv_notes() {
  git -C "$1" ls-tree -r --name-only "$2" -- _dure/personal/pcs/ |
    awk '/^_dure\/personal\/pcs\/[A-Za-z0-9][A-Za-z0-9._-]*\.md$/ { print }' | sort
}

pcv_form() {   # pcv_form <key> <value> <ERE> <what it must be>: an empty value is fine (a default or none)
  [ -z "$2" ] || printf '%s' "$2" | grep -qE "$3" || { echo "stop: $note_path: $1 '$2' ($4)" >&2; stop=1; }
}

pcv_pairs() {   # a PC note on stdin -> "key<TAB>value" lines of its "## 값" yaml block. Exit 3: no such block (the
  # note is not a PC's); 4: a line that is not "key: value", or no closing fence (said on stderr)
  awk '
    BEGIN { st = 0; bad = 0 }
    st == 0 && /^## 값[ \t\r]*$/ { st = 1; next }
    st == 1 && /^## / { exit }
    st == 1 && /^```yaml[ \t\r]*$/ { st = 2; next }
    st == 2 && /^```/ { st = 3; exit }
    st == 2 {
      line = $0; sub(/^[ \t]+/, "", line); sub(/[ \t\r]+$/, "", line)
      if (line == "" || substr(line, 1, 1) == "#") next
      if (!match(line, /^[a-z_][a-z0-9_]*:/)) { print "not key: value: " line > "/dev/stderr"; bad = 1; next }
      key = substr(line, 1, RLENGTH - 1); rest = substr(line, RLENGTH + 1); sub(/^[ \t]+/, "", rest)
      if (substr(rest, 1, 1) == "\"") {
        rest = substr(rest, 2); q = index(rest, "\"")
        if (q == 0) { print "no closing quote: " line > "/dev/stderr"; bad = 1; next }
        val = substr(rest, 1, q - 1)
      } else { val = rest; sub(/[ \t]+#.*$/, "", val); sub(/[ \t]+$/, "", val) }
      printf "%s\t%s\n", key, val
    }
    END {
      if (st < 2) exit 3
      if (st == 2) { print "the yaml block has no closing fence" > "/dev/stderr"; exit 4 }
      if (bad) exit 4
    }'
}

pcv_get() {   # pcv_get <key> <pairs>: that key's value ("" when absent)
  printf '%s\n' "$2" | awk -F '\t' -v k="$1" '$1 == k { v = substr($0, length(k) + 2) } END { printf "%s", v }'
}

pcv_q() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }   # a value single-quoted for the shell

pcv_env() {   # pcv_env <pc> <note file> [vault path]: this PC's values as "NAME='value'" lines on stdout. "stop: …" lines on
  # stderr and status 1 when a must-have key is missing or wrong (or the version is unknown); "warning: …" for an
  # unknown key, which is left out
  local pc=$1 note=$2 note_path=${3:-_dure/personal/pcs/$1.md} pairs rc=0 key val stop=0 k a
  local -a items=()
  local version="" role="" os="" arch="" home="" ssh="" python="" shell_rc="" autostart="" herdr_session="" listen=""
  local port="" loopback_ok="" tunnel_port="" slurm_bin="" memory_map_at="" vault_map="" via="" sleeps="" omp="" agy=""
  local drive="" sync="" data=""
  pairs=$(pcv_pairs < "$note") || rc=$?
  if [ "$rc" = 3 ]; then echo "stop: $note_path has no '## 값' section with a yaml block" >&2; return 1; fi
  if [ "$rc" != 0 ]; then echo "stop: $note_path: its '## 값' block cannot be read (above)" >&2; return 1; fi
  while IFS="$(printf '\t')" read -r key val; do
    [ -n "$key" ] || continue
    case " $PCV_KEYS " in
      *" $key "*) printf -v "$key" '%s' "$val" ;;
      *) echo "warning: $note_path: unknown key '$key' (left out)" >&2 ;;
    esac
  done <<EOF
$pairs
EOF
  bad_value() { echo "stop: $note_path: $1" >&2; stop=1; }
  # values go into the shell rc block, the crontab, sed and plists: only the characters they need
  pcv_form home "$home" "$PCV_PATH" "an absolute path of letters, digits and ._/-"
  pcv_form python "$python" "$PCV_PATH" "an absolute path of letters, digits and ._/-"
  pcv_form slurm_bin "$slurm_bin" "$PCV_PATH" "an absolute path of letters, digits and ._/-"
  case "$shell_rc" in ""|"~/.bashrc"|"~/.zshrc"|"~/.bash_profile"|"~/.profile"|"~/.zprofile") ;;
    *) bad_value "shell_rc '$shell_rc' (~/.bashrc, ~/.zshrc, ~/.bash_profile, ~/.profile or ~/.zprofile)" ;; esac
  pcv_form vault_map "$vault_map" '^[A-Za-z0-9._][A-Za-z0-9._/-]*$' "a path in the vault, of letters, digits and ._/-"
  case "$vault_map" in *..*) bad_value "vault_map '$vault_map' (a path in the vault: no ..)" ;; esac
  for k in herdr_session ssh via; do pcv_form "$k" "$(eval "printf '%s' \"\$$k\"")" "$PCV_NAME" "a name of letters, digits and ._-"; done
  pcv_form memory_map_at "$memory_map_at" '^[0-9*,/-]+( [0-9*,/-]+){4}$' "five crontab time fields"
  for k in sync data; do pcv_form "$k" "$(eval "printf '%s' \"\$$k\"")" "$PCV_PLACE" "a path from / or ~ (no quotes, \$ or backslash)"; done
  [ -z "$drive" ] || printf '%s' "$drive" | grep -qE "$PCV_PLACE|$PCV_REMOTE" || bad_value "drive '$drive' (an rclone remote and path, remote:folder, or a path from / or ~)"
  [ "$version" = 1 ] || { bad_value "version '${version}' (this dure reads version 1)"; return 1; }
  case "$role" in hub|member|compute) ;; *) bad_value "role '${role}' (hub, member or compute)" ;; esac
  if [ "$role" = hub ] || [ "$role" = member ]; then
    case "$os" in linux|macos) ;; *) bad_value "os '${os}' (linux or macos)" ;; esac
    case "$arch" in x86_64|aarch64) ;; *) bad_value "arch '${arch}' (x86_64 or aarch64)" ;; esac
    case "$home" in /*) ;; *) bad_value "home '${home}' (an absolute path)" ;; esac
    case "$python" in /*) ;; *) bad_value "python '${python}' (an absolute path)" ;; esac
    [ -n "$shell_rc" ] || { [ "$os" = macos ] && shell_rc='~/.zshrc' || shell_rc='~/.bashrc'; }
    [ -n "$autostart" ] || { [ "$os" = macos ] && autostart=launchd || autostart=cron; }
    case "$autostart" in cron|launchd|none) ;; *) bad_value "autostart '${autostart}' (cron, launchd or none)" ;; esac
    [ -n "$herdr_session" ] || herdr_session=dure
    [ -n "$listen" ] || { [ "$role" = hub ] && listen=tailscale || listen=unix; }
    case "$listen" in unix|tailscale) ;; *) bad_value "listen '${listen}' (unix or tailscale)" ;; esac
    [ -n "$port" ] || port=7317
    for k in port tunnel_port; do
      val=$(eval "printf '%s' \"\$$k\"")
      case "$val" in ""|*[!0-9]*) [ -z "$val" ] || bad_value "$k '$val' (a number)" ;; esac
    done
    case "$loopback_ok" in true) loopback_ok=1 ;; false|"") loopback_ok=0 ;; *) bad_value "loopback_ok '$loopback_ok' (true or false)" ;; esac
    case "$sleeps" in true) sleeps=1 ;; false|"") sleeps=0 ;; *) bad_value "sleeps '$sleeps' (true or false)" ;; esac
    [ "$sleeps" = 0 ] || [ "$role" = member ] || bad_value "sleeps: true is for a member (the hub stays up)"
    case "$omp" in true) omp=1 ;; false|"") omp=0 ;; *) bad_value "omp '$omp' (true or false)" ;; esac
    case "$agy" in true) agy=1 ;; false|"") agy=0 ;; *) bad_value "agy '$agy' (true or false)" ;; esac
  fi
  [ "$stop" = 0 ] || return 1
  shell_rc="${shell_rc/#\~/$home}"   # the note's own home: the same whichever PC reads it
  sync="${sync/#\~/$home}"; data="${data/#\~/$home}"; case "$drive" in "~"*) drive="${drive/#\~/$home}" ;; esac
  printf 'DURE_ROLE=%s\n' "$(pcv_q "$role")"
  printf 'DURE_APP_NAME=%s\n' "$(pcv_q "$pc")"
  [ -z "$ssh" ] || printf 'DURE_PC_SSH=%s\n' "$(pcv_q "$ssh")"
  [ -z "$via" ] || printf 'DURE_VIA=%s\n' "$(pcv_q "$via")"
  # the four features this PC has: a place each, none when it does not (dure where, install step 10)
  [ -z "$drive" ] || printf 'DURE_DRIVE=%s\n' "$(pcv_q "$drive")"
  [ -z "$sync" ] || printf 'DURE_SYNC=%s\n' "$(pcv_q "$sync")"
  [ -z "$data" ] || printf 'DURE_DATA=%s\n' "$(pcv_q "$data")"
  [ "$role" != compute ] || return 0
  printf 'DURE_OS=%s\nDURE_ARCH=%s\nDURE_PC_HOME=%s\nDURE_PYTHON=%s\nDURE_SHELL_RC=%s\nDURE_AUTOSTART=%s\n' \
    "$(pcv_q "$os")" "$(pcv_q "$arch")" "$(pcv_q "$home")" "$(pcv_q "$python")" "$(pcv_q "$shell_rc")" "$(pcv_q "$autostart")"
  printf 'HERDR_SESSION=%s\nDURE_LISTEN=%s\nDURE_PORT=%s\nDURE_TCP_LOOPBACK_OK=%s\n' \
    "$(pcv_q "$herdr_session")" "$(pcv_q "$listen")" "$(pcv_q "$port")" "$(pcv_q "$loopback_ok")"
  [ -z "$slurm_bin" ] || printf 'DURE_SLURM_BIN=%s\n' "$(pcv_q "$slurm_bin")"
  [ -z "$vault_map" ] || printf 'DURE_VAULT_MAP=%s\n' "$(pcv_q "$vault_map")"
  [ -z "$memory_map_at" ] || printf 'DURE_MEMORY_MAP_AT=%s\n' "$(pcv_q "$memory_map_at")"
  [ "$sleeps" != 1 ] || printf 'DURE_SLEEPS=1\n'
  [ "$omp" != 1 ] || printf 'DURE_OMP=1\n'
  [ "$agy" != 1 ] || printf 'DURE_AGY=1\n'
  return 0
}

pcv_hub_lists() {   # pcv_hub_lists <vault> <rev> <this pc>: the hub's lists from every PC note at <rev> of the vault:
  # DURE_ATTACH_PCS (a member with a tunnel_port and a home: "name|tunnel_port|home/.local/run/dure/web.sock") and
  # DURE_SLEEPING_PCS (the attached members whose notes say sleeps: true, space-separated: a laptop). A member without a
  # tunnel_port is not attached yet
  local vault=$1 rev=$2 self=$3 path name pairs role tport home attach="" sleeping=""
  for path in $(pcv_notes "$vault" "$rev"); do
    name=$(basename "$path" .md)
    pairs=$(git -C "$vault" show "$rev:$path" 2>/dev/null | pcv_pairs 2>/dev/null) || continue
    role=$(pcv_get role "$pairs")
    if [ "$role" = member ] && [ "$name" != "$self" ]; then
      tport=$(pcv_get tunnel_port "$pairs"); home=$(pcv_get home "$pairs")
      if [ -n "$tport" ] && { ! printf '%s' "$tport" | grep -qE '^[0-9]{4,5}$' || ! printf '%s' "$home" | grep -qE "$PCV_PATH"; }; then
        echo "warning: $path: tunnel_port '$tport' or home '$home' is not of the form 두레 takes: not attached" >&2
      elif [ -n "$tport" ] && [ -n "$home" ]; then attach="${attach:+$attach }$name|$tport|$home/.local/run/dure/web.sock"
        [ "$(pcv_get sleeps "$pairs")" != true ] || sleeping="${sleeping:+$sleeping }$name"
      elif [ -z "$tport" ]; then echo "note: $name is a member not attached yet (no tunnel_port: dure pc add puts it)" >&2
      else echo "warning: $path: a member without home is not attached" >&2; fi
    fi
  done
  printf 'DURE_ATTACH_PCS=%s\n' "$(pcv_q "$attach")"
  [ -z "$sleeping" ] || printf 'DURE_SLEEPING_PCS=%s\n' "$(pcv_q "$sleeping")"
}

pcv_computes() {   # pcv_computes <vault> <rev> <this pc>: DURE_COMPUTE_PCS, the compute PCs reached through this PC (a note
  # with role compute and via this PC): "name|ssh, ..." for the office's cluster view, which reads their load by ssh
  local vault=$1 rev=$2 self=$3 path name pairs host list=""
  for path in $(pcv_notes "$vault" "$rev"); do
    name=$(basename "$path" .md)
    pairs=$(git -C "$vault" show "$rev:$path" 2>/dev/null | pcv_pairs 2>/dev/null) || continue
    [ "$(pcv_get role "$pairs")" = compute ] && [ "$(pcv_get via "$pairs")" = "$self" ] || continue
    host=$(pcv_get ssh "$pairs"); host=${host:-$name}
    if printf '%s' "$name" | grep -qE "$PCV_NAME" && printf '%s' "$host" | grep -qE "$PCV_NAME"; then list="${list:+$list, }$name|$host"
    else echo "warning: $path: name or ssh '$host' is not a name of letters, digits and ._-: left out" >&2; fi
  done
  [ -z "$list" ] || printf 'DURE_COMPUTE_PCS=%s\n' "$(pcv_q "$list")"
}

# the values Ovis is started with (lib/ovis.sh, and the attached PCs it reads at start): a change between the values
# a PC runs with and its new ones restarts its Ovis
PCV_LAUNCHER="DURE_OS DURE_LISTEN DURE_PORT DURE_TCP_LOOPBACK_OK HERDR_SESSION DURE_APP_NAME DURE_SLURM_BIN DURE_VAULT_MAP DURE_TAILSCALE_OWNER DURE_ATTACH_PCS DURE_COMPUTE_PCS DURE_SLEEPING_PCS DURE_DATA"
pcv_launcher_values() {   # pcv_launcher_values <values file>: those values as sorted "NAME=value" lines, defaults as
  # lib/env.sh gives them (an unset one and its default are the same value)
  ( for v in $PCV_LAUNCHER; do unset "$v"; done
    # shellcheck disable=SC1090
    [ -f "$1" ] && . "$1" >/dev/null 2>&1
    DURE_LISTEN=${DURE_LISTEN:-unix}; DURE_PORT=${DURE_PORT:-7317}; DURE_TCP_LOOPBACK_OK=${DURE_TCP_LOOPBACK_OK:-0}
    DURE_APP_NAME=${DURE_APP_NAME:-$DURE_PC}
    for v in $PCV_LAUNCHER; do printf '%s=%s\n' "$v" "${!v:-}"; done | sort )
}
