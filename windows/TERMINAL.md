# AI Hub in Windows Terminal (WSL)

Run `hub` in a regular shell. Enter a recent project number or press Enter for the most recent one. Choose **N** to open a folder by path or create one. A dot means the current directory. Each project gets its own three Agent Deck sessions and team database. The old project is named **workspace**.

The Hub registers sessions when you select a project. Codex starts first for a new project. Other agents start on selection or when assigned eligible work. Opening an existing project reuses sessions. For Antigravity, Hub creates a project-level `GEMINI.md` only if missing. If one already exists, it is preserved. In that case ask Gemini to follow the project protocol in the Hub's `roles/gemini.md` as well. Existing live agents can retain their launch instructions until restarted.

## Controls

Press **Ctrl+A**, release, then press the listed key.

| Key | Action |
| --- | --- |
| 1 / 2 / 3 | Codex / Gemini / Claude |
| 4 | Work Chat |
| b | Hide or show sidebar. You can also click Hide or Show on the lower left. |
| c | Read shared context. Press q to close. |
| Tab | Focus the other pane |
| r | Restore 80/20 when expanded |
| g / m | Google sign-in / manual sign-in link for another browser |
| q | Detach. Type hub in the shell to choose another project. |
| d | Open the full Agent Deck profile, which can show all projects |

Drag over visible text to copy it through Windows clip.exe. Click an agent heading in the sidebar to switch. Use arrows or j/k to scroll a focused sidebar. A narrow pane may abbreviate labels. CLI interfaces control their own line wrapping.

## Team memory and parallel work

The local database under `.runtime/projects/<project-id>` stores project notes, tasks and settings. The resolved folder path identifies a project. Moving or renaming the folder creates a different project identity. This is organizational separation, not an OS sandbox. The last six notes (up to 3600 characters total) and six open task summaries are available in context. Older notes remain local. Sessions in other projects and the desktop conversation are not imported.

Agents are instructed to read context at each turn and write concise notes after meaningful work. Switching windows alone does not capture a transcript or call a model. Missing notes, denied command permissions or outdated agent instructions can leave context incomplete. The number of notes is visible in the sidebar. To add an explicit decision, use a shell in the selected project.

```sh
hub team context
hub team note user 'Use the existing design. Keep the public API unchanged.'
hub team tasks
```

Codex develops and self-reviews by default. Gemini researches. After activating Claude and signing in, run `hub team claude on` from the project directory. Claude then develops and Codex reviews. Use `hub team claude off` to return to Codex development. The single-writer rule is part of the agents' instructions. It is not a filesystem lock.

Assignments can consume plan quotas. The sidebar processes the queue while the tmux workspace runs, even after detaching. Use `hub team auto off` to pause future dispatches or `hub team auto on` to resume. Already submitted work can continue. The default limit is 12 new tasks per project in a rolling hour including reviews. This is a task count, not a token cap.

```sh
hub team assign gemini 'Compare the two options in docs and report tradeoffs.'
hub team assign claude 'Implement the approved approach and run tests.'
```

Agents report completion with `hub team done 12 'Summary, files, tests, limitations'` using the assigned ID. Completing an assigned Claude task schedules a single Codex review when automatic delegation is enabled. A task in another agent's queue can progress while you continue a conversation. Do not mark unfinished work done. Pending work may be awaiting sign-in or a free agent. Queued and landed describe message delivery. Only done means a completion report was recorded. Check failed or uncertain deliveries before taking further action. Hub does not resend an uncertain message automatically.

## Usage and login

Today I/O counts known project input and output tokens. An asterisk marks partial coverage. Session I/O is a fallback from the managed Codex session. Cached input is a subset. Plan usage is account-wide when available. Unknown metrics are hidden.

For Google sign-in, choose Continue with Google for a personal account. If the browser stalls, use Ctrl+A then m or run `hub login --no-browser` in a shell. Hub copies the complete Google URL before terminal wrapping. After the copy confirmation, paste into your browser with Ctrl+V. If an empty Enterprise SSO form is visible, Ctrl+A then 2 opens the personal sign-in guide when signed out. The example ending in three dots is an input hint. Paste the code only in the Antigravity prompt.

## Work Chat

Press Ctrl+A then 4. Check the project folder above the prompt. Plain text starts a Build. A unanimous agreement creates assignments and immediately attempts delivery. Busy agents wait. The Hub prints job IDs and their delivery states. Use /status to check progress. Only done means the agent reported completion. The previous advisory round is never started on its own. A separate terminal session keeps the round alive when you switch agents. The cursor, border, selection and status label show the active view. Mint identifies Codex, blue Gemini, orange Claude and violet Work Chat.

| Command | Behavior |
| --- | --- |
| `/discuss question` | One sequential round of opinions |
| `/plan goal` | Negotiate a plan. Record agreement without starting work |
| Plain text or `/build goal` | Negotiate and enqueue work automatically on unanimous agreement |
| `/review material` | One round of findings and one round of peer checks on supplied material |
| `/vote options` | Independent replies, shown together after everyone votes |

Start each command and its prompt on one line. The roster is fixed for the round. Before enabling Claude, sign in and run `hub team claude on` in a shell in the project directory. Until then, only Codex and Gemini participate. Each turn uses a separate noninteractive CLI request with the shared project context. It can consume the provider's quota. Planning runs in a temporary directory. Paste the relevant material into Review. It does not automatically read a repository diff. Do not include secrets. The Gemini CLI receives its prompt as a command argument.

A proposal requires agreement on the same revision. A new proposal resets votes. Codex and Claude alternate who opens successive three-person rounds. Plan and Build have a five-turn limit per participant. At 15 turns with three agents or 10 with two, unresolved work stops. A red warning appears in the sidebar and status bar. Enter your own decision, for example

```text
/decide writer=codex Codex implements the parser. Claude checks the design. Gemini prepares test cases.
```

Use `writer=claude` for the other lead. Without a writer field, Claude writes when enabled, otherwise Codex. The original request remains part of the brief. Each agent must acknowledge the override and state its own assignment outside the debate budget. You may issue another /decide to correct the assignments. For Build, read these replies before typing `ruszajcie`. For Plan, use `/save` after a manual decision. This records the plan without dispatching work. While the saved plan is the latest round, `/build` alone starts those assignments without renegotiation. Use `/build goal` for a new request.

Build reserves task slots for both peer reviews when Codex and Claude are active. Reviews are released after primary assignments are marked done. A normal three-person Build can therefore use five of the twelve hourly task slots. The task queue and planning turn limit are separate. Agents must follow project instructions and report task completion. Parallel work permits one designated code writer.

Use `/history` for this round, `/status` for the queue, Ctrl+C to interrupt a turn, `/resume` to retry an interrupted turn or enqueue an agreed plan after clearing a blocker, and `/cancel` to abandon an unfinished discussion. Cancellation never rolls back submitted work. Previous rounds are stored locally in the project database. The next non-vote request gets a bounded recap of the previous completed round.

## Local Qwen helper

In Work Chat, type `/qwen Sort these items alphabetically ...` on a single line. This queues an isolated job outside the discussion. Read the full report with `/result 12` using the returned task ID. The sidebar shows the local helper status. A running planning round must finish first in this view. In a separate shell in the project use `hub team assign qwen "your text task"`, `hub team tasks` and `hub team result 12`.

The Hub sidebar processes jobs when Auto is on. The same hourly task budget applies. Only one local job runs at a time across projects. The helper receives the supplied text alone (up to 1200 characters), has no tools and cannot vote. It uses the installed Qwen3 4B Q4_K_M weights via llama.cpp in offline mode. The existing qwen command remains independent. Each job exits after producing up to 800 tokens. A failed or interrupted job is not automatically repeated.

The main agents can see statuses and the first 450 characters of each of the two latest reports in project context. That context may be sent to cloud providers during later project turns. Do not include private material you want to keep exclusively on this machine. Full results stay in the project database and are available on request. Treat generated content as untrusted data.

## Model presets

Click the model below a provider name or use Ctrl+A then v to edit the active chat. In Work Chat use `/model gpt`, `/model gemini`, `/model claude` or `/model` for the provider list. From any Hub view use Ctrl+A then / to get the Hub command prompt. The leading slash is already there. In a regular shell use `hub model` or `hub model gemini`. The shell command selects the current project or the most recent Hub project.

The defaults are GPT 6.1 Sol Medium, Claude Opus Medium and Gemini Helium High. Codex models come from the locally cached list. Gemini uses agy models, with local fallback choices if unavailable. Claude shows aliases, which may depend on your plan. Pick the model and then the reasoning level. Escape cancels. Direct commands in Work Chat include `/model gpt sol medium`, `/model claude opus medium`, `/model gemini helium high` and `/model gpt gpt-6.2-sol high`.

The sidebar displays the saved project preset. Work Chat applies it to the next turn. Agent Deck applies it on launch. When the CLI has a saved conversation, Hub requests an idle-only restart. A busy session, a menu or an unsent draft can defer the change. Inside an individual CLI, the native /model menu is independent and can temporarily override the preset. The Hub never reads or forwards your typed commands to detect such overrides.

## Work Chat recovery

Use `/status` for current assignments, time since the last change and recent outcomes. A warning after 15 minutes without a status change or milestone means check the agent. Work continues. Agents can post milestones with `hub team progress 12 "Running tests"`. When sending completion reports, include the assignment's exact `--ref` if supplied. Pending or closed tasks reject completion reports.

The sidebar checks delivery receipts again after a restart. A send interrupted for two minutes is marked uncertain. Hub never automatically resends uncertain work. Verify the agent and its delivery queue before resolving an ambiguous outcome.

| Work Chat command | Effect |
| --- | --- |
| `/retry 12` | Requeue a failed or interrupted task with a fresh attempt ID |
| `/cancel 12` | Cancel unsent work, a waiting review or a failed task |
| `/resolve 12 received` | Confirm independently verified receipt and wait for the report |
| `/resolve 12 undelivered` | Mark an uncertain or typed attempt failed only after verifying it cannot run. Then use /retry or /cancel |
| `/resolve 12 stopped` | Close tracking after independently stopping the agent and any queued delivery. This command cannot terminate a running process |
| `/summary` | Show the last closed build with agent reports and cancellations |

Standalone Claude reviews over the hourly limit wait in deferred state until a slot opens with Auto enabled. A completed report remains recorded. The sidebar must be running to process the queue in the background. The project database is upgraded in place on first launch.
