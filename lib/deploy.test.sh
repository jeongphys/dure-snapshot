#!/bin/bash
# Run lib/deploy with a fake hub, ssh and remote commands. No real PC is contacted.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" DURE_HOME="$tmp/hub" TEST_LOG="$tmp/calls"
export DURE_PYTHON=$(command -v python3)
mkdir -p "$HOME/.local/bin" "$DURE_HOME/lib" "$tmp/bin"
export PATH="$tmp/bin:$PATH"
cat > "$DURE_HOME/lib/env.sh" <<'EOF'
DURE_ROLE=hub DURE_PC=hub DURE_LISTEN=tailscale
DURE_ATTACH_PCS='laptop|1|/sock server|2|/sock'
DURE_SLEEPING_PCS=laptop
ovis_get() { printf '%s\n' '{"dure":"abc1234","hwui":{}}'; }
EOF
cat > "$DURE_HOME/lib/update.sh" <<'EOF'
#!/bin/bash
echo "hub $*" >> "$TEST_LOG"
EOF
cat > "$HOME/.local/bin/dure" <<'EOF'
#!/bin/bash
echo "$TEST_PC $*" >> "$TEST_LOG"
if [ "$TEST_PC" = laptop ]; then exit "${REMOTE_RC:-0}"; fi
EOF
cat > "$tmp/bin/ssh" <<'EOF'
#!/bin/bash
alive=no
while [ "$1" = -o ]; do
  [ "$2" != ServerAliveInterval=15 ] || alive=yes
  shift 2
done
pc=$1 remote=$2
echo "ssh $pc $alive $remote" >> "$TEST_LOG"
if [ "$remote" = true ]; then
  [ "$pc" != "${ASLEEP_PC:-}" ] || exit 255
  exit 0
fi
if [ "$pc" = "${DROP_PC:-}" ]; then
  echo 'client_loop: send disconnect: Broken pipe' >&2
  exit 255
fi
export TEST_PC="$pc"
exec /bin/bash -c "$remote"
EOF
chmod +x "$DURE_HOME/lib/update.sh" "$HOME/.local/bin/dure" "$tmp/bin/ssh"

run() {
  local expected=$1 rc=0; shift
  : > "$TEST_LOG"
  /bin/bash "$here/deploy" "$@" > "$tmp/output" 2>&1 || rc=$?
  if [ "$rc" != "$expected" ]; then cat "$tmp/output"; exit 1; fi
}
continued() { grep -q '^server here ' "$TEST_LOG" && grep -q '^hub ' "$TEST_LOG"; }
absent() { if grep -qE "$1" "$TEST_LOG"; then cat "$TEST_LOG"; return 1; fi; }
stopped() { absent '^(server here |hub )'; }

run 0 deployrev --force --no-switch
continued
grep -qx 'ssh laptop yes true' "$TEST_LOG"
grep -qx 'laptop here deploy deployrev --force --no-switch' "$TEST_LOG"
grep -q '^ssh server no ' "$TEST_LOG"

# The probe succeeds, then SSH drops. Later PCs and the hub still get their update.
export DROP_PC=laptop
run 0 deployrev
continued
grep -q 'asleep: laptop lost SSH during deploy; passed by (remote result unknown;' "$tmp/output"
grep -q '^ssh laptop yes rc=0; ~/.local/bin/dure here deploy ' "$TEST_LOG"
run 0 --rollback
continued
grep -q 'asleep: laptop lost SSH during rollback;' "$tmp/output"
unset DROP_PC

# A sleeping PC's completed remote command failure still stops the run, including status 255.
for REMOTE_RC in 1 255; do
  export REMOTE_RC
  run 1 deployrev
  stopped
  grep -q 'error: deploy failed on laptop;' "$tmp/output"
done
unset REMOTE_RC

# A server without sleeps: true must still stop the run on an SSH error.
export DROP_PC=server
run 1 deployrev
absent '^hub '
grep -q 'error: deploy failed on server;' "$tmp/output"
unset DROP_PC

# Offline before the update and an explicit skip work as before.
export ASLEEP_PC=laptop
run 0 deployrev
continued
grep -q 'asleep: laptop does not answer;' "$tmp/output"
absent '^laptop here '
unset ASLEEP_PC
run 0 deployrev --skip laptop
continued
absent '^ssh laptop '
echo 'deploy sleeping PC OK'
