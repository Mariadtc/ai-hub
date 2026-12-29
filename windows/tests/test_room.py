import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import room
import team
import terminal_hub as hub


class RoundTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(team,'HOME',Path(tmp.name)/'test-registry')
        home.start()
        self.addCleanup(home.stop)
        self.m=team.Team(Path(tmp.name))
        self.addCleanup(self.m.db.close)
        self.db=self.m.db
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('claude','on')")
        self.r=room.Room(self.m)
        self.proposal={'action':'propose','message':'split','writer':'claude',
                       'jobs':{'claude':'code','codex':'design','gemini':'docs'}}
        self.agree=dict(action='agree',revision=1,message='ok')
        self.no=dict(action='object',message='disagree')

    def tasks(self):
        return list(self.db.execute('SELECT * FROM tasks ORDER BY id'))

    def dispute(self):
        self.r.start('build','demo')
        for _ in range(15):
            self.r.accept(self.no)
        self.assertEqual(self.r.s['phase'],'decision')
        self.assertTrue(room.badge(self.db)[1])
        self.assertEqual(self.tasks(),[])
        with self.assertRaises(ValueError):
            self.r.accept(self.agree)

    def test_deadlock(self):
        self.dispute()
        for p in self.r.s['people']:
            self.assertEqual(sum(m['who']==p for m in self.r.s['log']),5)
        self.r=room.Room(self.m)
        self.r.decide('writer=codex Codex codes, Claude examines, Gemini summarizes.')
        for who in ('codex','claude','gemini'):
            self.assertEqual(self.r.speaker(),who)
            with self.assertRaises(ValueError):
                self.r.release('ruszajcie')
            self.r.accept(dict(message='I understand',ack=True,task=who+' scope'))
        self.assertEqual(self.tasks(),[])
        with self.assertRaises(ValueError):
            self.r.release('ok')
        self.r.release('Ruszajcie')
        self.assertEqual(len(self.tasks()),5)
        self.assertIn('Developer: Codex',self.m.context())
        with self.assertRaises(ValueError):
            self.r.release('ruszajcie')

    def test_auto_and_peer_review(self):
        self.r.start('build','demo')
        for reply in [self.proposal,self.agree,self.agree]:
            self.r.accept(reply)
        self.assertEqual(self.r.s['phase'],'agreed')
        self.r.release()
        self.assertEqual([r['state'] for r in self.tasks()],['pending']*3+['blocked']*2)
        with self.assertRaises(ValueError):
            self.m.finish(4,'early review')
        with self.assertRaises(ValueError):
            self.m.finish(1,'pending')
        with self.db:
            self.db.execute("UPDATE tasks SET state='landed' WHERE state='pending'")
        for i in [1,2]:
            self.m.finish(i,'done')
        self.assertEqual(self.tasks()[3]['state'],'blocked')
        self.m.finish(3,'done')
        self.assertEqual([r['owner'] for r in self.tasks() if r['state']=='pending'],['codex','claude'])
        with self.db:
            self.db.execute("UPDATE tasks SET state='landed' WHERE state='pending'")
        self.m.finish(4,'reviewed')
        self.m.finish(5,'reviewed')
        self.assertEqual(len(self.tasks()),5)
        self.assertEqual(room.badge(self.db)[0],'Complete')

    def test_plan_never_dispatches(self):
        self.r.start('plan','demo')
        for reply in [self.proposal,self.agree,self.agree]:
            self.r.accept(reply)
        self.r.release()
        self.assertFalse(self.tasks())

    def test_changed_proposal_resets(self):
        self.r.start('build','demo')
        for reply in [self.proposal,self.agree,dict(self.proposal,jobs=dict(self.proposal["jobs"],gemini="new")),self.agree]:
            self.r.accept(reply)
        self.assertEqual(self.r.s['yes'],['gemini'])
        self.assertEqual(self.r.s['phase'],'turn')

    def test_plain_work_chat_dispatch(self):
        with self.db:
            self.db.execute("DELETE FROM settings WHERE k='claude'")
        agents={team.TOOLS[a]:dict(id=a,status='idle',tmux_session=a) for a in ('codex','gemini')}
        sent=[]
        def deck(_,command,agent,*args):
            if command=='send':
                sent.append(agent)
                self.assertIn('hub team brief',args[0])
                return {'send_id':agent}
            self.assertEqual(command,'send-status')
            return {'state':'landed'}
        proposal=dict(self.proposal,writer='codex',jobs=dict(codex='code',gemini='check'))
        with patch.object(team,'sessions',return_value=agents), patch.object(team,'deck',side_effect=deck), patch.object(team.subprocess,'run') as proc, patch.object(room,'ask',side_effect=[proposal,self.agree]), patch('builtins.input',side_effect=['Implement demo',EOFError()]), patch('builtins.print'):
            proc.return_value.returncode=0
            room.run(self.m)
            self.m.dispatch(agents)
        self.assertEqual(sent,['codex','gemini'])
        self.assertEqual([x['state'] for x in self.tasks()],['landed','landed'])
        with self.assertRaises(ValueError):
            room.Room(self.m).start('build','second task')

    def test_discuss_then_start(self):
        def lines():
            yield '/discuss Demo'
            self.assertFalse(self.tasks())
            yield 'działajcie w takim razie'
            yield EOFError()
        with patch.object(team,'sessions',return_value={}), patch.object(room,'ask',side_effect=[self.no]*3+[self.proposal]*3), patch('builtins.input',side_effect=lines()), patch('builtins.print'):
            room.run(self.m)
        self.assertEqual(room.read(self.db)['request'],'Demo')
        self.assertEqual(len(self.tasks()),5)

    def test_vote_independent(self):
        self.r.start('vote','demo')
        self.r.accept({'message':'secret opinion'})
        self.assertNotIn('secret opinion',self.r.prompt())
        for _ in range(2):
            self.r.accept({'message':'vote'})
        self.assertEqual(self.r.s['phase'],'complete')
        self.assertFalse(self.tasks())

    def test_two_agents(self):
        with self.db:
            self.db.execute("DELETE FROM settings WHERE k='claude'")
        self.r.start('build','demo')
        for _ in range(10):
            self.r.accept(self.no)
        self.assertEqual(self.r.s['phase'],'decision')
        self.assertNotIn('claude',self.r.s['people'])

    def test_atomic_hourly_cap(self):
        with self.db:
            for i in range(9):
                self.m.assign('gemini',str(i))
        self.r.start('build','demo')
        for reply in [self.proposal,self.agree,self.agree]:
            self.r.accept(reply)
        with self.assertRaises(ValueError):
            self.r.release()
        self.assertEqual(len(self.tasks()),9)
        self.assertEqual(room.read(self.db)['phase'],'agreed')

    def test_advisory(self):
        for mode,limit in [('discuss',3),('review',6)]:
            self.r.start(mode,'demo')
            for _ in range(limit):
                self.r.accept({'message':'test'})
            self.assertEqual(self.r.s['phase'],'complete')
        self.assertFalse(self.tasks())

    def test_alert(self):
        self.dispute()
        lines=hub.sidebar_lines({},[],'room',35,native={'room':room.badge(self.db)})
        self.assertIn(('⚠ Decision needed','alert'),lines)
        self.assertEqual(len(set(style for label,style in lines if label[:1].isdigit() and label[1:3]=='  ')),4)

    def test_interactive_override_flow(self):
        requests=[]
        def ask(who,prompt,pair):
            request=json.loads(prompt)
            requests.append((who,request['decision']))
            if request['decision']:
                return dict(ack=True,message='Understood',task=who+' scope')
            return self.no
        def prompts():
            yield '/build demo'
            self.assertTrue(room.badge(self.db)[1])
            self.assertFalse(self.tasks())
            yield '/decide writer=codex Codex implements. Claude reviews. Gemini prepares notes.'
            self.assertEqual(room.read(self.db)['phase'],'ready')
            self.assertFalse(self.tasks())
            yield 'ruszajcie'
            self.assertEqual(len(self.tasks()),5)
            yield EOFError()
        with patch.object(team,'sessions',return_value={}), patch.object(room,'ask',side_effect=ask), patch('builtins.input',side_effect=prompts()), patch('builtins.print'):
            room.run(self.m)
        self.assertEqual([x[0] for x in requests],['codex','claude','gemini']*6)
        self.assertEqual(len([x for x in requests if not x[1]]),15)

    def test_wrong_ack_and_conflicting_agreement(self):
        self.r.start('build','demo')
        self.r.accept(self.proposal)
        self.r.accept(dict(self.agree,writer='codex'))
        self.r.accept(self.agree)
        self.assertEqual(self.r.s['phase'],'turn')
        self.r.decide('writer=codex Switch')
        with self.assertRaises(ValueError):
            self.r.accept(dict(ack=False,message='Unclear'))
        self.assertEqual(self.r.s['acks'],{})
        self.assertFalse(self.tasks())
