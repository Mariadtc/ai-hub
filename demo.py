"""Offline Work Chat walkthrough. Uses the real queue and scripted agent replies."""
import argparse
from contextlib import closing
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
PORT = 'macos' if sys.platform == 'darwin' else 'windows'
sys.path.insert(0, str(ROOT / PORT / 'bin'))
import room
import team

GOAL = 'Parse quoted CSV fields without changing the API.'
JOBS = {
    'codex': 'Check the existing API and compatibility.',
    'claude': 'Implement quoted fields and add tests.',
    'gemini': 'List edge cases for quotes and commas.',
}
REPORTS = {
    ('codex', 'work'): 'The parser must still return a list of rows.',
    ('claude', 'work'): 'Added quoted fields and three tests.',
    ('gemini', 'work'): 'Checked commas, escaped quotes and empty fields.',
    ('codex', 'review'): 'Checked the parser and the new tests.',
    ('claude', 'review'): 'Confirmed the API contract.',
}


def walkthrough(memory, pause):
    with memory.db:
        memory.db.execute("INSERT INTO settings VALUES('claude','on')")
    chat = room.Room(memory)
    print(room.tint('team', 'WORK CHAT   /   csv-demo'))
    print('Offline demo · scripted replies and reports · no code changes')
    print('\nYou › /plan', GOAL)
    chat.start('plan', GOAL)
    chat.accept(dict(action='propose', message='Claude writes. We review.',
                     writer='claude', jobs=JOBS))
    for who, job in chat.s['jobs'].items():
        print(room.tint(who, who.title().ljust(8)), job)
    for _ in range(2):
        chat.accept(dict(action='agree', revision=1, message='Agreed.'))
    chat.release()
    print('Plan saved. No tasks queued.')
    pause('Start the simulated build')
    print('\nYou › /build')
    chat.release('/build')
    build = chat.s['id']
    for kind in ('work', 'review'):
        print('\nYou › /status')
        tasks = room.work_status(memory, build)
        for t in tasks:
            print(f"#{t['id']}  {t['owner']:<8} {t['kind']:<7} {t['state']}")
        pause('Simulate ' + kind + ' reports')
        for t in tasks:
            if t['kind'] != kind:
                continue
            # Stand in for a provider delivery receipt on this temporary DB only.
            with memory.db:
                changed = memory.db.execute(
                    "UPDATE tasks SET state='landed' WHERE id=? AND state='pending'",
                    (t['id'],)).rowcount
                if changed != 1:
                    raise RuntimeError('Unexpected queue state')
            memory.finish(t['id'], REPORTS[t['owner'], kind])
    print('\nYou › /summary')
    print(*room.summary(memory.db), sep='\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--auto', action='store_true', help='Skip the Enter prompts')
    args = parser.parse_args()

    def pause(message):
        if not args.auto and sys.stdin.isatty():
            input(room.tint('team', message + ' [Enter] '))

    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(team, 'HOME', Path(tmp) / 'registry'):
            memory = team.Team(Path(tmp) / 'csv-demo')
            with closing(memory.db):
                walkthrough(memory, pause)


if __name__ == '__main__':
    main()
