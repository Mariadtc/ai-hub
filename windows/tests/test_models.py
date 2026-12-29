import os,sys,unittest,tempfile
from pathlib import Path
from unittest.mock import patch,Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import model_menu as mm
import team,room,terminal_hub


class Models(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(team,'HOME',Path(tmp.name)/'registry')
        home.start()
        self.addCleanup(home.stop)
        self.m=team.Team(Path(tmp.name)/'project')
        self.addCleanup(self.m.db.close)

    def test_defaults(self):
        for who,expected in [('codex',['--model','gpt-6.1-sol','-c','model_reasoning_effort=medium']),
                             ('gemini',['--model','gemini-helium-high']),
                             ('claude',['--model','opus','--effort','medium'])]:
            self.assertEqual(mm.flags(who,mm.current(self.m,who)),expected)
            with patch.object(room.subprocess,'Popen') as popen:
                child=popen.return_value.__enter__.return_value
                child.communicate.return_value=('{"message":"ok"}','')
                child.returncode=0
                room.ask(who,'test')
                argv=popen.call_args.args[0]
                idx=argv.index('--model')
                self.assertEqual(argv[idx:idx+len(expected)],expected)

    @patch.object(team,'sessions',return_value={'codex':dict(id='abc',status='running',codex_session_id='existing')})
    @patch.object(team,'deck')
    def test_no_busy_restart_and_isolation(self,deck,sessions):
        mm.command(self.m,'gpt astra high')
        deck.assert_called_once_with('session','set','abc','model','gpt-6.3-astra','--json')
        self.assertEqual(mm.current(self.m,'codex'),('gpt-6.3-astra','high'))
        other=team.Team(self.m.path.parent/'other')
        self.assertEqual(mm.current(other,'codex'),mm.DEFAULTS['codex'])
        other.db.close()

    def test_picker_aliases(self):
        for alias,who in [('gpt','codex'),('gemini','gemini'),('claude','claude')]:
            with patch.object(mm.curses,'wrapper',return_value=None) as picker:
                mm.command(self.m,alias)
                self.assertEqual(picker.call_args.args[-1],who)

    def test_invalid_args(self):
        for cmd in ['gpt bogus high','claude opus shell','x','claude opus low extra']:
            with self.assertRaises(ValueError):
                mm.command(self.m,cmd)

    def test_preserve_resume_and_identity(self):
        for who in ('codex','claude'):
            args=['--model',mm.DEFAULTS[who][0],'resume','test']
            with patch.object(os,'execv') as run:
                mm.native(who,args)
                out=run.call_args.args[1]
                self.assertEqual(out.count('--model'),1)
                self.assertEqual(out[-len(args):],args)
                self.assertIn('medium',' '.join(out))

    def test_sidebar(self):
        lines=terminal_hub.sidebar_lines({},[],'codex',34)
        self.assertEqual([x for x,s in lines if s.startswith('model-')],
                         ['▾ GPT 6.1 Sol · Medium','▾ Helium · High','▾ Opus · Medium'])

    def test_no_model_call_on_model_cmd(self):
        with patch.object(room,'ask') as ask, patch.object(mm,'command') as cmd, patch('builtins.input',side_effect=['/model gpt',EOFError()]), patch('builtins.print'):
            room.run(self.m)
            cmd.assert_called_once_with(self.m,'gpt')
            ask.assert_not_called()
