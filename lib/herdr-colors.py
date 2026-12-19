#!/usr/bin/env -S python3 -I
"""herdr-colors.py - tell the herdr server which colours the "host terminal" has.

herdr answers a pane program's colour queries (OSC 10/11: "what are the default foreground and
background?") with the colours of the last herdr TUI client's terminal, kept in server memory
(src/server/clients.rs update_host_theme -> app/theme_sync.rs). No config key pins them.
Claude Code and Codex pick their input-line colours from that answer. Ovis draws panes light, so
a dark answer gives dark input lines on a light page (and Codex's dark-blue composer with black text).

This attaches one herdr TUI client inside a private pty that answers the client's colour and
colour-scheme queries with Ovis's light terminal colours, waits for the update to reach the
server, then hangs up. Run it again after a herdr server restart, or after a herdr TUI was
attached from a dark terminal.

  herdr-colors.py [--fg '#2a251f'] [--bg '#faf8f3'] [--session $HERDR_SESSION]
ops/bin/up.sh runs it after it starts the herdr server; `up.sh --colours` runs it again.
"""
import argparse
import fcntl
import os
import pty
import re
import select
import signal
import struct
import sys
import termios
import time

ap = argparse.ArgumentParser()
ap.add_argument("--fg", default=os.environ.get("DURE_HERDR_FG", "#2a251f"))   # Ovis light (amber) --term-fg
ap.add_argument("--bg", default=os.environ.get("DURE_HERDR_BG", "#faf8f3"))   # Ovis light (amber) --term-bg
ap.add_argument("--session", default=os.environ.get("HERDR_SESSION"), required=not os.environ.get("HERDR_SESSION"))
ap.add_argument("--herdr", default=os.path.expanduser("~/.local/bin/herdr"))
ap.add_argument("--seconds", type=float, default=4.0)
args = ap.parse_args()


def osc_rgb(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (h[i:i + 2] for i in (0, 2, 4))
    return f"rgb:{r}{r}/{g}{g}/{b}{b}"


light = sum(int(args.bg.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) > 384
replies = {
    re.compile(rb"\x1b\]10;\?(?:\x1b\\|\x07)"): f"\x1b]10;{osc_rgb(args.fg)}\x1b\\".encode(),
    re.compile(rb"\x1b\]11;\?(?:\x1b\\|\x07)"): f"\x1b]11;{osc_rgb(args.bg)}\x1b\\".encode(),
    # colour-scheme report (CSI ? 996 n): 1 = dark, 2 = light
    re.compile(rb"\x1b\[\?996n"): f"\x1b[?997;{2 if light else 1}n".encode(),
    re.compile(rb"\x1b\[6n"): b"\x1b[1;1R",
    re.compile(rb"\x1b\[c"): b"\x1b[?62;22c",
    re.compile(rb"\x1b\[>c"): b"\x1b[>0;0;0c",
}

env = {k: v for k, v in os.environ.items() if not k.startswith(("TMUX", "HERDR", "CLAUDE"))}
env.update(TERM="xterm-256color", COLORTERM="truecolor", HERDR_SESSION=args.session)
pid, fd = pty.fork()
if pid == 0:
    fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
    os.execve(args.herdr, [args.herdr, "--session", args.session], env)

def reap(seconds, read_fd=None):
    """Wait up to `seconds` for the client to exit, reading its pty meanwhile: on macOS a process
    that exits waits until its terminal output has been read, so an unread pty keeps it alive."""
    end = time.time() + seconds
    while time.time() < end:
        if os.waitpid(pid, os.WNOHANG) != (0, 0):
            return True
        try:
            if read_fd is None or not select.select([read_fd], [], [], 0.1)[0] or not os.read(read_fd, 65536):
                time.sleep(0.1)
        except OSError:   # Linux: EIO once the client has closed the pty
            time.sleep(0.1)
    return False


seen = b""
answered = set()
deadline = time.time() + args.seconds
try:
    while time.time() < deadline:
        ready, _, _ = select.select([fd], [], [], 0.1)
        if not ready:
            continue
        try:
            chunk = os.read(fd, 65536)
        except OSError:
            break
        if not chunk:
            break
        seen = (seen + chunk)[-8192:]
        for pattern, reply in replies.items():
            for _match in pattern.finditer(seen):
                os.write(fd, reply)
                answered.add(pattern.pattern)
            seen = pattern.sub(b"", seen)
finally:
    try:
        os.kill(pid, signal.SIGHUP)   # the terminal closes: the client detaches, the server stays
    except ProcessLookupError:
        pass
    done = reap(3.0, fd)
    os.close(fd)   # hangs up the pty, and drops output nobody read
    for sig in (signal.SIGTERM, signal.SIGKILL):   # never a blocking wait: up.sh waits on this script
        if done:
            break
        os.kill(pid, sig)
        done = reap(2.0)
    if not done:
        print(f"herdr client {pid} did not exit", file=sys.stderr)

got = {p.decode("latin1") for p in answered}
print("answered:", ", ".join(sorted(got)) or "nothing")
sys.exit(0 if any("11;" in g for g in got) else 1)
