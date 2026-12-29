import sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch, Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import room,team,terminal_hub


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(team,'HOME',Path(tmp.name)/'registry')
        home.start()
        self.addCleanup(home.stop)
        self.m=team.Team(Path(tmp.name))
        self.db=self.m.db
        self.addCleanup(self.db.close)
        self.agents={'codex':dict(status='idle',id='test',tmux_session='sandbox')}

    def task(self,state,owner='codex',sent=None):
        with self.db:
            k=self.m.assign(owner,'test '+state)
            self.db.execute('UPDATE tasks SET state=?,sent=? WHERE id=?',(state,sent,k))
        return k

    def state(self,k):
        return self.db.execute('SELECT state FROM tasks WHERE id=?',(k,)).fetchone()[0]

    def test_limit_defers_only_review(self):
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('claude','on')")
        k=self.task('landed','claude')
        with self.db:
            for i in range(11):
                self.m.assign('gemini',str(i))
        self.m.finish(k,'implementation complete')
        self.assertEqual(self.state(k),'done')
        self.m.maintain()
        self.assertEqual(self.state(13),'deferred')
        with self.db:
            self.db.execute("UPDATE tasks SET created=0 WHERE id=2")
        self.m.maintain()
        self.m.maintain()
        self.assertEqual(self.state(13),'pending')
        self.assertTrue(self.m.budget_full())
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM tasks WHERE parent=?",(k,)).fetchone()[0],1)

    @patch.object(team,'deck')
    def test_resume_receipt_without_resending(self,deck):
        k=self.task('uncertain',sent='abc')
        deck.return_value={'state':'landed'}
        self.m.dispatch(self.agents)
        deck.assert_called_once_with('session','send-status','abc','--json')
        self.assertEqual(self.state(k),'landed')

    @patch.object(team,'deck')
    def test_interrupted_send(self,deck):
        k=self.task('sending')
        with self.db:
            self.db.execute('UPDATE progress SET changed=0')
        self.m.dispatch(self.agents)
        self.assertEqual(self.state(k),'uncertain')
        self.assertTrue(room.badge(self.db)[1])
        with self.assertRaises(ValueError):
            self.m.control(k,'retry')
        self.m.control(k,'received')
        self.m.finish(k,'complete')
        self.assertEqual(self.state(k),'done')
        deck.assert_not_called()

    @patch.object(team.subprocess,'run',return_value=Mock(returncode=0))
    @patch.object(team,'deck')
    def test_retry_new_attempt(self,deck,run):
        k=self.task('pending')
        deck.side_effect=[{'send_id':'a'},{'state':'failed'},{'send_id':'b'},{'state':'queued'}]
        self.m.dispatch(self.agents)
        old=self.db.execute('SELECT ref FROM progress').fetchone()[0]
        self.m.control(k,'retry')
        self.m.dispatch(self.agents)
        self.assertNotEqual(deck.call_args_list[0].args[-1],deck.call_args_list[2].args[-1])
        with self.assertRaises(ValueError):
            self.m.finish(k,'stale',old)
        with self.assertRaises(ValueError):
            self.m.finish(k,'missing reference')
        self.m.finish(k,'fast',self.db.execute('SELECT ref FROM progress').fetchone()[0])
        self.assertEqual(self.state(k),'done')

    def test_advisory_and_watchdog(self):
        self.task('pending')
        r=room.Room(self.m)
        r.start('discuss','question')
        for _ in range(2):
            r.accept(dict(message='ok'))
        self.assertIn('open',room.badge(self.db)[0])
        with self.db:
            self.db.execute('UPDATE progress SET changed=0')
        self.assertTrue(room.badge(self.db)[1])
        lines=terminal_hub.sidebar_lines({},[],'room',32,native={'team':(0,room.open_tasks(self.db),True,False)})
        self.assertTrue(any(x.startswith('#1') and style=='alert' for x,style in lines))

    def test_cancel_and_summary(self):
        for state,owner,kind in [('pending','gemini','work'),('landed','codex','work'),('blocked','claude','review')]:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO settings VALUES('claude','on')")
            k=self.task(state,owner)
            with self.db:
                self.db.execute("INSERT INTO room_work VALUES(?,?,?,?)",(k,'demo',owner,kind))
        self.m.control(1,'cancel')
        with self.assertRaises(ValueError):
            self.m.control(2,'cancel')
        self.m.finish(2,'tests pass')
        self.assertEqual(self.state(3),'pending')
        self.m.control(3,'cancel')
        self.assertIn('1/3 done',room.summary(self.db)[0])
        self.assertIn('tests pass',room.summary(self.db)[2])
        room.Room(self.m).start('build','next')

    def test_menu_error_does_not_close_room(self):
        with patch.object(room.model_menu,'command',side_effect=RuntimeError('offline')),patch('builtins.input',side_effect=['/model gpt','/status',EOFError()]),patch('builtins.print') as output:
            room.run(self.m)
        self.assertIn('offline',str(output.call_args_list))
        output.assert_any_call('Ready')

    def test_no_false_completion(self):
        for state in ('pending','blocked','failed','uncertain','cancelled','queued','typed','sending'):
            k=self.task(state)
            with self.assertRaises(ValueError):
                self.m.finish(k,'no')
            self.assertEqual(self.state(k),state)

    def test_progress_resets_watchdog(self):
        k=self.task('landed')
        with self.db:
            self.db.execute('UPDATE progress SET changed=0')
        self.assertTrue(room.badge(self.db)[1])
        self.m.progress(k,'running tests')
        self.assertFalse(room.badge(self.db)[1])
        self.assertEqual(room.open_tasks(self.db)[0]['detail'],'running tests')
        self.m.finish(k,'ok')
        with self.assertRaises(ValueError):
            self.m.progress(k,'late')

    def test_migrate_old_queue(self):
        k=self.task('pending')
        self.db.executescript('DROP TRIGGER init_progress; DROP TRIGGER track_progress; DROP TABLE progress; DROP TABLE updates;')
        m=team.Team(self.m.path)
        self.addCleanup(m.db.close)
        self.assertEqual(room.open_tasks(m.db)[0]['id'],k)
        m.control(k,'cancel')
        self.assertEqual(self.state(k),'cancelled')

    @patch.object(team,'deck',side_effect=RuntimeError('offline'))
    def test_stale_receipt_lookup(self,deck):
        k=self.task('queued',sent='abc')
        with self.db:
            self.db.execute('UPDATE progress SET changed=0')
        self.m.reconcile()
        self.assertEqual(self.state(k),'uncertain')
        self.m.control(k,'undelivered')
        self.m.control(k,'retry')
        self.assertEqual(self.state(k),'pending')

    def test_interactive_resolution(self):
        k=self.task('uncertain')
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('auto','off')")
        with patch('builtins.input',side_effect=['/resolve 1 undelivered','/retry 1','/cancel 1','/status','/summary',EOFError()]),patch('builtins.print') as output:
            room.run(self.m)
        self.assertEqual(self.state(k),'cancelled')
        self.assertIn('Pending delivery',str(output.call_args_list))

    def test_cancelled_work_is_not_reviewed(self):
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('claude','on')")
        r=room.Room(self.m)
        r.start('build','demo')
        r.accept(dict(action='propose',message='ok',writer='codex',jobs=dict(codex='build',claude='check',gemini='docs')))
        for _ in range(2):
            r.accept(dict(action='agree',revision=1,message='ok'))
        r.release()
        self.m.control(2,'cancel')
        with self.db:
            self.db.execute("UPDATE tasks SET state='landed' WHERE state='pending'")
        self.m.finish(1,'ready')
        self.m.finish(3,'ready')
        self.assertEqual(self.state(4),'cancelled')
        self.assertEqual(self.state(5),'pending')
