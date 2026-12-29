#!/usr/bin/env python3
"""AI Hub: terminal workspace and a local, read-only Agent Deck sidebar."""
import argparse
import curses
import datetime as dt
import json
import locale
import os
from pathlib import Path
import re
import shlex
import select
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT/'bin'))
import team
import room
import model_menu
import sqlite3

PROJECT = Path(os.environ.get('AI_HUB_PROJECT', team.DEFAULT)).resolve()
STATE = team.HOME / team.key(PROJECT)
RUNTIME = ROOT / '.runtime'
DECK = ROOT / 'bin/deck'
TMUX = '/opt/homebrew/bin/tmux'
SOCKET = 'ai-hub-terminal' + ('' if PROJECT == team.DEFAULT else '-' + team.key(PROJECT))
SESSION = 'hub'
BASE = 'http://127.0.0.1:8420'
PROVIDERS = [('codex', 'Codex', 'kod i kontrola'),
             ('antigravity', 'Gemini', 'materiały'),
             ('claude', 'Claude', 'Development'), ('room', 'Work Chat', 'Automatic work')]


def clean(value):
    return ''.join(c for c in str(value) if not unicodedata.category(c).startswith('C'))


def cells(value):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in value)


def clipped(value, width):
    text = clean(value)
    if cells(text) <= width:
        return text
    out = ''
    for c in text:
        if cells(out + c) > max(0, width - 1):
            break
        out += c
    return out + ('…' if width else '')


def compact(number):
    if number is None:
        return '—'
    if number >= 1000000:
        return f'{number / 1000000:.1f}M'
    if number >= 1000:
        return f'{number / 1000:.1f}k'
    return str(number)


def request(path):
    token = (RUNTIME / 'data/agent-deck/web-default-token').read_text().strip()
    req = urllib.request.Request(BASE + path, headers={'Authorization': 'Bearer ' + token})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=4) as response:
        raw = response.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError('odpowiedź panelu jest zbyt duża')
    return json.loads(raw)


def ensure_server():
    # The local stats service is optional. Agent control uses Deck directly.
    try:
        subprocess.run([sys.executable, str(ROOT / 'bin/panel.py'), '--no-open'],
                       check=True, capture_output=True, timeout=12)
    except (OSError, subprocess.SubprocessError):
        print('Stats unavailable. Continuing with Agent Deck.',file=sys.stderr)


def run_deck(*args):
    result = subprocess.run([str(DECK), *args], capture_output=True, text=True, timeout=12)
    if result.returncode:
        raise RuntimeError(clean(result.stderr.strip())[:160] or 'Polecenie Agent Deck nie powiodło się')
    return json.loads(result.stdout)


def tmux(*args, check=True, timeout=10):
    return subprocess.run([TMUX, '-L', SOCKET, *map(str, args)],
                          capture_output=True, text=True, check=check, timeout=timeout).stdout.strip()


def own_env():
    env = dict(os.environ)
    env.pop('TMUX', None)
    env.pop('TMUX_PANE', None)
    return env


def shell_command(*args):
    # zsh expands unquoted leading '=' even though POSIX shlex.quote leaves
    # it bare. tmux commonly invokes zsh on macOS, so quote every argv word.
    return ' '.join("'" + str(arg).replace("'", "'\\''") + "'" for arg in args)


def control_command(action, *args):
    return shell_command('/usr/bin/env', 'AI_HUB_PROJECT='+str(PROJECT), sys.executable, ROOT / 'bin/terminal_hub.py', action, *args)


def set_active(tool):
    STATE.mkdir(exist_ok=True)
    temporary = STATE / 'terminal-active.tmp'
    temporary.write_text(tool)
    temporary.replace(STATE / 'terminal-active')


def active_tool():
    try:
        return (STATE / 'terminal-active').read_text().strip()
    except OSError:
        return 'codex'


def find_session(tool):
    match = team.sessions(PROJECT).get(tool)
    if not match:
        raise RuntimeError('No matching session in this project. Reopen hub.')
    return match


def scoped_stats():
    report = request('/api/stats')
    report['sessions'] = [r for r in report.get('sessions', []) if r.get('project_path') == str(PROJECT)]
    return report


def attach_command(tool):
    if tool == 'room':
        # The discussion continues on its own socket while you view other agents.
        return shell_command('/usr/bin/env','-u','TMUX','-u','TMUX_PANE','TERM=xterm-256color',
                             TMUX,'-L',SOCKET+'-room','-f','/dev/null','new-session','-A',
                             '-s','chat','-c',PROJECT,control_command('room'))
    if tool == 'antigravity' and google_status() is False:
        return control_command('signin')
    session = find_session(tool)
    info = run_deck('session', 'show', session['id'], '--json')
    socket = info.get('tmux_socket_name', 'ai-hub') or 'ai-hub'
    target = info.get('tmux_session')
    if not target:
        raise RuntimeError('Session has no tmux target')
    if subprocess.run([TMUX, '-L', socket, 'has-session', '-t', '=' + target],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
        subprocess.run([str(DECK), 'session', 'start', session['id']], check=True, timeout=20,
                       stdout=subprocess.DEVNULL)
    subprocess.run([TMUX, '-L', socket, 'set-option', '-t', '=' + target, 'status', 'off'],
                   capture_output=True, timeout=5)
    # Only the attach client lives in our main pane. Replacing it never
    # terminates the agent process on Agent Deck's separate tmux server.
    return shell_command('/usr/bin/env', '-u', 'TMUX', '-u', 'TMUX_PANE',
                         'TERM=xterm-256color', TMUX, '-L', socket, 'attach-session', '-t', '=' + target)


AGY = Path.home() / '.local/bin/agy'


def google_status():
    try:
        result = subprocess.run([AGY, 'login', '--status'], env=own_env(), timeout=6,
                                capture_output=True, text=True)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode == 0:
        return True
    if 'not signed in' in (result.stdout + result.stderr).lower():
        return False
    return None


def empty_google_form(frame):
    # Never restart a chat or interrupt a partially entered code.
    lines = [line.strip().lower() for line in frame.splitlines() if line.strip()]
    if ('use enterprise sso' in lines and 'workforce identity federation url' in lines
            and '> https://auth.cloud.google/signin/locations/global/workforcepools/...' in lines
            and 'sign in with sso' in lines[-1] and 'back' in lines[-1]):
        return True
    return (any('paste' in line and 'authorization code' in line for line in lines)
            and 'authorization code...' in lines[-3:]
            and lines[-1:] == ['shift+up/down navigate'])


def pending_google_session():
    session = team.sessions(PROJECT).get('antigravity')
    if not session:
        return False  # No project session yet. Authentication itself succeeded.
    info = run_deck('session', 'show', session['id'], '--json')
    target = info.get('tmux_session')
    if target:
        frame = subprocess.run([TMUX, '-L', info.get('tmux_socket_name') or 'ai-hub',
                                'capture-pane', '-p', '-t', target + ':'],
                               capture_output=True, text=True, timeout=3)
        if frame.returncode == 0 and empty_google_form(frame.stdout):
            return session['id']
    return None


def copy_bytes(data):
    if not data:
        return False
    try:
        return subprocess.run(['/usr/bin/pbcopy'], input=data, timeout=5,
                              stderr=subprocess.DEVNULL).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def copy_login_line(line):
    # Only the complete URL printed by the local CLI. Never inspect terminal input.
    address = line.strip()
    if not re.fullmatch(rb'https://accounts\.google\.com/[!-~]+', address):
        return False
    if b'?' not in address or address.endswith(b'...'):
        return False
    return copy_bytes(address)


def manual_login():
    print('The Google link will be copied to your clipboard. Open it in Chrome.', flush=True)
    # agy owns stdin directly, including code entry. Pipe only its output so
    # terminal width and tmux wrapping cannot alter the URL before copying.
    command = [AGY, 'login', '--no-browser']
    deadline = time.monotonic() + 180
    with subprocess.Popen(command, env=own_env(), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as proc:
        pending = b''
        copied = False
        try:
            while True:
                left = deadline - time.monotonic()
                if left <= 0 or not select.select([proc.stdout], [], [], left)[0]:
                    raise subprocess.TimeoutExpired(command,180)
                block = os.read(proc.stdout.fileno(),8192)
                if not block:
                    break
                sys.stdout.buffer.write(block)
                sys.stdout.buffer.flush()
                if not copied:
                    pending += block
                    while b'\n' in pending and not copied:
                        line, pending = pending.split(b'\n',1)
                        if line.strip().startswith(b'https://accounts.google.com/'):
                            copied = copy_login_line(line)
                            print('\nFull Google link copied. Paste in Chrome with Cmd+V.'
                                  if copied else '\nCopy failed. Use the complete link above.',
                                  flush=True)
                    pending = pending[-32768:]
            proc.wait(timeout=max(0,deadline-time.monotonic()))
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()


def sign_in_guide():
    print('\n  GEMINI   /   Google sign-in\n')
    print('  Press Enter to copy a fresh Google link for Chrome.')
    print('  Paste it in Chrome with Cmd+V, then enter the code here.')
    print('  Ctrl+A then g opens the default browser instead.\n')
    print('  Enterprise SSO requires an organization-provided URL.')
    print('  A personal Google account does not need that URL.\n')
    while True:
        input('  Enter to start > ')
        try:
            google_login(True)
            return
        except (KeyboardInterrupt,RuntimeError,subprocess.SubprocessError) as exc:
            print('Sign-in interrupted.' if isinstance(exc, KeyboardInterrupt) else str(exc))


def google_login(no_browser=False):
    if google_status() is not True:
        print('Sign in with Google. Ctrl+C cancels.', flush=True)
        try:
            if no_browser:
                manual_login()
            else:
                subprocess.run([AGY, 'login'], env=own_env(), timeout=180)
        except subprocess.TimeoutExpired:
            print('Timed out. Checking sign-in status.')
        if google_status() is not True:
            raise RuntimeError('Sign-in not confirmed. Retry with hub login.')
    print('Signed in to Antigravity.', flush=True)
    ensure_server()
    try:
        pending = pending_google_session()
    except (RuntimeError,ValueError,OSError,subprocess.SubprocessError):
        print('Could not inspect Agent Deck. Reopen hub to connect Gemini.')
        return
    if pending is False:
        print('Open a project in hub, then press Ctrl+A followed by 2 for Gemini.')
        return
    if pending:
        subprocess.run([DECK, 'session', 'restart', pending, '--force'],
                       check=True, timeout=35, stdout=subprocess.DEVNULL)
    if subprocess.run([TMUX, '-L', SOCKET, 'has-session', '-t', '=' + SESSION],
                      capture_output=True).returncode == 0:
        switch('antigravity')
    print('Press Ctrl+A then 2 for Gemini.')


def switch(tool):
    if tool not in {p[0] for p in PROVIDERS}:
        raise ValueError('Unknown agent')
    command = attach_command(tool)
    pane = tmux('show-options', '-t', SESSION, '-v', '@hub-main')
    if not pane.startswith('%'):
        raise RuntimeError('Missing main pane')
    tmux('respawn-pane', '-k', '-t', pane, command)
    set_active(tool)
    accent(tool)
    tmux('select-pane', '-Z', '-t', pane)
    tmux('display-message', 'Active: ' + dict((p[0], p[1]) for p in PROVIDERS)[tool])


def resize():
    main = tmux('show-options', '-t', SESSION, '-v', '@hub-main')
    side = tmux('show-options', '-t', SESSION, '-v', '@hub-side')
    if tmux('display-message','-p','-t',main,'#{window_zoomed_flag}') == '1':
        return
    width = int(tmux('display-message', '-p', '-t', main, '#{window_width}'))
    # Two panes share the screen; the one-column separator is accounted for.
    tmux('resize-pane', '-t', side, '-x', max(8, round((width - 1) * .20)))


def toggle():
    main = tmux('show-options', '-t', SESSION, '-v', '@hub-main')
    tmux('resize-pane', '-Z', '-t', main)
    tmux('select-pane', '-t', main, '-Z')
    resize()


def popup():
    command = shell_command('/usr/bin/env', '-u', 'TMUX', '-u', 'TMUX_PANE', 'TERM=xterm-256color', DECK)
    tmux('display-popup', '-E', '-w', '95%', '-h', '95%', '-d', PROJECT, command, timeout=None)


def bind(key, command):
    tmux('bind-key', key, *command)


def accent(tool):
    color = room.COLORS[{'room':'team','antigravity':'gemini'}.get(tool,tool)]
    name = next(p[1] for p in PROVIDERS if p[0]==tool)
    tmux('set-option','-g','status-left-length','40')
    tmux('set-option','-g','status-left',' '+name+'  #{?window_zoomed_flag,[+ Show],[- Hide]} ')
    for option,value in [('status-left-style',f'bg={color},fg=#130d21,bold'),
                         ('pane-active-border-style','fg='+color),('cursor-colour',color),
                         ('copy-mode-selection-style',f'bg={color},fg=#130d21')]:
        tmux('set-option','-g',option,value)


def room_signal(attention):
    text = ('#[fg=#ff5252,bold] ⚠  Work Chat needs attention · Ctrl+A 4 #[default]' if attention
            else 'Ctrl+A  1/2/3 Agents   4 Work   b Sidebar   g Google   q Leave ')
    tmux('set-option','-g','status-right',text)


def apply_theme():
    # Keep the Hub readable even before the Ghostty window reloads its palette.
    styles = {
        'window-style': 'bg=#130d21,fg=#e0d6fa',
        'window-active-style': 'bg=#130d21,fg=#e0d6fa',
        'cursor-colour': '#ba98ff',
        'status-style': 'bg=#291b44,fg=#d9caf5',
        'status-left-style': 'bg=#462b75,fg=#faf6ff,bold',
        'pane-border-style': 'fg=#503972',
        'pane-active-border-style': 'fg=#8965c7',
        'message-style': 'bg=#462b75,fg=#faf6ff',
        'mode-style': 'bg=#593992,fg=#faf6ff',
        'copy-mode-selection-style': 'bg=#593992,fg=#faf6ff',
        'popup-style': 'bg=#1c132f,fg=#e0d6fa',
        'popup-border-style': 'fg=#a480e3',
    }
    for option, value in styles.items():
        tmux('set-option', '-g', option, value)


def create_workspace():
    ensure_server()
    existing = subprocess.run([TMUX, '-L', SOCKET, 'has-session', '-t', '=' + SESSION],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0
    if not existing:
        preferred = active_tool()
        main_command = attach_command(preferred)
        main = tmux('new-session', '-d', '-P', '-F', '#{pane_id}', '-s', SESSION,
                    '-x', '180', '-y', '46', '-c', PROJECT, main_command)
        side = tmux('split-window', '-h', '-p', '20', '-t', main,
                    '-P', '-F', '#{pane_id}', '-c', PROJECT,
                    control_command('sidebar'))
        tmux('set-option', '-t', SESSION, '@hub-main', main)
        tmux('set-option', '-t', SESSION, '@hub-side', side)
        set_active(preferred)
    tmux('set-option', '-g', 'default-terminal', 'xterm-256color')
    tmux('set-option', '-g', 'remain-on-exit', 'on')
    tmux('set-option', '-g', 'mouse', 'on')
    tmux('set-option', '-g', 'status', 'on')
    apply_theme()
    accent(active_tool())
    tmux('set-window-option', '-g', 'window-status-current-format', '')
    copy_command = control_command('copy')
    tmux('set-option', '-g', 'copy-command', copy_command)
    tmux('bind-key','-n','MouseDrag1Pane','copy-mode','-M','-t','=')
    for table in ('copy-mode','copy-mode-vi'):
        tmux('bind-key','-T',table,'MouseDragEnd1Pane','send-keys','-X','copy-pipe-and-cancel',copy_command)
    tmux('bind-key','-n','MouseDown1StatusLeft','run-shell','-b',control_command('toggle'))
    bind('b', ['run-shell','-b',control_command('toggle')])
    tmux('set-option', '-g', 'status-right-length', '160')
    room_signal(False)
    tmux('set-window-option', '-t', SESSION, 'window-size', 'latest')
    # The outer prefix is different from Agent Deck's inner tmux prefix.
    tmux('set-option', '-g', 'prefix', 'C-a')
    tmux('unbind-key', 'C-b', check=False)
    tmux('bind-key', 'C-a', 'send-prefix')
    for old_key in ['F1', 'F2', 'F3', 'F4', 'F6', 'F8']:
        tmux('unbind-key', '-n', old_key, check=False)
    for key, tool in [('1', 'codex'), ('2', 'antigravity'), ('3', 'claude'), ('4', 'room')]:
        bind(key, ['run-shell', '-b', control_command('switch', tool)])
    bind('/',['display-popup','-E','-w','62','-h','18','-d',PROJECT,control_command('model','prompt')])
    bind('v',['display-popup','-E','-w','56','-h','18','-d',PROJECT,control_command('model')])
    bind('m', ['display-popup', '-EE', '-w', '95%', '-h', '80%', '-d', PROJECT,
               control_command('login', '--no-browser')])
    bind('g', ['display-popup', '-EE', '-w', '90%', '-h', '75%', '-d', PROJECT,
               control_command('login')])
    bind('c', ['display-popup','-E','-w','85%','-h','80%','-d',PROJECT,
               control_command('context')])
    bind('d', ['run-shell', '-b', control_command('deck')])
    bind('Tab', ['select-pane', '-t', ':.+'])
    bind('r', ['run-shell', '-b', control_command('resize')])
    bind('q', ['detach-client'])
    tmux('set-hook', '-t', SESSION, 'client-resized', 'run-shell -b ' + shlex.quote(control_command('resize')))
    tmux('set-hook', '-t', SESSION, 'client-attached', 'run-shell -b ' + shlex.quote(control_command('resize')))
    version = '-'.join(str(Path(m).stat().st_mtime_ns) for m in (__file__,team.__file__,room.__file__))
    if existing and tmux('show-options','-qv','-t',SESSION,'@hub-version') != version:
        current = {} if active_tool()=='room' else find_session(active_tool())
        if current.get('tmux_session'):
            subprocess.run([TMUX,'-L',current.get('tmux_socket_name') or 'ai-hub','set-option','-t',
                            '='+current['tmux_session'],'status','off'], capture_output=True,timeout=5)
        side = tmux('show-options','-t',SESSION,'-v','@hub-side')
        tmux('respawn-pane','-k','-t',side,control_command('sidebar'))
    tmux('set-option','-t',SESSION,'@hub-version',version)
    resize()
    main = tmux('show-options', '-t', SESSION, '-v', '@hub-main')
    tmux('select-pane', '-Z', '-t', main)
    return {'session': SESSION, 'socket': SOCKET, 'active': active_tool(), 'sidebar_percent': 20}


def aggregate(report, tool):
    sessions = [s for s in report.get('sessions', []) if s.get('tool') == tool and not s.get('archived')]
    known = [s for s in sessions if s.get('usage', {}).get('known') and s.get('usage', {}).get('today') is not None]
    result = {'sessions': sessions, 'input': None, 'output': None, 'cache': None,
              'partial': bool(known) and len(known) != len(sessions)}
    if known:
        result['input'] = sum(s['usage']['today'].get('input', 0) for s in known)
        result['output'] = sum(s['usage']['today'].get('output', 0) for s in known)
        result['cache'] = sum(s['usage']['today'].get('cache_read', 0) + s['usage']['today'].get('cache_write', 0) for s in known)
    return result


def quota_for(accounts, tool):
    options = [a for a in accounts if a.get('harness') == tool and (a.get('default') or a.get('name') == 'default')]
    return options[0] if options else None


def native_meters(sessions):
    """Read only the managed sessions; never scan credentials or other accounts."""
    accounts, native = [], {}
    for row in sessions:
        tool = row.get('tool')
        if tool not in {'codex', 'claude'}:
            continue
        try:
            info = run_deck('session', 'show', row['id'], '--json')
        except Exception:
            continue
        if tool == 'codex':
            target = info.get('tmux_session')
            socket = info.get('tmux_socket_name') or 'ai-hub'
            if target:
                try:
                    frame = subprocess.run([TMUX, '-L', socket, 'capture-pane', '-p', '-t', target + ':'],
                                           capture_output=True, text=True, timeout=3).stdout
                    tail = '\n'.join(frame.rstrip().splitlines()[-24:])
                    matches = re.findall(r'(?m)^[ \t]*⚠[ \t]+(5h|7d) limit: (\d+(?:\.\d+)?)% left', tail)
                    if matches:
                        accounts.append({'harness': tool, 'default': True, 'source': 'terminal',
                                         'windows': [{'window': key, 'used_pct': 100-float(left)} for key, left in matches]})
                except subprocess.SubprocessError:
                    pass
            sid = info.get('codex_session_id', '')
            root = Path.home() / '.codex/sessions'
            if re.fullmatch(r'[0-9a-fA-F-]{36}', sid) and root.is_dir():
                # Session id is an exact managed id, not a path or glob supplied by a model.
                paths = list(root.rglob('*' + sid + '*.jsonl'))
                if len(paths) == 1:
                    path = paths[0].resolve()
                    if root.resolve() in path.parents:
                        try:
                            with path.open('rb') as f:
                                f.seek(max(0, path.stat().st_size - 2*1024*1024))
                                events = f.read().splitlines()
                            for line in reversed(events):
                                try:
                                    event = json.loads(line)
                                    payload = event.get('payload') or {}
                                    if event.get('type') == 'event_msg' and payload.get('type') == 'token_count':
                                        total = (payload.get('info') or {}).get('total_token_usage')
                                        if total:
                                            native[tool] = {'input': total.get('input_tokens'), 'output': total.get('output_tokens'),
                                                            'cache': total.get('cached_input_tokens'), 'scope': 'session'}
                                            break
                                except (ValueError, TypeError, AttributeError):
                                    continue
                        except OSError:
                            pass
    return accounts, native


class Feed:
    def __init__(self):
        self.lock = threading.Lock()
        self.report = {}
        self.accounts = []
        self.native = {}
        self.updated = 0
        self.error = ''
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.worker, daemon=True)

    def worker(self):
        report = {}
        memory = team.Team(PROJECT)
        local_job = None
        attention = None
        next_limits = 0
        while not self.stop.is_set():
            try:
                report = scoped_stats()
                with self.lock:
                    self.report, self.updated, self.error = report, time.time(), ''
            except Exception:
                try:
                    report = {'sessions':list(team.sessions(PROJECT).values())}
                except (RuntimeError, ValueError, OSError, subprocess.SubprocessError):
                    report = {}
                with self.lock:
                    self.report = report
                    self.error = 'Stats unavailable'
            if time.monotonic() >= next_limits:
                try:
                    try:
                        accounts = run_deck('limits', '--json').get('accounts', [])
                    except Exception:
                        accounts = []
                    fallback, native = native_meters(report.get('sessions', []))
                    native['antigravity'] = {'signed_in': google_status()}
                    accounts += [a for a in fallback if not quota_for(accounts, a['harness'])]
                    with self.lock:
                        self.accounts, self.native = accounts, native
                except Exception:
                    pass
                next_limits = time.monotonic() + 20
            try:
                memory.maintain()
                memory.reconcile()
                local=memory.db.execute("SELECT id,state FROM tasks WHERE owner='qwen' ORDER BY (state='running') DESC,(state='pending') DESC,id DESC LIMIT 1").fetchone()
                if (local and local['state'] in ('pending','running') and memory.enabled('auto')
                        and (local_job is None or local_job.poll() is not None)):
                    local_job=subprocess.Popen([sys.executable,ROOT/'bin/local_qwen.py',PROJECT],
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
                with self.lock:
                    self.native['qwen']=dict(local) if local else {}
                if memory.db.execute("SELECT 1 FROM tasks WHERE owner!='qwen' AND state='pending'").fetchone():
                    try:
                        memory.dispatch(team.sessions(PROJECT),maintained=True)
                    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                        with self.lock:
                            self.error='Check team delivery'
                pending=room.open_tasks(memory.db)
                latest=room.summary(memory.db)
                room_badge = room.badge(memory.db)
                if attention != room_badge[1]:
                    room_signal(room_badge[1])
                    attention = room_badge[1]
                count = memory.db.execute('SELECT count(*) FROM notes').fetchone()[0]
                with self.lock:
                    self.native['models']={who:model_menu.current(memory,who) for who in model_menu.DEFAULTS}
                    self.native['room'] = room_badge
                    self.native['summary'] = latest
                    self.native['team'] = (count, [dict(t) for t in pending], memory.enabled('auto'), memory.enabled('claude'))
            except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError):
                with self.lock:
                    self.error = 'Check team queue'
            self.stop.wait(5)

    def snapshot(self):
        with self.lock:
            return self.report, list(self.accounts), dict(self.native), self.updated, self.error


def bar(pct, width=12):
    if pct is None:
        return 'unknown'
    fill = round(max(0, min(100, pct)) / 100 * width)
    return '▰' * fill + '▱' * (width - fill) + f' {pct:.0f}%'


def sidebar_lines(report, accounts, active, width, now=None, native=None):
    now = now or time.time()
    native = native or {}
    count, tasks, auto, claude = native.get('team', (0, [], True, False))
    lines = [('AI HUB   [Hide]', 'title'), (PROJECT.name, 'normal'), ('▾ Hub model presets', 'muted'), ('', '')]
    for key, (tool, name, role) in enumerate(PROVIDERS, 1):
        heading = (f'{key}  {name}' + ('  ◀' if tool == active else ''), tool+('-active' if tool==active else ''))
        lines.append(heading)
        if tool=='room':
            label,attention = native.get('room',('Ready',False))
            lines.extend([(label,'alert' if attention else 'muted'),('', '')])
            continue
        who=model_menu.ALIASES[tool]
        pair=native.get('models',{}).get(who,model_menu.DEFAULTS[who])
        lines.append(('▾ '+model_menu.label(pair),'model-'+tool))
        data = aggregate(report, tool)
        items = data['sessions']
        status = next((s['status'] for s in items if s.get('status')=='running'),
                      items[0].get('status') if items else 'offline')
        if tool == 'antigravity' and native.get(tool, {}).get('signed_in') is False:
            lines.append(('Copy login: Ctrl+A, m', 'warn'))
        elif tool == 'claude' and not claude:
            lines.append(('Delegation off', 'muted'))
        else:
            lines.append((status or 'unknown', 'good' if status == 'running' else 'muted'))
        role = {'codex':'Review' if claude else 'Code + review','antigravity':'Research + routine','claude':'Development'}[tool]
        lines.append((role,'muted'))
        meter = native.get(tool, {})
        if data['input'] is not None:
            lines.append((f"Today I/O {compact(data['input'])}/{compact(data['output'])}" + (' *' if data['partial'] else ''), 'normal'))
        elif meter.get('input') is not None:
            lines.append((f"Session I/O {compact(meter['input'])}/{compact(meter['output'])}", 'normal'))
            lines.append((f"Cached input {compact(meter.get('cache'))}", 'muted'))
        account = quota_for(accounts, tool)
        if account and account.get('windows'):
            if account.get('source') == 'terminal':
                lines.append(('Plan usage', 'muted'))
            for window in account['windows'][:2]:
                label = window.get('window', '?')
                if window.get('expired'):
                    lines.append((f'{label}: expired', 'muted'))
                else:
                    pct = window.get('used_pct')
                    style = 'warn' if pct is not None and pct >= 80 else 'normal'
                    prefix = '~' if account.get('stale') else ''
                    lines.append((prefix + label + ' ' + bar(pct, max(3, min(10, width - 13))), style))
                    reset = window.get('resets_at')
                    if reset:
                        try:
                            remaining = max(0, int(dt.datetime.fromisoformat(reset.replace('Z', '+00:00')).timestamp() - now))
                            lines.append((f'Reset in {remaining // 3600}h {(remaining % 3600) // 60}m', 'muted'))
                        except (ValueError, TypeError):
                            pass
        lines.append(('', ''))
    helper=native.get('qwen') or {}
    label=f"#{helper['id']} {helper['state']}" if helper else 'On demand'
    lines += [('LOCAL HELPER','title'),('Qwen 3 4B · '+label,'warn' if helper.get('state') in ('failed','interrupted') else 'normal'),('', '')]
    lines += [('SHARED CONTEXT' ,'title'), (f'{count} notes · Auto ' + ('on' if auto else 'off'),'muted')]
    lines.append(('TASKS','title'))
    for r in tasks:
        lines.append((f"#{r['id']} {r['owner']} {r['state']} {r.get('minutes',0)}m",
                      'alert' if r.get('alert') else 'normal'))
        if r.get('detail'):
            lines.append(('  '+team.safe(r['detail']),'muted'))
    if native.get('summary'):
        lines.append(('LAST BUILD · /summary','title'))
        for line in native['summary'][1:]:
            lines.append((line,'muted'))
    if not tasks:
        lines.append(('No open tasks','muted'))
    return lines


def sidebar(stdscr):
    curses.curs_set(0)
    stdscr.timeout(300)
    curses.mousemask(curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED)
    curses.use_default_colors()
    styles = {}
    if curses.has_colors():
        for i, fg in enumerate([183, 189, 146, 147, 222], 1):
            curses.init_pair(i, fg if curses.COLORS >= 256 else [6, 7, 7, 2, 3][i-1], -1)
        curses.init_pair(6, 231 if curses.COLORS >= 256 else 7, 54 if curses.COLORS >= 256 else 4)
        styles = {'title': curses.color_pair(1) | curses.A_BOLD,
                  'active': curses.color_pair(6) | curses.A_BOLD,
                  'normal': curses.color_pair(2), 'muted': curses.color_pair(3),
                  'good': curses.color_pair(4), 'warn': curses.color_pair(5)}
        for i,(name,fg) in enumerate([('codex',80),('antigravity',75),('claude',209),('room',141)],7):
            color=fg if curses.COLORS>=256 else [6,4,3,5][i-7]
            curses.init_pair(i,color,-1)
            curses.init_pair(i+4,0,color)
            styles[name]=curses.color_pair(i)|curses.A_BOLD
            styles['model-'+name]=curses.color_pair(i)
            styles[name+'-active']=curses.color_pair(i+4)|curses.A_BOLD
        curses.init_pair(15,196 if curses.COLORS>=256 else 1,-1)
        styles['alert']=curses.color_pair(15)|curses.A_BOLD
    feed = Feed()
    feed.thread.start()
    scroll = 0
    message = ''
    try:
        while True:
            report, accounts, native, updated, error = feed.snapshot()
            height, width = stdscr.getmaxyx()
            all_lines = sidebar_lines(report, accounts, active_tool(), width - 2, native=native)
            if error:
                all_lines += [('', ''), (error, 'warn'), ('Data may be stale', 'warn')]
            footer = ['Ctrl+A → 1/2/3/4 switch', 'Ctrl+A → v Model · c Context',
                      ('Updated ' + time.strftime('%H:%M:%S', time.localtime(updated))) if updated else 'Connecting…']
            attention=native.get('room',('',False))[1]
            if attention:
                footer[0]='⚠  Work Chat · Ctrl+A 4'
            body_height = max(1, height - 4)
            scroll = min(max(0, scroll), max(0, len(all_lines) - body_height))
            stdscr.erase()
            for y, (value, style) in enumerate(all_lines[scroll:scroll + body_height]):
                try:
                    stdscr.addstr(y, 1 if width > 3 else 0, clipped(value, max(0, width - 2)), styles.get(style, 0))
                except curses.error:
                    pass
            for i, value in enumerate(footer):
                try:
                    stdscr.addstr(height - 3 + i, 1, clipped(value, max(0, width - 2)), styles.get('alert' if attention and i==0 else 'muted', 0))
                except curses.error:
                    pass
            if message:
                try:
                    stdscr.addstr(max(0, height - 4), 1, clipped(message, max(0, width - 2)), styles.get('warn', 0))
                except curses.error:
                    pass
            stdscr.refresh()
            key = stdscr.getch()
            if key == curses.KEY_MOUSE:
                try:
                    _, x, y, _, event = curses.getmouse()
                    if 0 <= y < body_height and y+scroll < len(all_lines):
                        label = all_lines[y+scroll][0]
                        style=all_lines[y+scroll][1]
                        if style.startswith('model-'):
                            tmux('display-popup','-E','-w','56','-h','18','-d',PROJECT,
                                 control_command('model',style[6:]),timeout=None)
                            tmux('select-pane','-Z','-t',tmux('show-options','-t',SESSION,'-v','@hub-main'))
                        elif label.startswith('AI HUB'):
                            toggle()
                        elif re.match(r'^[1234]  ', label):
                            key = ord(label[0])
                except curses.error:
                    pass
            if key in (ord('j'), curses.KEY_DOWN):
                scroll += 1
            elif key in (ord('k'), curses.KEY_UP):
                scroll = max(0, scroll - 1)
            elif key in (ord('1'), ord('2'), ord('3'), ord('4')):
                subprocess.Popen([sys.executable, __file__, 'switch', PROVIDERS[key - ord('1')][0]],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            elif key == ord('q'):
                message = 'Ctrl+A, Tab: return to chat'
    finally:
        feed.stop.set()
        feed.thread.join(timeout=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['model','room','signin','copy','context', 'toggle', 'login', 'launch', 'prepare', 'sidebar', 'switch', 'resize', 'deck', 'snapshot'])
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('tool', nargs='?')
    args = parser.parse_args()
    if args.action == 'login' and not os.getenv('AI_HUB_PROJECT'):
        cwd = Path.cwd()
        paths = team.recent()
        match = next((p for p in (cwd,*cwd.parents) if p in paths), paths[0])
        os.execve(sys.executable,[sys.executable,*sys.argv],dict(os.environ,AI_HUB_PROJECT=str(match)))
    if args.action == 'launch' and not os.getenv('AI_HUB_PROJECT'):
        path = team.choose()
        team.provision(path)
        os.execve(sys.executable, [sys.executable,__file__,'launch'],
                  dict(os.environ, AI_HUB_PROJECT=str(path)))
    if args.action == 'model':
        tool=args.tool or active_tool()
        try:
            if tool=='prompt':
                print('Hub commands · /model [gpt | gemini | claude]')
                print('Example · /model gpt sol medium')
                line=input('/').strip().lstrip('/').strip()
                if not line:
                    return
                verb,_,arg=line.partition(' ')
                if verb.lower()!='model':
                    raise ValueError('Unknown Hub command. Use /model.')
                tool=arg.strip() or active_tool()
            message=model_menu.command(team.Team(PROJECT),'' if tool=='room' else tool)
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            message=clean(exc)[:160]
        tmux('display-message','-d','5000',message)
    elif args.action == 'room':
        subprocess.run([TMUX,'-L',SOCKET+'-room','set-option','-t','chat','status','off'],check=True)
        room.run(team.Team(PROJECT))
    elif args.action == 'copy':
        copied = copy_bytes(sys.stdin.buffer.read())
        tmux('display-message','-d','1400','Copied to clipboard' if copied else 'Clipboard copy failed',check=False)
    elif args.action == 'signin':
        sign_in_guide()
    elif args.action == 'context':
        text = team.Team(PROJECT).context()
        subprocess.run(['/usr/bin/less','-X'],input='\n'.join(clean(x) for x in text.splitlines()),text=True)
    elif args.action == 'toggle':
        toggle()
    elif args.action in {'launch', 'prepare'}:
        result = create_workspace()
        if args.action == 'prepare':
            print(json.dumps(result))
        else:
            os.execve(TMUX, [TMUX, '-L', SOCKET, 'attach-session', '-t', '=' + SESSION], own_env())
    elif args.action == 'login':
        google_login(args.no_browser)
    elif args.action == 'switch':
        switch(args.tool)
    elif args.action == 'resize':
        resize()
    elif args.action == 'deck':
        popup()
    elif args.action == 'sidebar':
        locale.setlocale(locale.LC_ALL, '')
        curses.wrapper(sidebar)
    elif args.action == 'snapshot':
        report = scoped_stats()
        for text, _ in sidebar_lines(report, [], active_tool(), 38):
            print(text)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        sys.exit(130)
    except (RuntimeError, ValueError, OSError, sqlite3.Error, subprocess.SubprocessError) as exc:
        message = clean(exc)[:200]
        if os.environ.get('TMUX'):
            try:
                tmux('display-message', message)
            except Exception:
                pass
        print(message, file=sys.stderr)
        sys.exit(1)
