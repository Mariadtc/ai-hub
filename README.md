# AI Hub

**Three AI agents. One terminal. One team.**

Give Codex, Claude and Gemini one task. Watch them agree on a plan, split up the work and review each other’s changes without copying messages between chats.

[![Tests](https://github.com/Mariadtc/ai-hub/actions/workflows/tests.yml/badge.svg)](https://github.com/Mariadtc/ai-hub/actions/workflows/tests.yml)
[![macOS](https://img.shields.io/badge/macOS-Apple_Silicon-5eead4?style=flat-square)](macos/TERMINAL.md)
[![Windows](https://img.shields.io/badge/WSL_2-experimental-88b0ff?style=flat-square)](windows/TERMINAL.md)
[![Built on Agent Deck](https://img.shields.io/badge/built_on-Agent_Deck-b78aff?style=flat-square)](#inspiration-and-credits)

![Illustrated demo of a CSV parser task progressing through planning, assignment, peer review and five completion reports](docs/work-chat.gif)

*Illustrated replay with scripted replies. [Run it offline](#try-it-without-an-account) · [Install](#install) · [Use Work Chat](#your-first-live-task) · [Roadmap](#roadmap) · [Contribute](CONTRIBUTING.md)*

## Try it without an account

Use Python 3.10+ in macOS Terminal, Linux or Ubuntu on WSL 2. The demo needs no provider logins, API keys, tmux or Go.

```sh
git clone https://github.com/Mariadtc/ai-hub.git
cd ai-hub
python3 demo.py
```

Press Enter to advance. The demo uses the real planning and task queue code with a temporary database. Agent replies, delivery receipts and reports are simulated. No model runs or project edits occur.

## How the team works

| Stage | What happens | Your control |
| --- | --- | --- |
| Plan | Each agent gets up to five turns to agree on assignments. | Start with `/plan` to inspect the split before work begins. |
| Build | One agent writes code. Others can research, inspect files or check assumptions in parallel. | Use `/status` to see which messages reached an agent. |
| Review | With Claude enabled, Codex and Claude check each other’s completed work. | Open either session to inspect findings or ask for changes. |
| Handoff | Each project keeps its own notes, tasks and reports in SQLite. | Read `/summary` for the latest closed build. |

Codex and Gemini participate by default. Claude Code is optional. The sidebar takes about 20% of the terminal and shows progress, decisions and available usage data. Hide it with **Ctrl+A**, then **b**.

## Install

Start in the cloned repository. Both installers use **Git and Go 1.26.12+** to build a pinned revision of Agent Deck. The first build requires internet access. Sign in to Codex and Antigravity CLI (`agy`) with your own accounts.

### macOS · Apple Silicon

Use the built-in Terminal. The current launcher expects Homebrew tmux at `/opt/homebrew/bin/tmux`, system Python 3, the Codex CLI bundled with the ChatGPT desktop app and `~/.local/bin/agy`. Keep the checkout in place.

```sh
bash macos/install.sh
~/.local/bin/hub --check
~/.local/bin/hub
```

[macOS terminal guide](macos/TERMINAL.md)

### Windows x64 · WSL 2 preview

Use Ubuntu under WSL 2 and install Git, Go and the Linux CLI clients inside Ubuntu. Run these commands in the Ubuntu shell.

```sh
bash windows/install.sh
~/.local/bin/hub --check
~/.local/bin/hub
```

[Windows terminal guide](windows/TERMINAL.md) · [Instrukcja po polsku](windows/README.md)

The WSL port is experimental. Linux unit tests do not exercise Windows Terminal, the system clipboard or provider sign-in. [Report a Windows test](https://github.com/Mariadtc/ai-hub/issues/new?template=bug.yml).

## Your first live task

1. Put `~/.local/bin` on your PATH so agents can run `hub`. Start `hub`, press **N** and choose a disposable project folder.
2. Press **Ctrl+A**, release, then press **4** for Work Chat. Use `/model gpt` and `/model gemini` to check the model presets against your accounts.
3. Enter the following request and read the proposed assignments.

```text
/plan Parse quoted CSV fields without changing the API. Include tests.
```

4. Type `/build` alone while the plan is the latest round. Check `/status` and then `/summary`. Inspect the actual changes and test results before merging.

> [!IMPORTANT]
> Plain messages in Work Chat can start work automatically after agreement. For advice only, use `/discuss` followed by your question. Both planning and execution can use your provider quotas.

<details>
<summary><strong>Shortcuts, Claude setup and resolving disagreements</strong></summary>

| Shortcut or command | Action |
| --- | --- |
| Ctrl+A, then 1 / 2 / 3 | Open Codex / Gemini / Claude |
| Ctrl+A, then 4 | Return to Work Chat |
| Ctrl+A, then b | Toggle the sidebar |
| Ctrl+A, then q | Detach while sessions continue |
| `/model claude` | Select a Claude preset |
| `hub team claude on` | Enable Claude in a shell inside the selected project after installing and signing in |
| `hub team auto off` | Pause new dispatches in that project. Submitted tasks can continue. |

If planning stalls, use `/decide writer=codex` followed by the assignments. Once everyone acknowledges your decision, type `ruszajcie` to release a build or `/save` to save an advisory plan.

</details>

## Privacy and project access

- Open only trusted projects. AI Hub may create a missing `GEMINI.md`. The single-writer rule relies on instructions to the agents.
- Project notes and reports stay in a local database. Context shared with agents and files they read can reach their providers. Switching views does not copy entire transcripts.
- Keep `.runtime/` and `workspace/` private. Never include sign-in links, session data or private prompts in an issue.

## Roadmap

- [ ] Verify first-run installation, clipboard support and sign-in on Windows x64.
- [ ] Document a reproducible live three-agent run with the resulting diff and tests.
- [ ] Show the active model alongside the saved preset when a CLI exposes it.
- [ ] Explore a bounded fix-and-review loop with a clear stop condition.

[Contributing guide](CONTRIBUTING.md) · [Suggest an improvement](https://github.com/Mariadtc/ai-hub/issues/new?template=feature.yml)

## Inspiration and credits

We built AI Hub to stop copying project history between coding assistants. [Agent Deck](https://github.com/asheshgoplani/agent-deck) by Ashesh Goplani inspired the workflow and manages the live sessions. [tmux](https://github.com/tmux/tmux) keeps those sessions available as you switch views. AI Hub adds Work Chat, project handoffs, task tracking and peer review.

[build-deck.sh](build-deck.sh) checks out [Agent Deck revision 31e193d](https://github.com/asheshgoplani/agent-deck/tree/31e193d62fabcb0bc711a01bac2bb546d7b72773) and applies [our patch](agent-deck-improvements.patch) for Antigravity sign-in detection, documentation and tests. The upstream [MIT license](LICENSE-Agent-Deck.txt) applies to Agent Deck. AI Hub is an independent project.
