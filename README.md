# AI Hub

AI Hub brings Codex, Gemini and Claude into one terminal workspace. Pick a project, open Work Chat and give the team a task. The agents take turns proposing a division of work. Once they agree, the Hub sends assignments to their individual CLI sessions and tracks the reports.

## Why we built it

We wanted to switch between coding assistants without pasting the same project history into every chat. [Agent Deck](https://github.com/asheshgoplani/agent-deck) by Ashesh Goplani inspired the session workflow and powers the live sessions. [Ghostty](https://ghostty.org/) inspired the terminal-first layout. [tmux](https://github.com/tmux/tmux) keeps the agent sessions available when you switch views.

AI Hub adds a shared planning conversation, a per-project task queue, concise handoff notes, peer review and a collapsible sidebar. The sidebar takes about a fifth of the terminal and shows progress, pending decisions and available usage data.

## Try a task

Run `hub`, choose a project and press **Ctrl+A**, then **4**. Start with a disposable project and a small plan.

```text
/plan Add a CSV parser and tests for quoted fields. Keep the public API unchanged.
```

Read the assignments. Type `/build` on its own to start that saved plan. Use `/status` for delivery and progress, then `/summary` for completion reports. A plain message starts a new build and can trigger work automatically.

| Control | Action |
| --- | --- |
| Ctrl+A, then 1 / 2 / 3 | Switch to Codex, Gemini or Claude |
| Ctrl+A, then 4 | Open Work Chat |
| Ctrl+A, then b | Toggle the sidebar |
| Ctrl+A, then q | Detach while sessions continue |
| `/discuss` followed by a question | Ask for advice without creating tasks |
| `/model gpt`, `/model gemini`, `/model claude` | Choose a project model preset |

Each participant gets up to five planning turns. If the team cannot agree, the Hub asks for a decision. Use `/decide writer=codex` followed by the assignments. After each agent acknowledges them, type `ruszajcie` to release a build or `/save` to save an advisory plan.

## Install from source

Clone the entire repository. Both installers use Git and Go 1.26.12 or later to build the pinned Agent Deck revision. The first build needs internet access. Sign in with your own CLI accounts. Work Chat uses Codex and Antigravity CLI (`agy`) by default. Claude Code is optional. Verify the model presets against the models available to your account.

### macOS

This version targets Apple Silicon, Homebrew tmux at `/opt/homebrew/bin/tmux`, the system Python 3 and the Codex CLI bundled with the ChatGPT desktop app. Install `agy` and optionally `claude` in `~/.local/bin`. Keep the checkout in place and include `~/.local/bin` in PATH.

```sh
bash macos/install.sh
hub --check
hub
```

See the [macOS guide](macos/TERMINAL.md) for project setup and controls.

### Windows x64 with WSL 2

Use Ubuntu under WSL 2. Install Git, Go and the Linux CLI clients inside Ubuntu. From the repository root in Ubuntu, run the following commands.

```sh
bash windows/install.sh
~/.local/bin/hub --check
~/.local/bin/hub
```

See the [Windows guide](windows/TERMINAL.md) and [Polish setup instructions](windows/README.md). The WSL port is experimental. The Python tests have run on macOS. Windows Terminal, WSL interoperability and provider sign-in still need a Windows machine for validation.

## Data and limits

- Each project has a local SQLite database. Agents share notes and task reports. Switching views does not copy entire transcripts.
- The agents use external services. Prompts, project context and files an agent reads may be sent to its provider and consume account quotas.
- Only open trusted projects. The Hub can create a missing `GEMINI.md`. The single-writer rule relies on agent instructions. Review changes before merging.
- Detaching leaves sessions active. Run `hub team auto off` in the project to pause new dispatches. Already submitted jobs may continue.
- Keep `.runtime/` and `workspace/` private. They may contain credentials, prompts, reports or working files.

## Tests

Run the two suites separately from the repository root. They use isolated project data and simulated model responses.

```sh
(cd macos && python3 -B -m unittest discover -s tests)
bash windows/install.sh --dry-run
```

## Upstream code

[build-deck.sh](build-deck.sh) checks out [Agent Deck revision 31e193d](https://github.com/asheshgoplani/agent-deck/tree/31e193d62fabcb0bc711a01bac2bb546d7b72773) and applies [our patch](agent-deck-improvements.patch) for Antigravity sign-in detection, documentation and tests. The upstream [MIT license](LICENSE-Agent-Deck.txt) applies to Agent Deck. This is an independent project.
