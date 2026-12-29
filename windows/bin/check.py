"""Non-billable readiness checks for Windows Terminal on WSL."""
import platform
import shutil
import subprocess
import sys
import os
from pathlib import Path
from wsl_tools import linux_tool

root=Path(__file__).resolve().parents[1]
errors=[]
def check(name,good,required=True):
    if not good and required:
        errors.append(name)
    if '--quiet' not in sys.argv or (required and not good):
        print(('OK    ' if good else 'NEED  ' if required else 'OPTIONAL  ')+name)

check('Linux x64 under WSL 2', platform.machine()=='x86_64' and 'microsoft' in platform.release().lower())
check('Python 3.10+',sys.version_info>=(3,10))
for cmd in ['tmux','less','codex','agy','claude','llama-completion']:
    check(cmd,os.access(linux_tool(cmd), os.X_OK),cmd in ('tmux','less','codex'))
check('Windows clipboard',shutil.which('clip.exe') or Path('/mnt/c/Windows/System32/clip.exe').is_file(),False)
try:
    proc=subprocess.run([root/'bin/deck','list','--json'],capture_output=True,timeout=15)
    check('Agent Deck profile',proc.returncode==0)
    if proc.returncode and '--quiet' not in sys.argv:
        print(proc.stderr.decode(errors='replace')[:250])
except (OSError,subprocess.TimeoutExpired):
    check('Agent Deck binary',False)
if errors:
    sys.exit('Fix missing requirements, then run hub --check.')
if '--quiet' not in sys.argv:
    print('Local checks passed. Work Chat needs both codex and agy signed in. Accounts were not contacted.')
