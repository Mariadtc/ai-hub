"""Initialize clean settings on first install without importing a Mac profile."""
import json
from pathlib import Path
import sys

def configure(root):
    path=root/'.runtime/config/agent-deck/config.toml'
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        return
    q=lambda p: json.dumps(str(p),ensure_ascii=False)
    with path.open('x') as out:
        out.write(f'''default_tool = "codex"
default_path = {q(root/'workspace')}
theme = "dark"
group_sort = "attention"
[claude]
command = {q(root/'bin/providers/claude')}
dangerous_mode = false
hooks_enabled = false
statusline_feed = false
[codex]
command = {q(root/'bin/providers/codex')}
yolo_mode = false
[antigravity]
command = "agy"
[launch]
context_level = "primer"
fanout_hint = false
[tmux]
socket_name = "ai-hub"
[updates]
check_enabled = false
manage_timer = false
[telemetry]
disabled = true
[security]
auto_trust_folders = false
''')

if __name__=='__main__':
    configure(Path(sys.argv[1]).resolve())
