"""Model presets shared by the Hub's native sessions and planning turns."""
import curses
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import team

CODEX='/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex'
DEFAULTS={'codex':('gpt-6.1-sol','medium'),'gemini':('gemini-helium','high'),'claude':('opus','medium')}
ALIASES={'gpt':'codex','antigravity':'gemini',**{k:k for k in DEFAULTS}}
LEVELS=('low','medium','high','xhigh','max','ultra','persistent')
NAMES={'codex':'Codex','gemini':'Gemini','claude':'Claude'}
GEMINI={'gemini-helium':LEVELS[:4],'gemini-4-hydrogen':LEVELS[:4]}


def catalog(who):
    if who=='claude':
        return {'opus':LEVELS[:5],'sonnet':LEVELS[:3],'fable':LEVELS[:5]}
    if who=='gemini':
        try:
            out=subprocess.run([Path.home()/'.local/bin/agy','models'],capture_output=True,
                               text=True,check=True,timeout=10)
            options={}
            for line in out.stdout.splitlines():
                match=re.fullmatch(r'(gemini-[a-z0-9-]+)-(low|medium|high|xhigh|max)',line.split('\t')[0])
                if match:
                    options.setdefault(match[1],[]).append(match[2])
            return options or GEMINI
        except (OSError,subprocess.SubprocessError):
            return GEMINI
    try:
        data=json.loads((Path.home()/'.codex/models_cache.json').read_text())
        options={}
        for m in data['models']:
            if m.get('visibility')!='list' or not re.fullmatch(r'gpt-[a-z0-9.-]+',m['slug']):
                continue
            efforts=[e['effort'] for e in m['supported_reasoning_levels'] if e['effort'] in LEVELS]
            if efforts:
                options[m['slug']]=efforts
        if options:
            return options
    except (OSError,ValueError,TypeError,KeyError):
        pass
    return {'gpt-6.1-sol':LEVELS[:4],'gpt-6.2-sol':LEVELS[:4],'gpt-6.3-astra':LEVELS[:4]}


def current(memory,who):
    row=memory.db.execute('SELECT value FROM settings WHERE k=?',('model-'+who,)).fetchone()
    if row:
        pair=json.loads(row[0])
        if (len(pair)==2 and re.fullmatch('[a-z0-9.-]+',pair[0]) and pair[1] in LEVELS):
            return tuple(pair)
    return DEFAULTS[who]


def flags(who,pair):
    model,effort=pair
    if who=='gemini':
        return ['--model',model+'-'+effort]
    if who=='codex':
        return ['--model',model,'-c','model_reasoning_effort='+effort]
    return ['--model',model,'--effort',effort]


def label(pair):
    return pair[0].replace('gemini-4-','').replace('gemini-','').replace('gpt-','GPT ').title().replace('Gpt','GPT').replace('-',' ')+' · '+pair[1].title()


def configure(memory,who,pair,options=None,refresh=True):
    model,level=pair
    if level not in (options or catalog(who)).get(model,()):
        raise ValueError('Unsupported model or effort. Open /model '+who+' for choices.')
    row=team.sessions(memory.path).get(team.TOOLS[who])
    if not row:
        raise ValueError('Missing project session.')
    with memory.db:
        memory.db.execute('BEGIN IMMEDIATE')
        team.deck('session','set',row['id'],'model',flags(who,pair)[1],'--json')
        memory.db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',
                          ('model-'+who,json.dumps(pair)))
    message=NAMES[who]+' · '+label(pair)+' saved. '
    if refresh and row.get(who+'_session_id') and row.get('status') in ('idle','waiting'):
        try:
            result=team.deck('session','restart',row['id'],'--if-idle','--json')
            if result.get('success') and not result.get('skipped'):
                return message+'Idle session restarted.'
        except (RuntimeError,ValueError,OSError,subprocess.SubprocessError):
            pass
    return message+'Applies on next CLI launch and next Team Chat turn.'


def choose(screen,title,items,selected=0):
    screen.keypad(True)
    curses.curs_set(0)
    curses.mousemask(curses.BUTTON1_CLICKED)
    while True:
        h,w=screen.getmaxyx()
        size=max(1,h-5)
        first=max(0,min(selected-size+1,len(items)-size))
        screen.erase()
        def line(y,text,style=0):
            if y<h-1 and w>4:
                screen.addnstr(y,2,text,w-4,style)
        line(0,title,curses.A_BOLD)
        for i in range(first,min(len(items),first+size)):
            line(2+i-first,('› ' if i==selected else '  ')+items[i],
                 curses.A_REVERSE if i==selected else 0)
        line(h-2,'↑ ↓   Enter / click   Esc cancel')
        key=screen.getch()
        if key in (27,ord('q')):
            return None
        if key in (10,13,curses.KEY_ENTER):
            return selected
        if key in (curses.KEY_UP,ord('k')):
            selected=(selected-1)%len(items)
        elif key in (curses.KEY_DOWN,ord('j')):
            selected=(selected+1)%len(items)
        elif key==curses.KEY_MOUSE:
            try:
                _,x,y,_,event=curses.getmouse()
                idx=y-2+first
                if 2<=y<2+size and idx<len(items):
                    return idx
            except curses.error:
                pass


def menu(screen,memory,who):
    if not who or who=='room':
        agents=list(DEFAULTS)
        n=choose(screen,'Model · select chat',[NAMES[a]+'   '+label(current(memory,a)) for a in agents])
        if n is None:
            return
        who=agents[n]
    screen.clear()
    screen.addstr(0,0,'Loading models…')
    screen.refresh()
    options=catalog(who)
    old,level=current(memory,who)
    ids=list(options)
    n=choose(screen,NAMES[who]+' · model'+(' aliases' if who=='claude' else ''),
             [x+(' *' if x==old else '') for x in ids],ids.index(old) if old in ids else 0)
    if n is None:
        return
    model=ids[n]
    levels=[x for x in LEVELS if x in options[model]]
    i=choose(screen,model+' · reasoning',[x.title() for x in levels],levels.index(level) if level in levels else 0)
    if i is not None:
        return who,(model,levels[i]),options


def command(memory,args):
    words=args.lower().split()
    who=ALIASES.get(words[0]) if words else None
    if words and not who:
        raise ValueError('Choose gpt, gemini or claude.')
    if len(words)<=1:
        picked=curses.wrapper(menu,memory,who)
        return configure(memory,*picked) if picked else 'Cancelled.'
    if len(words)>3:
        raise ValueError('Usage: /model gpt [model] [effort]')
    model={'sol':'gpt-6.1-sol','astra':'gpt-6.3-astra','helium':'gemini-helium',
           'hydrogen':'gemini-4-hydrogen'}.get(words[1],words[1])
    return configure(memory,who,(model,words[2] if len(words)==3 else DEFAULTS[who][1]))


def native(who,args):
    # Agent Deck still owns the model ID, session resume flags and identity instructions.
    executable=CODEX if who=='codex' else str(Path.home()/'.local/bin/claude')
    pair=current(team.Team(Path.cwd()),who)
    extra=flags(who,pair)
    if '--model' in args or '-m' in args or any(x.startswith('--model=') for x in args):
        extra=extra[2:]
    if '--effort' in args or any(x.startswith('model_reasoning_effort=') for x in args):
        extra=extra[:-2]
    os.execv(executable,[executable,*extra,*args])


if __name__=='__main__':
    if sys.argv[1]=='menu':
        projects=team.recent()
        cwd=Path.cwd()
        project=next((x for x in (cwd,*cwd.parents) if x in projects),projects[0])
        memory=team.Team(project)
        selection=' '.join(sys.argv[2:])
        active=memory.folder/'terminal-active'
        if not selection and active.exists():
            selection=active.read_text().strip()
            if selection=='room':
                selection=''
        try:
            print('Project:',team.safe(project))
            print(command(memory,selection))
        except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
            sys.exit(team.safe(exc))
    else:
        native(sys.argv[1],sys.argv[2:])
