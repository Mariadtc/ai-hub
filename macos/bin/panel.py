#!/usr/bin/env python3
import os, sys, subprocess, time, urllib.request
from pathlib import Path
root=Path(__file__).resolve().parent.parent
runtime=root/'.runtime'
base='http://127.0.0.1:8420'
token_file=runtime/'data/agent-deck/web-default-token'
def healthy():
    if not token_file.exists(): return False
    req=urllib.request.Request(base+'/api/sessions',headers={'Authorization':'Bearer '+token_file.read_text().strip()})
    try:
        with urllib.request.urlopen(req,timeout=2) as r: return r.status==200
    except Exception: return False
if not healthy():
    with (runtime/'panel.log').open('ab') as log:
        p=subprocess.Popen([str(root/'bin/deck'),'web','--no-tui','--listen','127.0.0.1:8420'],stdout=log,stderr=log,start_new_session=True)
        (runtime/'panel.pid').write_text(str(p.pid))
    for _ in range(30):
        if healthy(): break
        time.sleep(0.3)
    else: raise SystemExit('Panel nie wystartował; sprawdź .runtime/panel.log.')
if '--no-open' not in sys.argv:
    subprocess.run(['/usr/bin/open',base+'/?token='+token_file.read_text().strip()],check=True)
    print('Panel Agent Deck otwarty.')
