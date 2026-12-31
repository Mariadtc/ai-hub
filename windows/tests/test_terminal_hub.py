import importlib.util
from pathlib import Path
import unittest
import subprocess

spec = importlib.util.spec_from_file_location('hub', Path(__file__).parents[1] / 'bin/terminal_hub.py')
hub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hub)


class MetricsTests(unittest.TestCase):
    def test_missing_is_not_zero(self):
        data = hub.aggregate({'sessions': [{'tool': 'codex', 'usage': {'known': False, 'today': None}}]}, 'codex')
        self.assertIsNone(data['input'])
        self.assertIn('No open tasks', '\n'.join(t for t, _ in hub.sidebar_lines({}, [], 'codex', 30)))

    def test_known_zero_remains_zero(self):
        report = {'sessions': [{'tool': 'codex', 'usage': {'known': True, 'today': {'input': 0, 'output': 0}}}]}
        self.assertEqual(hub.aggregate(report, 'codex')['input'], 0)

    def test_partial_and_archived_usage(self):
        report = {'sessions': [
            {'tool': 'codex', 'usage': {'known': True, 'today': {'input': 10, 'output': 3, 'cache_read': 8}}},
            {'tool': 'codex', 'usage': {'known': False}},
            {'tool': 'codex', 'archived': True, 'usage': {'known': True, 'today': {'input': 999}}},
            {'tool': 'claude', 'usage': {'known': True, 'today': {'input': 123}}}]}
        result = hub.aggregate(report, 'codex')
        self.assertTrue(result['partial'])
        self.assertEqual((result['input'], result['output'], result['cache']), (10, 3, 8))

    def test_default_account_is_not_another_account(self):
        accounts = [{'harness': 'codex', 'name': 'work'}, {'harness': 'claude', 'default': True}]
        self.assertIsNone(hub.quota_for(accounts, 'codex'))

    def test_expired_limit_never_shows_current_percent(self):
        accounts = [{'harness': 'codex', 'default': True, 'windows': [{'window': '5h', 'used_pct': 100, 'expired': True}]}]
        rendered = '\n'.join(t for t, _ in hub.sidebar_lines({}, accounts, 'codex', 30))
        self.assertIn('expired', rendered)
        self.assertNotIn('100%', rendered)

    def test_control_text_and_wide_cells(self):
        for width in range(1, 45):
            value = hub.clipped('A\x1b[31m\n\u202e你好 bardzo długi tekst', width)
            self.assertLessEqual(hub.cells(value), width)
            self.assertNotIn('\x1b', value)
            self.assertNotIn('\u202e', value)

    def test_shell_arguments_survive_bash_equals_and_quotes(self):
        arguments = ['=agentdeck_session', "a'b", '$(must-not-run)', 'a b']
        command = hub.shell_command('/usr/bin/printf', '%s\\n', *arguments)
        result = subprocess.run(['/bin/bash', '--noprofile', '--norc', '-c', command], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(), arguments)

    def test_native_session_tokens_are_not_labelled_as_daily(self):
        native = {'codex': {'input': 400, 'output': 20, 'cache': 300}}
        text = '\n'.join(t for t, _ in hub.sidebar_lines({}, [], 'codex', 36, native=native))
        self.assertIn('Session I/O 400/20', text)
        self.assertIn('Cached input 300', text)

    def test_gemini_does_not_invent_token_counts(self):
        lines = '\n'.join(t for t, _ in hub.sidebar_lines({}, [], 'antigravity', 32))
        self.assertIn('Research', lines)
        self.assertNotIn('Today I/O 0', lines)



from unittest.mock import patch


class LoginTests(unittest.TestCase):
    def test_only_empty_prompt(self):
        frame = "Paste the authorization code\n authorization code...\n shift+up/down Navigate"
        self.assertTrue(hub.empty_google_form(frame))
        self.assertFalse(hub.empty_google_form(frame.replace('code...', 'code...x')))
        self.assertFalse(hub.empty_google_form(frame + '\nuser message'))
        self.assertFalse(hub.empty_google_form(''))

    def test_status_timeout_unknown(self):
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired('agy', 6)):
            self.assertIsNone(hub.google_status())

    def test_unsuccessful_login_preserves_session(self):
        with patch.object(hub, 'google_status', side_effect=[False, False]), \
             patch.object(subprocess, 'run') as run, patch('builtins.print'):
            with self.assertRaises(RuntimeError):
                hub.google_login()
            self.assertEqual(run.call_count, 1)
            self.assertEqual(run.call_args.args[0], [hub.AGY, 'login'])

    def test_restart_only_stale_login(self):
        for pending in ('gemini-id', None):
            with patch.object(hub, 'google_status', side_effect=[False, True]), \
                 patch.object(hub, 'ensure_server'), patch.object(hub, 'switch'), \
                 patch.object(hub, 'pending_google_session', return_value=pending), \
                 patch.object(subprocess, 'run') as run, patch('builtins.print'):
                hub.google_login()
                restarts = [c.args[0] for c in run.call_args_list if 'restart' in c.args[0]]
                self.assertEqual(restarts, [[hub.DECK, 'session', 'restart', pending, '--force']] if pending else [])

    def test_manual_login(self):
        with patch.object(hub, 'google_status', side_effect=[False, False]), \
             patch.object(hub, 'manual_login') as manual, patch('builtins.print'):
            with self.assertRaises(RuntimeError):
                hub.google_login(no_browser=True)
            manual.assert_called_once()

    def test_empty_enterprise_form_only(self):
        frame = ('Use enterprise SSO\nWorkforce Identity Federation URL\n'
                 '> https://auth.cloud.google/signin/locations/global/workforcePools/...\n'
                 'enter Sign in with SSO · esc Back')
        self.assertTrue(hub.empty_google_form(frame))
        self.assertFalse(hub.empty_google_form(frame.replace('...', 'userinput')))

    def test_full_link_without_line_breaks(self):
        address = b'https://accounts.google.com/o/oauth2/auth?test=' + b'x'*600
        with patch.object(hub,'copy_bytes',return_value=True) as copy:
            self.assertTrue(hub.copy_login_line(b'  '+address+b'\r\n'))
            self.assertFalse(hub.copy_login_line(address+b'...'))
            self.assertFalse(hub.copy_login_line(b'https://accounts.google.com.example/?bad'))
            self.assertFalse(hub.copy_login_line(b'https://auth.cloud.google/signin/...'))
            copy.assert_called_once_with(address)

    def test_signed_out_routes_to_guide(self):
        with patch.object(hub,'google_status',return_value=False):
            self.assertIn('signin',hub.attach_command('antigravity'))

    def test_sidebar_login_hint(self):
        lines = hub.sidebar_lines({}, [], 'codex', 32, native={'antigravity': {'signed_in': False}})
        self.assertIn(('Copy login: Ctrl+A, m', 'warn'), lines)

if __name__ == '__main__':
    unittest.main()
