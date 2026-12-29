import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import room
import team
import terminal_hub as hub


class HandoffTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(team,'HOME',Path(tmp.name)/'registry')
        home.start()
        self.addCleanup(home.stop)
        self.m=team.Team(Path(tmp.name))
        self.db=self.m.db
        self.addCleanup(self.db.close)

    def test_google_timeout_does_not_block_codex(self):
        with self.db:
            for owner,body in [('gemini','a'),('gemini','b'),('codex','c')]:
                self.m.assign(owner,body)
        sessions={t:dict(id=t,status='idle',tmux_session=t) for t in ('antigravity','codex')}
        def probe(args,**kwargs):
            if 'login' in args:
                raise subprocess.TimeoutExpired('agy',5)
            return Mock(returncode=0)
        with patch.object(team.subprocess,'run',side_effect=probe) as checks, \
             patch.object(team,'deck',side_effect=[{'send_id':'example'},{'state':'landed'}]) as deck:
            self.m.dispatch(sessions)
        self.assertEqual(checks.call_count,2)
        self.assertIn('has-session',checks.call_args_list[0].args[0])
        self.assertEqual(deck.call_args_list[0].args[2],'codex')
        self.assertEqual([x[0] for x in self.db.execute('SELECT state FROM tasks ORDER BY id')],
                         ['pending','pending','landed'])

    def test_login_before_first_project(self):
        with patch.object(hub,'google_status',return_value=True), patch.object(hub,'ensure_server'), \
             patch.object(team,'sessions',return_value={}),patch.object(hub,'switch') as switch, \
             patch.object(hub.subprocess,'run') as run,patch('builtins.print') as output:
            hub.google_login()
        run.assert_not_called()
        switch.assert_not_called()
        self.assertIn('Open a project',str(output.call_args_list))

    def test_saved_manual_plan(self):
        def prompts():
            yield '/plan demo'
            yield '/decide writer=codex local only'
            self.assertIn('/save',room.badge(self.db)[0])
            yield 'ruszajcie'
            self.assertEqual(room.read(self.db)['phase'],'ready')
            yield '/save'
            self.assertEqual(room.read(self.db)['phase'],'complete')
            self.assertFalse(self.db.execute('SELECT 1 FROM tasks').fetchone())
            yield '/build'
            yield '/build'
            yield EOFError()
        replies=[dict(action='object',message='no')]*10+[
            dict(message='ack',ack=True,task=task) for task in ('code','check')]
        with patch.object(room,'ask',side_effect=replies) as ask, patch.object(room,'send_work') as send, \
             patch('builtins.input',side_effect=prompts()), patch('builtins.print'):
            room.run(self.m)
        send.assert_called_once()
        self.assertEqual(ask.call_count,12)
        self.assertEqual(self.db.execute('SELECT count(*) FROM tasks').fetchone()[0],2)
        brief=json.loads(self.db.execute('SELECT body FROM briefs').fetchone()[0])
        self.assertEqual(brief['decision'],'local only')
        self.assertEqual(brief['jobs'],dict(codex='code',gemini='check'))

    def test_plan_rejects_changed_team(self):
        r=room.Room(self.m)
        r.start('plan','demo')
        r.accept(dict(action='propose',message='ok',writer='codex',jobs=dict(codex='code',gemini='check')))
        r.accept(dict(action='agree',revision=1,message='ok'))
        r.release()
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('claude','on')")
        with self.assertRaisesRegex(ValueError,'Team changed'):
            r.release('/build')
        self.assertEqual(room.read(self.db)['phase'],'complete')
        self.assertFalse(self.db.execute('SELECT 1 FROM tasks').fetchone())
