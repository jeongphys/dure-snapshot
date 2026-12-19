# dure

> **About this copy.** This is a one-time, history-free snapshot of a private repository that is under active development and in daily use by its author. It was published so the project can be read and evaluated; it is not a release, and no issues, pull requests or versions are maintained here. The Hub that this core installs and drives (a modified Ovis: web interface, message delivery, agent panes) lives in a separate private repository and is not included, so installing from this copy alone is not expected to work.

Dure (두레) is a personal harness for coordinating long-lived AI agents across computers. It provides a command-line interface, installation and deployment scripts, shared workflow conventions, and tools for managing a Git-backed Markdown vault. The vault holds project state and user-specific knowledge that agents can read and update across conversations and machines.

The runtime combines three components:

- [herdr](https://github.com/herdrdev/herdr) runs the terminal sessions in which agents work.
- A modified Ovis provides the web interface, agent controls, project board, message delivery, and coordination between machines. The fork lives in a separate repository on branch `dure`. [`versions.env`](versions.env) pins the required revision (`OVIS_REV`).
- This repository installs and coordinates those components, supplies the vault conventions, and exposes their operations through `dure`.

A working installation requires access to that Ovis fork, the pinned binaries, and a vault with a Git remote. Agent runtimes such as Claude Code and Codex, their accounts, and their model services are provided separately. Project-specific applications, computation workflows, personal instructions, machine values, project files, and credentials belong to the installation or project that uses them.

## Repository layout

| Path | Purpose |
| --- | --- |
| [`bin/dure`](bin/dure) | Main CLI and its command reference (`dure help`). |
| [`install.sh`](install.sh), [`templates/pc.md`](templates/pc.md) | Inspect and configure a machine from its PC note. |
| [`versions.env`](versions.env), [`herdr/`](herdr/) | Pinned dependencies and shared terminal configuration. |
| [`lib/`](lib/) | Environment, startup, tunnelling, deployment, agent coordination, vault initialization and project creation. |
| [`services/macos/`](services/macos/) | User LaunchAgent templates and the Tailscale CLI wrapper. |
| [`core/rules/`](core/rules/), [`core/formats/`](core/formats/) | Shared operating rules and Markdown document formats. |
| [`core/templates/`](core/templates/) | Starter vault, project and part templates. |
| [`skills/`](skills/) | System skills for recording work, communicating, notifying users, delegating work, and leading projects. |
| [`tools/`](tools/) | Vault Git transactions, skill discovery and linking, and a generated memory map. |

## Architecture

A single **hub** coordinates a personal installation. It runs herdr and Ovis, reads the saved vault, displays the board, maintains the message log and routes agent messages. A **member** runs its own herdr, Ovis and agents. A **compute** machine may be recorded in a PC note as a resource reachable through another machine. It requires no dure runtime.

```text
Browser ── Tailscale ── Hub (Ovis, herdr, local agents)
                          │
                          ├── SSH forward ── Member (Ovis, herdr, agents)
                          │   SSH reverse  ◄── Member (Hub commands)
                          │
                          └── Vault origin/main
                                 ▲
                             Git vault copies
```

A single hub can also run without members. In `listen: tailscale` mode Ovis binds to a loopback port and Tailscale Serve exposes it within the tailnet, with access limited to the configured owner. Members normally use a protected Unix socket and a locally generated token. The hub's SSH tunnel forwards a local port to each member's Ovis socket and exposes a reverse socket (`hub.sock`) on that member for its CLI to reach the hub. The built-in persistent tunnel setup uses a macOS hub with `autostart: launchd` and `listen: tailscale`.

`dure status` reports the local machine, `dure agents` reports reachable agents through the hub, and `dure versions` reports installed revisions and dependency versions. `dure restart`, `dure recover`, and `dure job` are CLI entry points for Ovis agent operations. The web interface also presents the projects, work assignments, agent states, and approval or input prompts that Ovis recognizes. `dure usage` reports available usage data through the hub. `dure org status`, `add` and `use` manage saved Claude organization logins and coordinate switching while agents are at rest.

## The shared core and the personal vault

The repository's `core/` defines the common vocabulary. A vault is a normal Git repository of Markdown files with structured frontmatter, tables, and sections that dure and Ovis read. The shared formats currently use several Korean headings and values as literal field names. Keep those fields as defined by the templates when writing your own content.

```text
_dure/
  agents.md                  Agent registry (identity, PC, kind, responsibility, state, department)
  core/                      Installed copy of core/rules and core/formats
  personal/
    map.md                   Locations that differ from the standard layout
    instructions.md          User's instructions
    notices.md               Shared operational notices
    rules/                   Installation-specific rules
    pcs/<pc>.md              Per-machine configuration
    00-skills.md             Skill catalogue
    <department>/skills/     Department skills, one directory per skill
    commands/                Personal CLI extensions
  gen/<pc>/                  Generated machine-specific material
research/                    Research projects
admin/                       Administrative projects
misc/                        Other projects
```

The standard layout works with a map containing only `version: 1` in its YAML block. The map supplies exceptions to the default paths. A PC note can select a different map using `vault_map`. See [system file formats](core/formats/system-files.md) and [vault formats](core/formats/vault-format.md) for exact fields.

Installation, deployment and rollback copy the shared rules and formats from the running revision to `_dure/core/`. The installed copy records its source commit in `REVISION` and is ignored by vault Git commits. The installer reports local edits to that copy and leaves them in place. Move an edited copy aside after saving your changes elsewhere to regenerate it with `dure install --apply`. The starter templates remain in the dure clone. The personal layer is maintained in the vault and can evolve through normal vault commits.

### Personal commands

To add a project or installation-specific CLI operation, place an executable file at `_dure/personal/commands/<name>` in the vault. Run it explicitly with `dure <name> [ARG...]`. Built-in commands take precedence. Names start with an ASCII letter or digit and contain only letters, digits, `_` or `-`. The vault is resolved from `DURE_VAULT`, then `VAULT`, then the path in `~/.config/dure/vault`. The CLI provides `DURE_VAULT` (vault path) and `DURE_HOME` (dure checkout) to the executable and passes through arguments, stdin and exit status. Commit the executable bit with the file so other vault copies can use it directly. Installation does not execute these personal commands.

### Projects, parts and departments

Each project lives in `<group>/<project>/` and has a short code, a first page `00-<project>.md`, and `parts/` containing its management part and other parts. The first page describes the goal, lead and team members. Each part has an owner, tasks with named assignees, and any pending user decisions. Decisions and dated records live in the project's `docs/` and `log/` directories according to the shared formats.

The registry at `_dure/agents.md` supplies unique agent codes (`SYMBOL` followed by a number, optionally a branch suffix), PC assignments, runtime kind, display name, state, resume information and department. A code stays with the agent when its PC changes. A symbol maps to one project folder, and a project may contain several symbols. Project membership and department represent different relationships. Project leads coordinate work, part owners coordinate a subset of it, and department members share a practice through their department's skills.

The system skills in `skills/` and the personal skills under `_dure/personal/<department>/skills/<name>/` are discovered by `dure skills map` and linked with `dure skills link --apply`. Each skill has a `SKILL.md` and a `dure.yml` describing its scope and owner. The starter vault includes planning and library departments. The [operating rules](core/rules/vault-rules.md) specify ownership, decision records, user approval boundaries, and coordination between agents. Runtime and OS permissions are governed by those environments.

### Vault tools

- `dure vault pull` and `dure vault save -m MESSAGE -- PATH...` serialize Git operations on a shared local vault copy. Save commits the specified paths, pulls and pushes. See [vault-git](tools/vault-git/README.md) for conflict recovery and archive protections.
- `dure vault check [FILE...]` reads the registry, skill list and supplied vault files using the installed Ovis checker. It reports problems without saving files.
- `dure skills map [--scope S] [--dept DEPT] [--full]` lists skills, and `dure skills link [--apply]` previews or applies links for supported runtimes.
- `dure memory-map --commit` generates an index of local Claude session and memory metadata in `_dure/gen/<pc>/memory-map/`. See [memory-map](tools/memory-map/README.md).

## Agent messages and notices

Agent communications use registry codes. The hub records each message and routes it to the recipient's current machine, with runtime-specific handling of inboxes, queues and delivery status. Replies reference the original message ID. Temporary delivery failures are retried after one, five and fifteen minutes. See the [agent-message skill](skills/agent-message/SKILL.md) for the full protocol.

```sh
dure msg --from EX0 EX1 'Review the current draft.'
dure msg --from EX1 --re MESSAGE_ID EX0 'Review complete.'
dure msgs --limit 20
dure agents
```

An agent can schedule a one-time message to itself, and a project lead can schedule one for a member of its project. Use `dure msg --from EX0 --at ISO8601_TIME EX1 TEXT` with a future time and an explicit time zone. `dure msg --from EX0 --scheduled` lists the sender's schedules and `dure msg --from EX0 --cancel ID` cancels a pending one. Schedules survive hub restarts. At the specified time the hub creates a regular message identified as a scheduled agent request.

The notice file (`_dure/personal/notices.md` by default) announces saved changes to the harness. The hub reads notices from the vault's `origin/main` and tracks reads per agent. `dure notices` shows unread notices and the agent's assigned work. Claude receives notices through managed hooks; other runtimes are instructed to read them before new work. Messages and notices identify their origin. User authorization is recorded separately. The `notify` skill covers short user-facing alerts sent via `dure notify --from CODE TEXT`.

## Installation

### Prerequisites

The installation scripts run on Linux and macOS. Check the platform hashes in [`versions.env`](versions.env), currently provided for Linux x86-64 and macOS arm64 for the main pinned binaries. You need Git, Bash, Python 3.8 or newer, curl, tmux (for cron-managed startup), a suitable cron or launchd environment, and the appropriate SSH tooling for additional machines. Tailscale is needed for the standard browser-facing hub configuration (`listen: tailscale`, `loopback_ok: true`). Install the agent runtime you intend to use and authenticate it separately.

The installer checks dependency versions and SHA-256 hashes of installed executables. Obtain the pinned herdr binary, Node distribution and Bun binary separately for the platform:

| Binary | Installation location |
| --- | --- |
| herdr | `~/.local/bin/herdr` |
| Node | `~/.local/opt/dure/node-v<VERSION>-<NODE_PLATFORM>/bin/node` |
| Bun | `~/.local/opt/dure/bun-<VERSION>/bun` |

`NODE_PLATFORM` is `linux-x64` for Linux x86-64 and `darwin-arm64` for Apple Silicon. The installer checks optional OMP and agy runtimes when their PC-note flags are set. OMP uses the corresponding binary pin. agy is installed separately and uses its own update mechanism.

### First PC

Choose the hub PC and provide URLs for the dure repository, the required Ovis fork, and your vault remote. Clone both software repositories to the standard local locations. The following examples assume the URL variables have been set and your Git author identity and repository access are configured.

```sh
mkdir -p "$HOME/.local/opt/dure" "$HOME/.local/bin"
git clone --branch main "$DURE_REPO_URL" "$HOME/.local/opt/dure/dure"
git clone --branch dure "$OVIS_REPO_URL" "$HOME/.local/opt/dure/ovis"
repo_dir="$HOME/.local/opt/dure/dure"
```

For an existing vault that already follows the shared formats, preview `"$repo_dir/bin/dure" init hub1 "$HOME/vault" --clone "$VAULT_URL"` and add `--apply` to set the PC name and vault path and create the hub's PC note. Omit `--clone` for an existing local clone. For a new vault use the next section; for an existing vault continue to the installation steps after it.

### Empty vault and first project

Prepare an empty Git remote with default branch `main`. Initialize a demonstration project and its lead registry entry along with the hub note:

```sh
"$repo_dir/bin/dure" init hub1 "$HOME/vault" --clone "$VAULT_URL" \
  --project admin/example --code EX --lead EX0 --kind codex
# Review the preview, then apply.
"$repo_dir/bin/dure" init hub1 "$HOME/vault" --clone "$VAULT_URL" \
  --project admin/example --code EX --lead EX0 --kind codex --apply
```

The initializer uses `core/templates/` for an empty vault. It saves the entry files, map, registry, starter department skills and project files, then creates the PC note.

### Complete installation

Review `_dure/personal/pcs/hub1.md`, save any needed changes to the vault, and install. The note declares OS, architecture, home, Python, startup method, listen mode and optional features. See [`templates/pc.md`](templates/pc.md) for each key.

```sh
"$repo_dir/bin/dure" install          # Preview configuration and checks.
"$repo_dir/bin/dure" install --apply  # Apply changes and install the CLI link.
```

Install creates directories, local tokens, managed shell and agent-instruction blocks, startup configuration, skill links and Claude notice hooks. It backs up replaced configuration files where applicable and reports missing prerequisites. A fresh PC may initially report that its Ovis release is missing. With the pinned parts and repository clones ready, bring up herdr and build and deploy the current dure revision:

```sh
"$HOME/.local/bin/dure" up
"$HOME/.local/bin/dure" here deploy "$(git -C "$repo_dir" rev-parse HEAD)"
"$HOME/.local/bin/dure" install
```

For the usual Tailscale configuration, follow the installer output to start Tailscale Serve for the hub's loopback port. On macOS, LaunchAgents run while the user is logged in; any required OS privacy permissions need to be granted for the programs that use them.

Before opening an agent, sign in to its engine on the target PC. For Codex, check `codex login status` and, if needed, run `codex login --device-auth`. With Ovis running and the engine authenticated, open the saved project's lead in a new terminal conversation.

```sh
dure project open admin/example --code EX --lead EX0 --pc hub1 \
  --kind codex --cwd "$HOME/work/example" --apply
```

Supply an absolute start directory on the target PC. A new project can be previewed with the same command and another folder, code and lead, omitting `--apply`. Omitting `--cwd` creates only the documents and registry. The first-lead opening path checks the saved project and registry and avoids opening a new conversation where there is a live or saved conversation to resume. If a request is interrupted, inspect the job and pane before retrying.

Project leads open members with `dure agent open SYMBOL|CODE --from LEAD --pc PC --kind claude|codex|agy --does D --dept DEPT --cwd DIR`. Both `dure agent add` and `dure agent open` require `--dept`. Use `dure agent open --help` for model, effort and other launch options. `dure agent rest` and `dure agent wake` manage registry state, and `dure agent change-kind` starts a resting member on a different runtime using a saved handoff note.

### New PC

1. Create a member note at `_dure/personal/pcs/<pc>.md` from `templates/pc.md`, leaving `tunnel_port` unset until attachment. Save it to the vault. Establish SSH key access using the PC name as an SSH target. The provisioning script expects SSH origins for all three repositories and is designed around GitHub deploy keys. It also checks Git, rsync, tmux and the platform prerequisites on the member.
2. On an installed machine of the same OS and architecture, run `dure pc add <pc>` to preview and `dure pc add <pc> --apply` to start provisioning. It checks the target's platform and tools, prepares repository deploy keys, clones the software and vault, copies pinned parts, installs and makes the first Ovis release. Register the reported repository keys with the appropriate access and rerun the command as needed. The software repositories need read access; the vault needs write access.
3. Supply the hub's public SSH key for the member with `--hub-key` and its permitted source addresses or ranges with `--hub-from` when provisioning from the hub. When provisioning from another member, the script can copy the options from its existing hub authorization. The hub also needs its SSH alias and the member's Ovis token, copied privately to `~/.config/dure/secrets/pcs/<pc>.token` with mode 0600. Set a distinct unused `tunnel_port` in the member's note, save it, and deploy the running revision on the hub to create the persistent tunnel.

Sign in to the chosen engines on the member PC before opening agents there. For Codex, check `codex login status` and run `codex login --device-auth` if needed.

If no matching platform is available to copy from, provision the member's note, local PC name and vault-path files, both software clones and pinned parts manually. Run the local install, startup and first deployment as for the hub. Add compute notes without installing agents or Ovis on those machines.

## Places on a PC

| Path | Contents |
| --- | --- |
| `~/.local/opt/dure/` | dure and Ovis clones, `ovis-<rev>` release worktrees, `current` symlink, pinned dependencies. |
| `~/.local/bin/dure`, `~/.local/bin/herdr` | CLI link and installed herdr binary. |
| `~/.config/dure/` | PC name, vault path and private credentials for attached PCs and logins. |
| `~/.local/state/dure/` | Generated `values.env`, Ovis state and token, message log, logs, previous revision for rollback. |
| `~/.cache/dure/` | Build cache, pasted files and notice or memory-map cache. |
| `~/.local/run/dure/` | Ovis and hub sockets, startup lock. |

Managed startup uses `# dure` crontab lines or `local.dure.*` user LaunchAgents. The shell configuration contains a managed block for the herdr session and restart guard. PC settings are read from the vault's saved `origin/main` into `values.env` during install. Edit the PC note, save it, and deploy or apply install for that PC to change its settings. A malformed or unreadable note prevents replacing its current values. `dure where vault|drive|sync|data` reports configured locations and exits unsuccessfully for an absent feature.

## One revision across machines

A dure commit defines both the installed scripts and the Ovis commit identified by `OVIS_REV`. `dure deploy REV` runs on the hub and updates reachable attached members first, followed by the hub. On each machine it fetches `origin/main`, checks that `REV` belongs to it, fetches and builds the pinned Ovis release when needed, and tests the release on a temporary socket before switching the checkout and `current` link. A failed local switch check rolls those back. A failure on a required member stops the deployment before the hub switches. Members already updated may need attention after a partial deployment.

The installer then reapplies the revision's managed configuration, links, and shared core documents. Install problems are reported. A repeat deployment of the running revision reapplies the checks and configuration. `dure rollback` restores each machine's previous recorded dure and Ovis revision and reapplies install. `dure here deploy REV`, `dure here rollback` and `dure here restart` target only the local machine. `--no-switch` requests a build-and-test deployment without switching.

A member with `sleeps: true` can be passed over while its SSH connection fails and follows the hub when it becomes reachable. A connection lost mid-deploy leaves the member's result uncertain; inspect its version and installation when it returns. Updating herdr itself requires separate coordination because it can end running terminal sessions.

## Development and review

Make each change on a separate branch in an isolated Git worktree. Review changes with another contributor, including macOS-specific behavior where relevant. Test with disposable vaults and process or API stand-ins before merging. The operating clone is moved by deployment, allowing a reviewed revision to run consistently across machines.

```sh
python3 -I lib/agent.test.py
python3 -I lib/project.test.py
python3 -I lib/core-copy.test.py
python3 -I lib/first-lead.test.py
python3 -I lib/personal-paths.test.py
```

`bin/dure check-repo` checks for installation-specific values in tracked code based on the configured vault, PC notes and repository remotes. It excludes Markdown and comments, and requires a configured installation. The shell scripts support macOS's Bash 3.2, so use portable shell syntax and account for differences between GNU and BSD tools.

For an Ovis change, review and integrate it in the fork's `dure` branch, then commit the corresponding `OVIS_REV` in this repository. An authorized operator integrates reviewed dure changes into `main` and deploys the resulting revision. Review changes to the installer and shared rules as part of the same release. Tool change history is maintained in [`tools/CHANGELOG.md`](tools/CHANGELOG.md).
