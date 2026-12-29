import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import team


class TeamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        home = patch.object(team,'HOME',self.root/'registry')
        home.start()
        self.addCleanup(home.stop)
        self.a = team.Team(self.root/'a')
        self.b = team.Team(self.root/'b')
        for t in (self.a,self.b):
            self.addCleanup(t.db.close)
        self.target = dict(id='one',status='waiting',tmux_session='example')

    def test_isolation_and_context_budget(self):
        with self.a.db:
            for i in range(10):
                self.a.note('gemini','privateA'+str(i)+'x'*990)
        self.assertIn('privateA9',self.a.context())
        self.assertNotIn('privateA0',self.a.context())
        self.assertLess(len(self.a.context()),3800)
        self.assertNotIn('privateA',self.b.context())

    def test_review_once(self):
        with self.assertRaises(ValueError):
            self.a.assign('claude','code')
        with self.a.db:
            self.a.db.execute("INSERT INTO settings VALUES('claude','on')")
            task = self.a.assign('claude','code')
        with self.assertRaises(ValueError):
            self.a.finish(task,'premature')
        with self.a.db:
            self.a.db.execute("UPDATE tasks SET state='landed' WHERE id=?",(task,))
        self.a.finish(task,'implemented')
        with self.assertRaises(ValueError):
            self.a.finish(task,'duplicate')
        self.assertIn('#2 codex pending',self.a.context())
        with self.a.db:
            self.a.db.execute("UPDATE tasks SET state='submitted' WHERE id=2")
        self.a.finish(2,'reviewed')
        self.assertEqual(self.a.db.execute('SELECT count(*) FROM tasks').fetchone()[0],2)
        self.assertFalse(self.b.enabled('claude'))

    @patch.object(team,'deck')
    @patch.object(team.subprocess,'run',return_value=Mock(returncode=0))
    def test_delivery(self,run,deck):
        self.a.assign('codex','verify')
        self.a.db.commit()
        self.a.dispatch({'codex':dict(self.target,status='running')})
        deck.assert_not_called()
        deck.side_effect=[{'send_id':'example'},{'state':'landed'}]
        self.a.dispatch({'codex':self.target})
        self.a.dispatch({'codex':self.target})
        self.assertEqual(deck.call_count,2)
        self.assertIn('--require-input-prompt',deck.call_args_list[0].args)
        self.assertIn('landed',self.a.context())

    @patch.object(team,'deck')
    @patch.object(team.subprocess,'run',return_value=Mock(returncode=1))
    def test_offline_start_once_and_no_google(self,run,deck):
        with self.a.db:
            self.a.assign('gemini','research')
            self.a.assign('codex','test')
        for _ in range(2):
            self.a.dispatch({'antigravity':self.target,'codex':self.target})
        deck.assert_called_once_with('session','start','one','--json','--no-wait')

    @patch.object(team,'deck')
    def test_no_auto(self,deck):
        with self.a.db:
            self.a.db.execute("INSERT INTO settings VALUES('auto','off')")
            self.a.assign('codex','test')
        self.a.dispatch({'codex':self.target})
        deck.assert_not_called()

    def test_limit(self):
        with self.a.db:
            for i in range(12):
                self.a.assign('codex',str(i))
            with self.assertRaises(ValueError):
                self.a.assign('gemini','more')

    @patch.object(team,'deck')
    def test_wrong_project_filtered(self,deck):
        row = dict(path=str(self.a.path),group='hub-'+team.key(self.a.path),tool='codex')
        deck.return_value=[row,dict(row,path=str(self.b.path)),dict(row,group='other')]
        self.assertEqual(team.sessions(self.a.path),{'codex':row})
