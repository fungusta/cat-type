"""Regression tests for live CI output and hung-test diagnostics."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest

from scripts import run_ci_tests


class CiRunnerTests(unittest.TestCase):
    def test_streams_progress_before_child_exits_and_preserves_exit_code(self):
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory) / 'release'

            class Output(io.StringIO):
                def write(self, value):
                    if 'child ready' in value:
                        release.touch()
                    return super().write(value)

            output = Output()
            code = (
                "import pathlib,time,sys; print('child ready', end='', flush=True); "
                f"p=pathlib.Path({str(release)!r}); "
                "deadline=time.monotonic()+3\n"
                "while not p.exists() and time.monotonic()<deadline: time.sleep(.01)\n"
                "sys.exit(7 if p.exists() else 8)"
            )
            with contextlib.redirect_stdout(output):
                result, captured = run_ci_tests._run_streaming(
                    [sys.executable, '-u', '-c', code], timeout=5
                )
            self.assertEqual(result, 7)
            self.assertEqual(captured, 'child ready')
            self.assertEqual(output.getvalue(), captured)

    def test_timeout_stops_child_and_reports_failure(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result, captured = run_ci_tests._run_streaming(
                [sys.executable, '-u', '-c', "import time; print('running'); time.sleep(30)"],
                timeout=2,
            )
        self.assertEqual(result, 124)
        self.assertIn('running', captured)
        self.assertIn('::error title=Test timeout::', output.getvalue())

    def test_timeout_is_bounded_when_descendant_inherits_output(self):
        import time
        output = io.StringIO()
        code = (
            "import subprocess,sys,time; "
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)']); "
            "print('descendant started', flush=True); time.sleep(30)"
        )
        started = time.monotonic()
        with contextlib.redirect_stdout(output):
            result, captured = run_ci_tests._run_streaming(
                [sys.executable, '-u', '-c', code], timeout=2,
            )
        self.assertEqual(result, 124)
        self.assertIn('descendant started', captured)
        self.assertLess(time.monotonic() - started, 5)

    def test_timeout_is_bounded_after_parent_exits_with_inherited_pipe(self):
        import time
        output = io.StringIO()
        code = (
            "import subprocess,sys; "
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(8)']); "
            "print('parent exiting', flush=True)"
        )
        started = time.monotonic()
        with contextlib.redirect_stdout(output):
            result, captured = run_ci_tests._run_streaming(
                [sys.executable, '-u', '-c', code], timeout=2,
            )
        self.assertEqual(result, 124)
        self.assertIn('parent exiting', captured)
        self.assertLess(time.monotonic() - started, 5)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows job lifecycle')
    def test_timeout_kills_descendant_after_parent_exits(self):
        import time
        with tempfile.TemporaryDirectory() as directory:
            marker = Path(directory) / 'survived'
            descendant = f"import pathlib,time; time.sleep(4); pathlib.Path({str(marker)!r}).touch()"
            code = (
                "import subprocess,sys; "
                f"subprocess.Popen([sys.executable, '-c', {descendant!r}]); "
                "print('parent exiting', flush=True)"
            )
            with contextlib.redirect_stdout(io.StringIO()):
                result, captured = run_ci_tests._run_streaming(
                    [sys.executable, '-u', '-c', code], timeout=2,
                )
            self.assertEqual(result, 124)
            self.assertIn('parent exiting', captured)
            time.sleep(4.1)
            self.assertFalse(marker.exists(), 'orphan descendant survived timeout')

    def test_timeout_drains_pending_output_and_finishes_utf8_decoder(self):
        import time
        with tempfile.TemporaryDirectory() as directory:
            release = Path(directory) / 'release'

            class SlowOutput(io.StringIO):
                def write(self, value):
                    if 'ready' in value:
                        release.touch()
                        time.sleep(2.1)
                    return super().write(value)

            code = (
                "import pathlib,time,os; print('ready', flush=True); "
                f"p=pathlib.Path({str(release)!r})\n"
                "while not p.exists(): time.sleep(.01)\n"
                "os.write(1, b'final traceback\\n\\xe2\\x82'); time.sleep(30)"
            )
            output = SlowOutput()
            with contextlib.redirect_stdout(output):
                result, captured = run_ci_tests._run_streaming(
                    [sys.executable, '-u', '-c', code], timeout=2,
                )
            self.assertEqual(result, 124)
            self.assertIn('final traceback\n\ufffd', captured)

    def test_hung_unittest_emits_stack_before_timeout(self):
        from unittest.mock import patch
        import os
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            module = Path(directory) / 'test_hung_fixture.py'
            module.write_text('import unittest, time\nclass Hung(unittest.TestCase):\n def test_wait(self):\n  time.sleep(30)\n')
            with patch.dict(os.environ, {"PYTHONPATH": directory}), contextlib.redirect_stdout(output):
                result, captured = run_ci_tests._run_streaming(
                    run_ci_tests._test_command(['test_hung_fixture'], traceback_interval=.1),
                    timeout=2,
                )
        self.assertEqual(result, 124)
        self.assertIn('test_wait (test_hung_fixture.Hung.test_wait)', captured)
        self.assertIn('Timeout (', captured)
        self.assertIn('test_hung_fixture.py", line 4 in test_wait', captured)

    def test_main_dumps_stacks_only_shortly_before_the_timeout(self):
        # faulthandler reads other threads' stacks without the GIL and has
        # crashed busy Pillow tests on CI; dump only when a hang is likely.
        from unittest.mock import patch
        with patch.object(run_ci_tests, '_run_streaming', return_value=(0, '')) as run:
            self.assertEqual(run_ci_tests.main(), 0)
        command = run.call_args.args[0]
        timeout = run.call_args.kwargs.get('timeout', 480)
        bootstrap = command[command.index('-c') + 1]
        interval = float(bootstrap.split('dump_traceback_later(', 1)[1].split(',', 1)[0])
        self.assertGreaterEqual(interval, timeout - 60)
        self.assertLess(interval, timeout)

    def test_main_preserves_failure_details_from_streamed_stderr(self):
        from unittest.mock import patch
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            module = Path(directory) / 'test_runner_fixture.py'
            module.write_text('import unittest\nclass Failure(unittest.TestCase):\n def test_bad(self):\n  self.fail("100% broken")\n')
            import os
            env = dict(os.environ, PYTHONPATH=directory)
            with patch.dict(os.environ, env), patch.object(run_ci_tests, 'TEST_MODULES', ('test_runner_fixture',)), patch.object(sys, 'platform', 'darwin'), contextlib.redirect_stdout(output):
                result = run_ci_tests.main()
        self.assertEqual(result, 1)
        self.assertIn('::error title=Automated test failure::test_bad (test_runner_fixture.Failure.test_bad)', output.getvalue())
        self.assertIn('AssertionError: 100%25 broken', output.getvalue())


class ModuleIsolationTests(unittest.TestCase):
    """main() gives every module its own process and its own deadline."""

    def run_main(self, fixtures: dict[str, str], **overrides):
        from unittest.mock import patch
        import os
        output = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            for name, source in fixtures.items():
                (Path(directory) / f'{name}.py').write_text(source)
            env = {'PYTHONPATH': directory, 'CI_TEST_WORKERS': str(overrides.pop('workers', 2))}
            patches = [
                patch.dict(os.environ, env),
                patch.object(run_ci_tests, 'TEST_MODULES', tuple(fixtures)),
                patch.object(sys, 'platform', 'darwin'),
            ] + [patch.object(run_ci_tests, key, value) for key, value in overrides.items()]
            with contextlib.ExitStack() as stack:
                for active in patches:
                    stack.enter_context(active)
                stack.enter_context(contextlib.redirect_stdout(output))
                result = run_ci_tests.main()
        return result, output.getvalue()

    def test_state_leaked_by_one_module_cannot_reach_the_next(self):
        # In one shared process the second module sees the first one's leak,
        # the way leaked Tk roots once crashed unrelated Linux tests.
        result, output = self.run_main({
            'test_leaky_fixture': 'import os, unittest\nclass Leak(unittest.TestCase):\n def test_leak(self):\n  os.environ["CAT_TYPE_LEAK"] = "1"\n',
            'test_clean_fixture': 'import os, unittest\nclass Clean(unittest.TestCase):\n def test_clean(self):\n  self.assertIsNone(os.environ.get("CAT_TYPE_LEAK"))\n',
        }, workers=1)
        self.assertEqual(result, 0, output)

    def test_modules_run_at_the_same_time(self):
        rendezvous = (
            'import os, pathlib, tempfile, time, unittest\n'
            'class Meet(unittest.TestCase):\n'
            ' def test_meet(self):\n'
            '  here = pathlib.Path(os.environ["PYTHONPATH"])\n'
            '  (here / "{me}.ready").touch()\n'
            '  deadline = time.monotonic() + 10\n'
            '  while not (here / "{other}.ready").exists() and time.monotonic() < deadline: time.sleep(.02)\n'
            '  self.assertTrue((here / "{other}.ready").exists(), "modules ran one after another")\n'
        )
        result, output = self.run_main({
            'test_meet_a': rendezvous.format(me='a', other='b'),
            'test_meet_b': rendezvous.format(me='b', other='a'),
        }, workers=3)
        self.assertEqual(result, 0, output)

    def test_window_modules_take_turns(self):
        # Windows in parallel processes steal keyboard focus from each other
        # and crashed Tk on a shared Xvfb display, so GUI modules run singly.
        overlap_check = (
            'import os, pathlib, time, tkinter, unittest\n'
            'class Turn(unittest.TestCase):\n'
            ' def test_turn(self):\n'
            '  here = pathlib.Path(os.environ["PYTHONPATH"])\n'
            '  (here / "{me}.running").touch()\n'
            '  try:\n'
            '   deadline = time.monotonic() + 1.5\n'
            '   while time.monotonic() < deadline:\n'
            '    self.assertFalse((here / "{other}.running").exists(), "window modules overlapped")\n'
            '    time.sleep(.02)\n'
            '  finally:\n'
            '   (here / "{me}.running").unlink()\n'
        )
        result, output = self.run_main({
            'test_window_a': overlap_check.format(me='a', other='b'),
            'test_window_b': overlap_check.format(me='b', other='a'),
        }, workers=4)
        self.assertEqual(result, 0, output)

    def test_gui_detection_reads_the_module_source(self):
        self.assertTrue(run_ci_tests._uses_gui('tests.test_wardrobe'))
        self.assertTrue(run_ci_tests._uses_gui('tests.test_macos_secure_input'))
        self.assertFalse(run_ci_tests._uses_gui('tests.test_download_report'))
        self.assertFalse(run_ci_tests._uses_gui('tests.test_no_such_module'))

    def test_a_hung_module_is_named_and_does_not_sink_the_others(self):
        result, output = self.run_main({
            'test_hung_module_fixture': 'import time, unittest\nclass Hung(unittest.TestCase):\n def test_wait(self):\n  time.sleep(30)\n',
            'test_quick_module_fixture': 'import unittest\nclass Quick(unittest.TestCase):\n def test_ok(self):\n  pass\n',
        }, MODULE_TIMEOUT_SECONDS=3)
        self.assertEqual(result, 124)
        self.assertIn('::error title=Test timeout::test_hung_module_fixture exceeded 3 seconds', output)
        self.assertNotIn('::error title=Test timeout::test_quick_module_fixture', output)
        self.assertIn('test_quick_module_fixture passed', output)
        # The stack dump says where it hung.
        self.assertIn('test_hung_module_fixture.py", line 4 in test_wait', output)

    def test_passing_modules_fold_away_and_failing_ones_stay_open(self):
        result, output = self.run_main({
            'test_pass_fold_fixture': 'import unittest\nclass Ok(unittest.TestCase):\n def test_ok(self):\n  pass\n',
            'test_fail_open_fixture': 'import unittest\nclass Bad(unittest.TestCase):\n def test_bad(self):\n  self.fail("nope")\n',
        })
        self.assertEqual(result, 1)
        self.assertIn('::group::test_pass_fold_fixture passed', output)
        self.assertNotIn('::group::test_fail_open_fixture', output)
        self.assertIn('FAIL: test_bad (test_fail_open_fixture.Bad.test_bad)', output)


if __name__ == '__main__':
    unittest.main()
