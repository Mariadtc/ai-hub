import sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import team,room,local_qwen


class LocalHelperTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home=patch.object(team,'HOME',Path(tmp.name)/'registry')
        home.start()
        self.addCleanup(home.stop)
        self.m=team.Team(Path(tmp.name)/'a')
        self.addCleanup(self.m.db.close)
        self.db=self.m.db
        with self.db:
            self.m.note('user','private background')
            self.id=self.m.assign('qwen','sort A and B')

    def test_isolated_helper(self):
        with patch.object(local_qwen,'infer',return_value='A then B') as infer:
            self.m.dispatch({})
            local_qwen.process(self.m)
            local_qwen.process(self.m)
            infer.assert_called_once_with('sort A and B')
        self.assertIn('A then B',self.m.context())
        self.assertNotIn('private background',self.m.local_result(self.id))
        self.assertFalse(room.read(self.db))
        r=room.Room(self.m)
        r.start('plan','plan')
        self.assertNotIn('qwen',r.s['people'])
        self.assertIn('A then B',r.prompt())

    def test_pause(self):
        with self.db:
            self.db.execute("INSERT INTO settings VALUES('auto','off')")
        with patch.object(local_qwen,'infer') as infer:
            local_qwen.process(self.m)
            infer.assert_not_called()
        self.assertIn('pending',self.m.local_result(self.id))

    def test_failure_is_not_replayed(self):
        with patch.object(local_qwen,'infer',side_effect=RuntimeError('offline')) as infer:
            local_qwen.process(self.m)
            local_qwen.process(self.m)
            infer.assert_called_once()
        self.assertIn('failed',self.m.local_result(self.id))

    def test_ui_does_not_invoke_participants(self):
        with patch.object(room,'ask') as ask, patch('builtins.input',side_effect=['/qwen summarize','/status',EOFError()]), patch('builtins.print'):
            room.run(self.m)
            ask.assert_not_called()
        self.assertFalse(room.read(self.db))
