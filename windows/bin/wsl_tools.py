"""Resolve Linux CLIs without falling through to Windows npm shims."""
import os
from pathlib import Path
import re
import shutil
import subprocess


def linux_tool(name):
    for folder in os.environ.get('PATH','').split(os.pathsep):
        if not folder or not os.path.isabs(folder):
            continue
        path = Path(folder)/name
        if re.match(r'^/mnt/[a-zA-Z]/',str(path.resolve())):
            continue
        if path.is_file() and os.access(path, os.X_OK):
            return str(path)
    return '/usr/bin/'+name


def copy_windows(data):
    if not data:
        return False
    clip = shutil.which('clip.exe') or '/mnt/c/Windows/System32/clip.exe'
    try:
        # Windows clip.exe consumes UTF-16LE on its standard input.
        content = data.decode('utf-8').encode('utf-16le')
        return subprocess.run([clip], input=content, timeout=5,
                              stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return False


def project_path(raw):
    """Allow paths pasted from Explorer as well as native WSL paths."""
    raw=raw.strip().strip('"')
    if re.match(r'^[A-Za-z]:[\\/]',raw):
        raw=subprocess.check_output(['/usr/bin/wslpath','-u',raw],text=True,timeout=5).rstrip('\n')
    return Path(raw).expanduser().resolve()
