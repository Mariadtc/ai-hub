import os
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bin'))
import wsl_tools as w
import configure

class WindowsTests(unittest.TestCase):
    @patch.object(w.shutil,'which',return_value='/mnt/c/Windows/System32/clip.exe')
    @patch.object(w.subprocess,'run',return_value=Mock(returncode=0))
    def test_unicode_copy(self,run,which):
        data='Zażółć gęślą jaźń 👩‍💻'.encode()
        self.assertTrue(w.copy_windows(data))
        self.assertEqual(run.call_args.kwargs['input'].decode('utf-16le'),data.decode())
        self.assertFalse(w.copy_windows(b''))
        self.assertFalse(w.copy_windows(b'\xff'))
        self.assertEqual(run.call_count,1)

    @patch.object(w.subprocess,'run',side_effect=FileNotFoundError())
    def test_no_interop(self,run):
        self.assertFalse(w.copy_windows(b'demo'))

    @patch.object(w.subprocess,'check_output',return_value='/mnt/c/My Project\n')
    def test_path_from_explorer(self,convert):
        self.assertEqual(w.project_path(r'"C:\My Project"'),Path('/mnt/c/My Project'))
        self.assertEqual(convert.call_args.args[0],['/usr/bin/wslpath','-u',r'C:\My Project'])

    def test_config_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'My Hub'
            configure.configure(root)
            cfg=root/'.runtime/config/agent-deck/config.toml'
            self.assertIn(str(root/'bin/providers/codex'),cfg.read_text())
            self.assertIn('auto_trust_folders = false',cfg.read_text())
            cfg.write_text('custom')
            configure.configure(root)
            self.assertEqual(cfg.read_text(),'custom')

    def test_cli_resolution(self):
        with tempfile.TemporaryDirectory() as d:
            exe=Path(d)/'codex'
            exe.touch(mode=0o700)
            with patch.dict(os.environ,PATH='/mnt/c/bin:'+d):
                self.assertEqual(w.linux_tool('codex'),str(exe))

    def test_windows_login_shortcut(self):
        source=Path(__file__).resolve().parents[1]/'bin/terminal_hub.py'
        self.assertNotIn('Cmd+V',source.read_text())
        self.assertIn('Ctrl+V',source.read_text())
