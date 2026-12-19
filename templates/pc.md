---
type: pc
status: active
owner: <agent>@<pc>
date: YYYY-MM-DD
---
# PC <name>
> 요약: <what this PC is and its role in 두레> · 사용자 할 일: 없음

<!-- The start of a PC's note in the vault, _dure/personal/pcs/<name>.md (<name> = the PC's name, as in ~/.config/dure/pc).
People read the sections above "## 값". 두레 reads the first yaml block under "## 값": `dure install` makes the PC's
~/.local/state/dure/values.env from it, as the note is at the vault's origin/main. After a change, save the note and
deploy (or run `dure install --apply` on that PC). Rules for the block:
- the heading is exactly "## 값", and the block is the first ```yaml block after it
- `version: 1`, then one `key: value` per line. A value is one line of text; a list is comma-separated
- a value with `*`, `:` or `#` in it goes in double quotes (`memory_map_at: "0 7 * * *"`); ` # …` after a value is a comment
- a key 두레 does not know is left out with a warning (a value may come before the code that reads it); a missing
  must-have key, or another version, stops install, and the PC keeps the values it has
- no secrets here: a token or key stays in ~/.config/dure/secrets on the PC -->

## 기본
- Hardware, OS, home, how the PC is reached, what runs there

## 값
```yaml
version: 1
role: member                 # hub: browser entry point, message log, attachments and deployment | member: herdr, Ovis, agents | compute: a computation resource without the dure runtime
os: linux                    # hub, member (must): linux | macos
arch: x86_64                 # hub, member (must): x86_64 | aarch64
home: /home/<user>           # hub, member (must): the PC's home
ssh: <name>                  # the ssh name other PCs reach it by
python: /usr/bin/python3     # hub, member (must): a python 3 for 두레's small scripts
shell_rc: ~/.bashrc          # the shell rc 두레 keeps its block in: ~/.bashrc, ~/.zshrc, ~/.bash_profile, ~/.profile or ~/.zprofile (default ~/.bashrc, a Mac ~/.zshrc)
autostart: cron              # cron | launchd | none (default cron, a Mac launchd)
herdr_session: dure          # the herdr session's name (default dure)
listen: unix                 # unix: a 0600 socket and a token | tailscale (hub): 127.0.0.1 behind tailscale serve. Default: hub tailscale, member unix
#port: 7317                  # hub: Ovis's loopback port (default 7317)
#loopback_ok: true           # hub: our programs may listen on 127.0.0.1 (a single-user PC; default false)
#tunnel_port: 7319           # member: the hub's local port for this PC's tunnel. Without it the hub does not attach the PC yet
#slurm_bin: /usr/bin         # the folder of SLURM's sinfo and squeue: the office shows this PC's cluster
#vault_map: extra/map.md     # vault-relative map path, only when overriding the standard map
#memory_map_at: "0 7 * * *"  # a cron PC: the vault's memory map of this PC once a day
#via: gateway1               # compute: the PC it is reached through
#sleeps: true                # member: a laptop that sleeps. The hub's deploy and team switch pass it by while it does not
                             # answer, and it catches up with the hub's revision and team when it wakes
#omp: true                   # hub, member: this PC runs OMP agents (oh-my-pi). install checks the
                             # pinned binary (versions.env OMP_*, put by hand at ~/.local/opt/dure/omp-<ver>/omp), links
                             # ~/.local/bin/omp, sets OMP's update.auto false and skills.customDirectories, and writes 두레's
                             # block in ~/.omp/agent/AGENTS.md. Default false
#agy: true                   # hub, member: this PC runs agy agents (Antigravity CLI), installed by
                             # hand with Google's installer (it updates itself). install checks it is there, writes 두레's
                             # block in ~/.gemini/AGENTS.md and lists the system and department skill folders in
                             # ~/.gemini/config/skills.json. Default false
# optional storage locations (dure where …); a feature without a line is off on this PC
#drive: "~/Library/CloudStorage/GoogleDrive-*/My Drive/SharedFiles"   # Drive app folder
#                            (* for the account part, one folder must match) or an rclone remote and path (gdrive:SharedFiles)
#sync: ~/vault/_sync  # the folder Syncthing keeps the same on several PCs (files several PCs edit)
#data: ~                     # local location for computation data
```
