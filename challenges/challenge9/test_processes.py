"""Regression for observed Windows taskkill outcome/exit-code disagreement."""
from types import SimpleNamespace
import subprocess
import unittest
from unittest.mock import Mock, patch

from break_it import stop_tree


class ProcessStopTests(unittest.TestCase):
    def test_vanished_descendant_exit_is_accepted_only_after_nonzero_child_exit(self):
        process = Mock(pid=12345)
        process.wait.return_value = 1
        with patch('break_it.os.name', 'nt'), patch('break_it.subprocess.run',
                return_value=SimpleNamespace(returncode=128)) as terminate:
            observed = stop_tree(process)
        self.assertEqual(observed, {'termination_tool_exit': 128, 'confirmed_child_exit': 1})
        self.assertEqual(terminate.call_args.args[0], ['taskkill', '/PID', '12345', '/T', '/F'])
        process.wait.assert_called_once_with(timeout=15)

    def test_surviving_child_is_not_mislabeled_terminated(self):
        process = Mock(pid=12345)
        process.wait.side_effect = subprocess.TimeoutExpired('owned-test', 15)
        with patch('break_it.os.name', 'nt'), patch('break_it.subprocess.run',
                return_value=SimpleNamespace(returncode=128)):
            with self.assertRaises(subprocess.TimeoutExpired): stop_tree(process)

    def test_normal_exit_does_not_establish_forced_kill(self):
        process = Mock(pid=12345)
        process.wait.return_value = 0
        with patch('break_it.os.name', 'nt'), patch('break_it.subprocess.run',
                return_value=SimpleNamespace(returncode=0)):
            with self.assertRaises(RuntimeError): stop_tree(process)
