# tests/test_tools_runner.py
"""Unit tests for tracker.tools_runner."""
import subprocess
import sys
import unittest
from unittest.mock import MagicMock, patch


class TestRunScript(unittest.TestCase):
    def _collect(self, gen):
        return list(gen)

    def test_successful_run_emits_done(self):
        from tracker.tools_runner import run_script
        events = self._collect(run_script([sys.executable, "-c", "print('hello')"]))
        self.assertIn("data: [DONE]\n\n", events)

    def test_output_lines_are_sse_formatted(self):
        from tracker.tools_runner import run_script
        events = self._collect(run_script([sys.executable, "-c", "print('hello')"]))
        self.assertIn("data: hello\n\n", events)

    def test_nonzero_exit_emits_error(self):
        from tracker.tools_runner import run_script
        events = self._collect(run_script([sys.executable, "-c", "import sys; sys.exit(2)"]))
        self.assertTrue(any("[ERROR:2]" in e for e in events))
        self.assertNotIn("data: [DONE]\n\n", events)

    def test_missing_command_emits_error(self):
        from tracker.tools_runner import run_script
        events = self._collect(run_script(["/nonexistent/binary"]))
        self.assertTrue(any("[ERROR:1]" in e for e in events))

    def test_stderr_merged_into_stream(self):
        from tracker.tools_runner import run_script
        events = self._collect(
            run_script([sys.executable, "-c", "import sys; sys.stderr.write('err\\n')"])
        )
        self.assertIn("data: err\n\n", events)

    def test_blank_lines_not_emitted(self):
        from tracker.tools_runner import run_script
        events = self._collect(run_script([sys.executable, "-c", "print(''); print('ok')"]))
        self.assertNotIn("data: \n\n", events)
        self.assertIn("data: ok\n\n", events)
