# Contributing to AI Hub

The most useful first contributions are clean-install reports and small reproductions of queue or terminal issues. For a larger change, open a feature request first so maintainers can discuss the scope.

## Run locally

Fork the project and create a topic branch from `main`. From the repository root, run the demo and the tests for your platform.

```sh
python3 -B demo.py --auto
(cd macos && python3 -B -m unittest discover -s tests -v)
bash windows/install.sh --dry-run
```

The macOS shell test uses zsh. The Windows suite runs in a Linux shell with Bash. Tests use temporary project databases and fake provider responses. You do not need an AI subscription to contribute. GitHub Actions runs the macOS and Linux suites separately.

## Where to start

| Change | Files |
| --- | --- |
| Planning, disagreement handling, Work Chat commands | `bin/room.py` |
| Delivery, reports and review scheduling | `bin/team.py` |
| Sidebar, keyboard shortcuts and sign-in | `bin/terminal_hub.py` |
| Model presets and CLI flags | `bin/model_menu.py` |
| Windows paths and clipboard | `windows/bin/wsl_tools.py` |

Both platform directories contain the core modules. Update both copies for shared behavior and include a regression test. Keep platform-specific paths separate. A failed delivery, an unknown outcome and a completed task are distinct states. Never silently replay an uncertain assignment.

## Sending a change

1. Use a disposable project and synthetic data for examples. Reproduce the problem with the smallest possible test.
2. Run the relevant suite and `git diff --check`. Check the files listed by `git status --short`.
3. Describe what changed, which platforms you tested and anything you could not verify. Keep logs short and remove personal paths, prompts, credentials and account identifiers.

Never upload `.runtime/`, `workspace/`, login screenshots or raw provider output. For Windows reports, include the Ubuntu and tmux versions and whether the problem occurs inside WSL or in Windows Terminal.
