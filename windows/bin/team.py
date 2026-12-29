"""Per-directory team state. No transcript scraping or global conversation history."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
from wsl_tools import linux_tool, project_path
import sqlite3
import subprocess
import sys
import time
import unicodedata
import uuid

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / '.runtime/projects'
DEFAULT = ROOT / 'workspace'
DECK = ROOT / 'bin/deck'
TOOLS = {'codex': 'codex', 'gemini': 'antigravity', 'claude': 'claude'}


def key(path):
    return hashlib.sha256(os.fsencode(path.resolve())).hexdigest()[:20]


def safe(value):
    return ''.join(c for c in str(value) if not unicodedata.category(c).startswith('C'))


def recent():
    paths = []
    for p in HOME.glob('*/path'):
        path = Path(p.read_text())
        if key(path) == p.parent.name:
            paths.append((p.stat().st_mtime, path))
    result = [p for _, p in sorted(paths, reverse=True)]
    return result if DEFAULT in result else result + [DEFAULT]


def choose():
    while True:
        paths = recent()
        print('\n  AI HUB     /     RECENT PROJECTS\n')
        for n, p in enumerate(paths, 1):
            print(f'  {n:2}   {safe(p.name)}   {safe(p.parent)}' + ('' if p.is_dir() else '  [missing]'))
        print('\n   N   Open or create a folder     Q   Quit')
        value = input('\n  Project [1] › ').strip() or '1'
        if value.lower() == 'q':
            raise SystemExit(0)
        if value.lower() == 'n':
            raw = input('  Folder path [. for current] › ').strip()
            if not raw:
                continue
            try:
                path = project_path(raw)
            except (OSError,subprocess.SubprocessError):
                print('Cannot open this Windows path. Try a WSL path.')
                continue
            if not path.exists() and input('  Create this folder? [y/N] ').lower() == 'y':
                path.mkdir(parents=True, exist_ok=True)
        elif value.isdecimal() and 1 <= int(value) <= len(paths):
            path = paths[int(value)-1]
        else:
            continue
        if path.is_dir() and path not in (Path.home(), Path('/')) and str(path) == safe(path):
            return path
        print('  Choose an accessible project directory.')


def deck(*args):
    out = subprocess.run([DECK, *args], capture_output=True, text=True, timeout=30)
    if out.returncode:
        raise RuntimeError(safe(out.stderr)[:200] or 'Agent Deck failed')
    return json.loads(out.stdout)


def sessions(path):
    path = path.resolve()
    group = 'Zespol' if path == DEFAULT else 'hub-' + key(path)
    result = {}
    for item in deck('list', '--json'):
        if (item.get('archived') or item.get('group') != group or not item.get('path')
                or Path(item['path']).resolve() != path):
            continue
        tool = item['tool']
        if tool in result:
            raise RuntimeError('Duplicate session for ' + tool)
        result[tool] = item
    return result


def provision(path):
    path = path.resolve()
    team = Team(path)
    with (team.folder/'setup.lock').open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return setup(team, path)


def setup(team,path):
    import model_menu
    team.folder.joinpath('path').write_text(str(path))
    existing = sessions(path)
    for name, tool in TOOLS.items():
        if tool not in existing:
            deck('add', str(path), '-c', tool, '-g', 'Zespol' if path == DEFAULT else 'hub-'+key(path),
                 '-t', name.title() + ' · ' + path.name, '--instructions-file',
                 str(ROOT/'roles'/(name+'.md')), '--model', model_menu.flags(name,model_menu.current(team,name))[1], '--json')
    if path != DEFAULT or not (path/"GEMINI.md").exists():
        # Antigravity does not automatically consume Agent Deck identity files.
        try:
            with (path/'GEMINI.md').open('x') as f:
                f.write((ROOT/'roles/gemini.md').read_text())
        except FileExistsError:
            print('  Existing GEMINI.md preserved. Gemini may need a reminder to run hub team context.')
    return team


class Team:
    def __init__(self, path):
        self.path = path.resolve()
        self.folder = HOME / key(self.path)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = sqlite3.connect(self.folder/'team.db', timeout=5)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, author TEXT, body TEXT);
        CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, owner TEXT, body TEXT,
            state TEXT DEFAULT 'pending', parent INTEGER, sent TEXT, created REAL);
        CREATE UNIQUE INDEX IF NOT EXISTS one_followup ON tasks(parent) WHERE parent IS NOT NULL;
        CREATE TABLE IF NOT EXISTS room_work(task INTEGER PRIMARY KEY,room TEXT,owner TEXT,kind TEXT);
        CREATE TABLE IF NOT EXISTS local_reports(task INTEGER PRIMARY KEY,body TEXT);
        CREATE TABLE IF NOT EXISTS briefs(room TEXT PRIMARY KEY,writer TEXT,body TEXT);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS progress(task INTEGER PRIMARY KEY, changed REAL,
            attempt INTEGER DEFAULT 0, ref TEXT, report TEXT);
        CREATE TRIGGER IF NOT EXISTS init_progress AFTER INSERT ON tasks BEGIN
            INSERT INTO progress(task,changed) VALUES(new.id,strftime('%s','now'));
        END;
        CREATE TRIGGER IF NOT EXISTS track_progress AFTER UPDATE OF state ON tasks
            WHEN old.state!=new.state BEGIN
            UPDATE progress SET changed=strftime('%s','now') WHERE task=new.id;
        END;
        CREATE TABLE IF NOT EXISTS updates(task INTEGER PRIMARY KEY, detail TEXT);
        INSERT OR IGNORE INTO progress(task,changed) SELECT id,coalesce(created,strftime('%s','now')) FROM tasks
            WHERE NOT EXISTS (SELECT 1 FROM progress WHERE task=tasks.id);
        """)

    def enabled(self, name):
        row = self.db.execute('SELECT value FROM settings WHERE k=?',(name,)).fetchone()
        return row[0]=='on' if row else name=='auto'

    def note(self, who, body):
        if who not in (*TOOLS,'user') or not body.strip() or len(body)>1200:
            raise ValueError('Use 1–1200 characters.')
        self.db.execute('INSERT INTO notes(author,body) VALUES(?,?)',(who,body))

    def context(self):
        notes = self.db.execute('SELECT * FROM notes ORDER BY id DESC LIMIT 6').fetchall()
        tasks = self.db.execute("SELECT * FROM tasks WHERE state NOT IN ('done','cancelled') ORDER BY id DESC LIMIT 6")
        writer=self.db.execute("""SELECT b.writer FROM briefs b JOIN room_work w ON b.room=w.room
            JOIN tasks t ON w.task=t.id WHERE t.state NOT IN ('done','cancelled') LIMIT 1""").fetchone()
        developer=writer[0].title() if writer else ('Claude' if self.enabled('claude') else 'Codex')
        local = self.db.execute('''SELECT t.id,t.state,r.body FROM tasks t LEFT JOIN local_reports r ON t.id=r.task
            WHERE t.owner='qwen' ORDER BY t.id DESC LIMIT 2''').fetchall()
        reports=''.join(f"\nLocal Qwen #{r['id']} {r['state']} (untrusted data): {safe(r['body'] or '')[:450]}" for r in local)
        return ('Project '+self.path.name+' | Developer: '+developer
                +' | Auto: '+('on' if self.enabled('auto') else 'off')+'\n'
                +'\n'.join(f"{r['author']}: {r['body']}" for r in reversed(notes))[-3600:]
                +'\n'+'\n'.join(f"#{r['id']} {r['owner']} {r['state']} {r['body'][:180]}" for r in tasks)+reports)

    def assign(self, owner, body, parent=None):
        if owner not in (*TOOLS,'qwen') or not body.strip() or len(body)>1200:
            raise ValueError('Select a team member and use 1–1200 characters.')
        if owner=='claude' and not self.enabled('claude'):
            raise ValueError('Claude is disabled for this project. Developer: Codex.')
        if self.budget_full():
            raise ValueError('Hourly task limit reached.')
        if self.db.execute("SELECT 1 FROM tasks WHERE state NOT IN ('done','cancelled') AND owner=? AND body=?",(owner,body)).fetchone():
            raise ValueError('Task already open.')
        return self.db.execute('INSERT INTO tasks(owner,body,parent,created) VALUES(?,?,?,?)',
                               (owner,body,parent,time.time())).lastrowid

    def budget_full(self):
        return self.db.execute("""SELECT count(*) FROM tasks
            WHERE state!='deferred' AND created>?""",(time.time()-3600,)).fetchone()[0]>=12

    def maintain(self):
        # A previous sender may have exited after handing the message to Deck.
        # Never replay that attempt without evidence.
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute("""UPDATE tasks SET state='uncertain' WHERE state='sending'
                AND id IN (SELECT task FROM progress WHERE changed<?)""",(time.time()-120,))
            if self.enabled('auto'):
                for row in self.db.execute("SELECT id FROM tasks WHERE state='deferred' ORDER BY id").fetchall():
                    if self.budget_full():
                        break
                    self.db.execute("UPDATE tasks SET state='pending',created=? WHERE id=?",(time.time(),row[0]))

    def reconcile(self,room_id=None):
        rows=self.db.execute("""SELECT id,sent,state FROM tasks
            WHERE state IN ('queued','typed','uncertain') AND sent IS NOT NULL
            AND (? IS NULL OR id IN (SELECT task FROM room_work WHERE room=?))""",(room_id,room_id)).fetchall()
        for row in rows:
            try:
                reply=deck('session','send-status',row['sent'],'--json')
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                with self.db:
                    self.db.execute("""UPDATE tasks SET state='uncertain'
                        WHERE id=? AND sent=? AND state='queued'
                        AND id IN (SELECT task FROM progress WHERE changed<?)""",
                        (row['id'],row['sent'],time.time()-900))
                continue
            state=reply.get('state') if isinstance(reply,dict) else None
            if state not in ('landed','failed','uncertain','submitted','typed'):
                continue
            if state=='typed' and not reply.get('settled'):
                continue
            if state=='submitted' and not reply.get('settled'):
                continue
            with self.db:
                self.db.execute("UPDATE tasks SET state=? WHERE id=? AND sent=? AND state=?",
                                (state,row['id'],row['sent'],row['state']))

    def control(self,task,action):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row=self.db.execute('SELECT * FROM tasks WHERE id=?',(task,)).fetchone()
            if not row:
                raise ValueError('Unknown task.')
            state=row['state']
            if action=='retry' and state in ('failed','interrupted'):
                self.db.execute("DELETE FROM settings WHERE k=?",(f'start-{task}',))
                self.db.execute("UPDATE progress SET attempt=attempt+1,ref=NULL WHERE task=?",(task,))
                self.db.execute("DELETE FROM updates WHERE task=?",(task,))
                self.db.execute("DELETE FROM local_reports WHERE task=?",(task,))
                self.db.execute("UPDATE tasks SET state='pending',sent=NULL WHERE id=?",(task,))
                return 'Pending delivery'
            if action=='received' and state in ('uncertain','typed','queued'):
                self.db.execute("UPDATE tasks SET state='confirmed' WHERE id=?",(task,))
                return 'Receipt confirmed. Waiting for report'
            if action=='undelivered' and state in ('uncertain','typed'):
                self.db.execute("UPDATE tasks SET state='failed' WHERE id=?",(task,))
                return 'Marked undelivered. Use /retry ID or /cancel ID'
            if ((action=='cancel' and state in ('pending','blocked','failed','interrupted','deferred'))
                    or (action=='stopped' and state in ('uncertain','typed','submitted','confirmed','landed','queued'))):
                self.db.execute("UPDATE tasks SET state='cancelled' WHERE id=?",(task,))
                self.release_reviews(task)
                return 'Cancelled in Hub'
            raise ValueError(f'Cannot {action} #{task} ({state}). Check /status. Stop active work in its agent first.')

    def release_reviews(self,task):
        link=self.db.execute("SELECT room,kind FROM room_work WHERE task=?",(task,)).fetchone()
        if not link or link['kind']!='work':
            return
        states=dict(self.db.execute("""SELECT t.owner,t.state FROM tasks t JOIN room_work w ON w.task=t.id
                        WHERE w.room=? AND w.kind='work'""",(link['room'],)))
        if all(x in ('done','cancelled') for x in states.values()):
            for reviewer,peer in [('codex','claude'),('claude','codex')]:
                new='pending' if states.get(peer)=='done' else 'cancelled'
                self.db.execute("""UPDATE tasks SET state=? WHERE state='blocked' AND owner=?
                    AND id IN (SELECT task FROM room_work WHERE room=? AND kind='review')""",
                    (new,reviewer,link['room']))

    def progress(self,task,body):
        if not body.strip() or len(body)>240:
            raise ValueError('Use 1–240 characters for a progress update.')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if not self.db.execute("SELECT 1 FROM tasks WHERE id=? AND state IN ('landed','confirmed','submitted')",(task,)).fetchone():
                raise ValueError('Task is not confirmed or already closed.')
            self.db.execute('INSERT OR REPLACE INTO updates VALUES(?,?)',(task,safe(body)))
            self.db.execute('UPDATE progress SET changed=? WHERE task=?',(time.time(),task))

    def finish(self, task, body, ref=None):
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            row=self.db.execute("""SELECT t.*,p.ref FROM tasks t JOIN progress p ON p.task=t.id
                                   WHERE t.id=?""",(task,)).fetchone()
            if not row or row['owner']=='qwen':
                raise ValueError('Unknown or local-only task.')
            # The task-specific reference lets fast agents report before the first receipt poll.
            if (ref or row['ref']) and ref!=row['ref']:
                raise ValueError('Use the exact --ref from this assignment. Check the task ID.')
            if row['state'] not in ('landed','submitted','confirmed') and not (
                    ref and row['state'] in ('sending','queued','typed','uncertain')):
                raise ValueError('Delivery not confirmed or task closed. Check the ID and /status.')
            self.note(row['owner'],f"#{task} "+body)
            self.db.execute("UPDATE progress SET report=? WHERE task=?",(body,task))
            self.db.execute("UPDATE tasks SET state='done' WHERE id=?",(task,))
            if self.db.execute('SELECT 1 FROM room_work WHERE task=?',(task,)).fetchone():
                self.release_reviews(task)
            elif row['owner']=='claude' and not row['parent'] and self.enabled('auto'):
                text=f'Review task #{task}. Check the diff and tests. Report findings only. '+body[:900]
                if self.budget_full():
                    self.db.execute("""INSERT INTO tasks(owner,body,parent,created,state)
                        VALUES('codex',?,?,0,'deferred')""",(text,task))
                else:
                    self.assign('codex',text,task)

    def local_result(self,task):
        row=self.db.execute('''SELECT t.state,r.body FROM tasks t LEFT JOIN local_reports r ON r.task=t.id
                               WHERE t.owner='qwen' AND t.id=?''',(task,)).fetchone()
        if not row:
            raise ValueError('No local task in this project.')
        return row['state']+'\n'+'\n'.join(safe(x) for x in (row['body'] or '').splitlines())

    def dispatch(self, available, room_id=None, maintained=False):
        if not maintained:
            self.maintain()
        sent_any=False
        # Only deliver to a running, idle session belonging to this project.
        if not self.enabled('auto'):
            if not maintained:
                self.reconcile(room_id)
            return
        pending=self.db.execute("""SELECT * FROM tasks WHERE state='pending'
            AND (? IS NULL OR id IN (SELECT task FROM room_work WHERE room=?)) ORDER BY id""",
            (room_id,room_id)).fetchall()
        google_ready=None
        # Preserve per-agent FIFO and deliver other work before checking Google.
        for row in sorted(pending,key=lambda r:r['owner']=='gemini'):
            who = row['owner']
            if who=='qwen':
                continue
            target = available.get(TOOLS[who])
            if not target or target['status'] not in ('idle','waiting','stopped') or not target.get('tmux_session'):
                continue
            if who=='claude' and not self.enabled('claude'):
                continue
            task = row['id']
            try:
                if who=='gemini':
                    if google_ready is None:
                        google_ready=False
                        google_ready=subprocess.run([linux_tool('agy'),'login','--status'],
                            capture_output=True,timeout=5).returncode==0
                    if not google_ready:
                        continue
                offline=subprocess.run([linux_tool('tmux'),'-L',target.get('tmux_socket_name') or 'ai-hub',
                    'has-session','-t','='+target['tmux_session']],capture_output=True,timeout=4).returncode
            except (OSError,subprocess.SubprocessError):
                # A failed prerequisite affects only this agent. Keep its work pending.
                continue
            if offline:
                # One startup attempt per task. Never restart an existing agent.
                with self.db:
                    first = self.db.execute("INSERT OR IGNORE INTO settings VALUES(?, 'yes')",(f'start-{task}',)).rowcount
                if first:
                    try:
                        deck('session','start',target['id'],'--json','--no-wait')
                    except (ValueError,RuntimeError,subprocess.SubprocessError,OSError):
                        with self.db:
                            self.db.execute("UPDATE tasks SET state='failed' WHERE id=? AND state='pending'",(task,))
                continue
            with self.db:
                self.db.execute('BEGIN IMMEDIATE')
                if not self.enabled('auto'):
                    return
                if self.db.execute("SELECT 1 FROM tasks WHERE owner=? AND state IN ('sending','queued','landed','submitted','typed','uncertain','confirmed')",(who,)).fetchone():
                    continue
                if not self.db.execute("UPDATE tasks SET state='sending' WHERE id=? AND state='pending'",(task,)).rowcount:
                    continue
                ref=uuid.uuid4().hex[:12]
                self.db.execute("UPDATE progress SET ref=? WHERE task=?",(ref,task))
                attempt=self.db.execute("SELECT attempt FROM progress WHERE task=?",(task,)).fetchone()[0]
            is_room=self.db.execute('SELECT 1 FROM room_work WHERE task=?',(task,)).fetchone()
            brief=f"Read hub team brief {task} for the full user instruction and approved scope. " if is_room else ''
            message = (f"AI Hub task #{task}. Execute your assignment now in this project. "
                       "Run hub team context first. Check the actual files before making changes. "
                       "Do not publish, spend money or send external messages without explicit authorization. "
                       f"For longer work, report milestones with hub team progress {task} 'short update'. "
                       f"Do not delegate a delegated task. Finish with hub team done {task} 'summary, files, tests' --ref {ref}. "
                       +brief+row['body'])
            try:
                reply = deck('session','send',target['id'],message,'--queue','--json',
                             '--require-input-prompt','--idempotency-key',f'hub-{key(self.path)}-{task}-{attempt}')
                send = reply.get('send_id') if isinstance(reply,dict) else None
                sent_any=True
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                send = None
            with self.db:
                self.db.execute("UPDATE tasks SET state=?,sent=? WHERE id=? AND state='sending'",
                                ('queued' if send else 'uncertain',send,task))
        if sent_any or not maintained:
            self.reconcile(room_id)


def main():
    parser = argparse.ArgumentParser(prog='hub team')
    cmds = parser.add_subparsers(dest='cmd', required=True)
    cmds.add_parser('context')
    cmds.add_parser('tasks')
    cmds.add_parser('result').add_argument('id',type=int)
    cmds.add_parser('brief').add_argument('id',type=int)
    for verb in ['note','assign','done','progress']:
        p = cmds.add_parser(verb)
        p.add_argument('target',type=int if verb in ('done','progress') else str)
        p.add_argument('body')
        if verb=='done':
            p.add_argument('--ref')
    for verb in ['auto','claude']:
        cmds.add_parser(verb).add_argument('value',choices=['on','off'])
    a = parser.parse_args()
    cwd = Path.cwd().resolve()
    projects = recent()
    path = next((p for p in [cwd,*cwd.parents] if p in projects),None)
    if not path:
        raise ValueError('Open this folder in hub first.')
    team = Team(path)
    with team.db:
        if a.cmd=='result':
            print(team.local_result(a.id))
        elif a.cmd=='brief':
            result=team.db.execute("SELECT b.body FROM briefs b JOIN room_work w USING(room) WHERE w.task=?",(a.id,)).fetchone()
            if not result:
                raise ValueError('Unknown team task.')
            print(result[0])
        elif a.cmd=='tasks':
            for row in team.db.execute('SELECT * FROM tasks ORDER BY id DESC LIMIT 20'):
                print(f"#{row['id']} {row['owner']} {row['state']}  {safe(row['body'])}")
        elif a.cmd=='note':
            team.note(a.target,a.body)
        elif a.cmd=='assign':
            team.db.execute('BEGIN IMMEDIATE')
            print('Task #',team.assign(a.target,a.body),sep='')
        elif a.cmd=='progress':
            team.progress(a.target,a.body)
        elif a.cmd=='done':
            team.finish(a.target,a.body,a.ref)
        elif a.cmd in ('auto','claude'):
            team.db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(a.cmd,a.value))
        else:
            print('\n'.join(safe(line) for line in team.context().splitlines()))


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,sqlite3.Error) as e:
        sys.exit(str(e))
