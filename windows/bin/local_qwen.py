"""One-way local helper. No chat history, shell tools, external endpoints or API keys."""
import fcntl
import os
from pathlib import Path
from wsl_tools import linux_tool
import re
import sqlite3
import subprocess
import tempfile

LLAMA=linux_tool('llama-completion')
CACHE=Path.home()/'.cache/huggingface/hub/models--Qwen--Qwen3-4B-GGUF/snapshots'


def infer(prompt):
    model=next((x for x in sorted(CACHE.glob('*/Qwen3-4B-Q4_K_M.gguf')) if x.is_file()),None)
    if not model:
        raise RuntimeError('Local Qwen3 4B model missing.')
    request=('<|im_start|>system\nYou are a local text helper. Return only the result in the user language. '
             'No tools or delegation.<|im_end|>\n<|im_start|>user\n'
             + prompt.replace('<|','< |') + '\n/no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n')
    # A private temporary input file keeps project text out of the process list.
    with tempfile.TemporaryDirectory(prefix='hub-local-') as folder:
        source=Path(folder)/'request.txt'
        source.write_text(request)
        proc=subprocess.run([LLAMA,'--offline','-m',model,'--no-conversation','--no-display-prompt',
            '--no-warmup','--no-perf','--color','off','-c','4096','-n','800','--temp','0.2',
            '--no-escape','-f',source],cwd=folder,timeout=240,stdin=subprocess.DEVNULL,
            capture_output=True,text=True,env={k:os.environ[k] for k in ('PATH','HOME','TMPDIR','LANG') if k in os.environ})
    if proc.returncode:
        raise RuntimeError(f'Local Qwen exited with code {proc.returncode}.')
    text=re.sub(r'\s*\[end of text\]\s*$','',proc.stdout).strip()
    if not text:
        raise RuntimeError('No local answer.')
    return text


def process(memory):
    db=memory.db
    if not memory.enabled('auto'):
        return
    if not db.execute("SELECT 1 FROM tasks WHERE owner='qwen' AND state IN ('pending','running')").fetchone():
        return
    with (memory.folder.parent/'qwen.lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        with db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("UPDATE tasks SET state='interrupted' WHERE owner='qwen' AND state='running'")
            row=db.execute("SELECT id,body FROM tasks WHERE owner='qwen' AND state='pending' ORDER BY id LIMIT 1").fetchone()
            if not row:
                return
            db.execute("UPDATE tasks SET state='running' WHERE id=?",(row['id'],))
        try:
            answer=infer(row['body'])
            state='done'
        except (OSError,ValueError,TypeError,AttributeError,LookupError,RuntimeError,subprocess.SubprocessError) as e:
            state='failed'
            answer=str(e) if isinstance(e,RuntimeError) else 'Local inference failed: '+type(e).__name__
        with db:
            db.execute('INSERT INTO local_reports(task,body) VALUES(?,?)',(row['id'],answer))
            db.execute('UPDATE tasks SET state=? WHERE id=?',(state,row['id']))


if __name__=='__main__':
    import sys
    import team
    memory=team.Team(Path(sys.argv[1]))
    process(memory)
