"""Offline tests for the monitor. They never touch BOINC, the GPU or Windows.

Run from the repo root: python3 -I tests/test_monitor.py
"""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

MONITOR = Path(__file__).resolve().parents[1] / "monitor" / "Amicable cooldown.py"
LOCAL = Path(MONITOR.anchor) / "Offline test"
TRIAL = LOCAL / "EinsteinTrial"
RUNS, IN_USE = "not suspended", "suspended: computer is in use"


def load():
    # Functions read these globals, so replacing an entry replaces the call.
    return runpy.run_path(str(MONITOR))["main"].__globals__


class Paths(unittest.TestCase):
    def test_offline_import_without_localappdata(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("LOCALAPPDATA", None)
            monitor = load()
            with self.assertRaises(KeyError):
                monitor["trial_root"]()
            os.environ["LOCALAPPDATA"] = ""
            with self.assertRaises(ValueError):
                monitor["trial_root"]()

    @mock.patch.dict(os.environ, LOCALAPPDATA=str(LOCAL))
    def test_boinc_paths(self):
        monitor = load()
        process = monitor["subprocess"] = mock.Mock(CREATE_NO_WINDOW=0)
        monitor["boinc"]("--get_cc_status")
        call = process.run.call_args
        self.assertEqual(call.args[0], [TRIAL / "bin" / "boinccmd.exe", "--get_cc_status"])
        self.assertEqual(call.kwargs["cwd"], TRIAL / "data")

    @mock.patch.dict(os.environ, LOCALAPPDATA=str(LOCAL))
    def test_pause_marker(self):
        monitor = load()
        monitor["boinc"] = mock.Mock()
        monitor["suspended"] = mock.Mock(side_effect=[False, True, True, False])
        marker = TRIAL / "Amicable cooldown.paused"
        with (mock.patch.object(Path, "exists", side_effect=[False, True]),
              mock.patch.object(Path, "touch", autospec=True) as touch,
              mock.patch.object(Path, "unlink", autospec=True) as unlink):
            monitor["reconcile"]((85, 60))
            touch.assert_called_once_with(marker)
            monitor["reconcile"]((60, 60))
            unlink.assert_called_once_with(marker, missing_ok=True)

    def test_task_retries_at_sign_in_without_starting_duplicates(self):
        task = ET.parse(MONITOR.with_name("Amicable cooldown task.xml"))
        trigger = task.find("{*}Triggers/{*}LogonTrigger/{*}Repetition")
        self.assertEqual(trigger.findtext("{*}Interval"), "PT1M")
        self.assertIsNone(trigger.find("{*}Duration"))
        self.assertEqual(task.findtext("{*}Settings/{*}MultipleInstancesPolicy"), "IgnoreNew")

    def test_task_paths(self):
        task = ET.parse(MONITOR.with_name("Amicable cooldown task.xml"))
        action = task.find("{*}Actions/{*}Exec")
        self.assertEqual(action.findtext("{*}Arguments"),
                         r'-I -S -B "__LOCALAPPDATA__\EinsteinTrial\Amicable cooldown fallback.py" '
                         r'--repo "__WSL_REPO_UNC__\monitor\Amicable cooldown.py"')
        self.assertEqual(action.findtext("{*}WorkingDirectory"),
                         r"__LOCALAPPDATA__\EinsteinTrial")


class Start(unittest.TestCase):
    source = (
        b"import _monitor_probe as probe\r\n"
        b"probe.loaded()\r\n"
        b"def main(once=False, on_ready=None):\r\n"
        b"    probe.run(once, on_ready)\r\n"
        b"    probe.poll()\r\n"
        b'if __name__ == "__main__":\r\n'
        b'    main()\r\n'
        b"# End of monitor\r\n"
    )

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name) / "repo.py"
        self.fallback = Path(folder.name) / "local.py"
        self.repo.write_bytes(self.source)
        self.fallback.write_bytes(b"# previous monitor\n")
        self.old = self.fallback.read_bytes()
        self.monitor = load()
        self.local = self.monitor["main"] = mock.Mock()
        self.probe = mock.Mock()
        modules = mock.patch.dict(sys.modules, _monitor_probe=self.probe)
        modules.start()
        self.addCleanup(modules.stop)

    def start(self):
        self.monitor["start"](self.repo, self.fallback)

    def test_ready_saves_the_exact_bytes_that_ran(self):
        def run(once, on_ready):
            self.assertFalse(once)
            self.assertEqual(self.fallback.read_bytes(), self.old)
            self.repo.write_bytes(b"# changed after startup\n")
            on_ready()
            self.assertEqual(self.fallback.read_bytes(), self.source)

        self.probe.run.side_effect = run
        self.start()
        self.probe.run.assert_called_once()
        self.probe.poll.assert_called_once()
        self.local.assert_not_called()

    def test_no_refresh_before_ready(self):
        self.start()
        self.probe.run.assert_called_once_with(False, mock.ANY)
        self.assertTrue(callable(self.probe.run.call_args.args[1]))
        self.assertEqual(self.fallback.read_bytes(), self.old)
        self.local.assert_not_called()

    def test_missing_repo_runs_local(self):
        self.repo.unlink()
        self.start()
        self.local.assert_called_once()
        self.probe.loaded.assert_not_called()
        self.assertEqual(self.fallback.read_bytes(), self.old)

    def test_blocked_read_cannot_activate_repo_after_timeout(self):
        entered, release = threading.Event(), threading.Event()
        readers = []
        read = Path.read_bytes

        def blocked(path):
            if path == self.repo:
                readers.append(threading.current_thread())
                entered.set()
                if not release.wait(5):
                    raise TimeoutError("test did not release reader")
            return read(path)

        self.monitor["REPO_TIMEOUT"] = 0.05
        with mock.patch.object(Path, "read_bytes", blocked):
            try:
                self.start()
                self.assertTrue(entered.wait(1))
                self.assertTrue(readers[0].daemon)
                self.assertTrue(readers[0].is_alive())
                self.local.assert_called_once()
            finally:
                release.set()
                for reader in readers:
                    if reader is not threading.current_thread():
                        reader.join(2)
                        self.assertFalse(reader.is_alive())

        self.probe.loaded.assert_not_called()
        self.local.assert_called_once()
        self.assertEqual(self.fallback.read_bytes(), self.old)

    def test_failed_replace_preserves_local_and_monitor_keeps_polling(self):
        def fail_replace(src, dst):
            self.assertEqual(Path(dst), self.fallback)
            self.assertNotEqual(Path(src), self.fallback)
            self.assertEqual(Path(src).parent, self.fallback.parent)
            self.assertEqual(Path(src).read_bytes(), self.source)
            self.assertEqual(self.fallback.read_bytes(), self.old)
            raise OSError("replacement failed")

        self.probe.run.side_effect = lambda once, on_ready: on_ready()
        with self.assertLogs(level="ERROR"), mock.patch.object(os, "replace", side_effect=fail_replace) as replace:
            self.start()
        replace.assert_called_once()
        self.probe.poll.assert_called_once()
        self.local.assert_not_called()
        self.assertEqual(self.fallback.read_bytes(), self.old)

    def test_partial_write_keeps_previous_fallback(self):
        make_temp = tempfile.NamedTemporaryFile

        def short_write(**kwargs):
            file = make_temp(**kwargs)
            write = file.write
            file.write = lambda data: write(data[:1])
            return file

        self.probe.run.side_effect = lambda once, on_ready: on_ready()
        with self.assertLogs(level="ERROR"), mock.patch.object(tempfile, "NamedTemporaryFile", short_write):
            self.start()
        self.probe.poll.assert_called_once()
        self.assertEqual(self.fallback.read_bytes(), self.old)
        self.assertCountEqual(self.repo.parent.iterdir(), [self.repo, self.fallback])

    def test_truncated_before_entry_point_keeps_previous_monitor(self):
        self.repo.write_bytes(self.source.split(b"if __name__")[0])
        self.start()
        self.local.assert_called_once()
        self.probe.loaded.assert_not_called()
        self.assertEqual(self.fallback.read_bytes(), self.old)

    def test_bad_repo_syntax_runs_local(self):
        self.repo.write_bytes(b"def main(\n# End of monitor\n")
        self.start()
        self.local.assert_called_once()
        self.assertEqual(self.fallback.read_bytes(), self.old)

    def test_ready_requires_both_temperatures_and_boinc(self):
        running = "CPU status\nnot suspended\nGPU status\nnot suspended"
        for reading, power_status, project, ready in [
            (OSError("missing memory sensor"), running, (False, False), False),
            ((60, 65), running, OSError("BOINC unavailable"), False),
            ((60, 65), OSError("No CPU/GPU status"), (False, False), False),
            ((60, 65), "CPU status\nsuspended: user", (False, False), False),
            ((60, 65), "CPU status\n?\nGPU status\nnot suspended", (False, False), False),
            ((60, 65), running, (False, False), True),
        ]:
            with self.subTest(reading=reading, power_status=power_status, project=project):
                monitor = load()
                arc = Card(125000)
                arc.read = mock.Mock(side_effect=[reading])
                ct = mock.Mock()
                ct.get_last_error.return_value = 0
                monitor.update(
                    ct=ct, logging=mock.Mock(), RotatingFileHandler=mock.Mock(),
                    trial_root=lambda: self.fallback.parent,
                    Arc=lambda: arc, boinc=mock.Mock(side_effect=[power_status]),
                    reconcile=mock.Mock(side_effect=[project]),
                )
                on_ready = mock.Mock()
                monitor["main"](once=True, on_ready=on_ready)
                self.assertEqual(on_ready.call_count, int(ready))


class Card:
    def __init__(self, limit):
        self.limit = limit

    def power_limit(self, milliwatts=None):
        if milliwatts:
            self.limit = milliwatts
        return self.limit


class PowerLimit(unittest.TestCase):
    def check(self, boinc, start, want):
        monitor = load()
        monitor["boinc"] = boinc
        card = Card(start)
        monitor["match_power_limit"](card)
        self.assertEqual(card.limit, want)

    def test_follows_cpu_and_gpu_status(self):
        for cpu, gpu, start, want in [
            (RUNS, RUNS, 190000, 125000),
            (RUNS, RUNS, 125000, 125000),
            (RUNS, RUNS, 150000, 125000),
            # The December 25 bug: only the CPU line says "in use".
            (IN_USE, RUNS, 125000, 190000),
            (IN_USE, RUNS, 190000, 190000),
            (IN_USE, RUNS, 150000, 150000),
            (RUNS, IN_USE, 125000, 190000),
            (IN_USE, IN_USE, 125000, 190000),
        ]:
            with self.subTest(cpu=cpu, gpu=gpu, start=start):
                self.check(lambda *a: (
                    "network connection status: x\r\n"
                    f"CPU status\r\n    {cpu}\r\n    current mode: x\r\n"
                    f"GPU status\r\n    {gpu}\r\n    current mode: x\r\n"), start, want)

    def test_boinc_unreachable_restores_stock(self):
        for error in (subprocess.TimeoutExpired("boinccmd", 5), FileNotFoundError()):
            def boinc(*args):
                raise error
            with self.subTest(error=error):
                self.check(boinc, 125000, 190000)


class Pausing(unittest.TestCase):
    def test_thresholds(self):
        action = load()["action"]
        self.assertIsNone(action((84, 84), False, False))
        self.assertEqual(action((85, 60), False, False), "suspend")
        self.assertEqual(action((60, 85), False, False), "suspend")
        self.assertEqual(action(None, False, False), "suspend")  # sensor lost
        self.assertIsNone(action((60, 75), True, True))
        self.assertEqual(action((74, 74), True, True), "resume")
        self.assertIsNone(action((50, 50), True, False))  # paused by a person

    def test_stuck_memory_reading_is_refreshed(self):
        with mock.patch.dict(os.environ, LOCALAPPDATA=str(LOCAL)):
            monitor = load()
            monitor.update(logging=mock.Mock(), RotatingFileHandler=mock.Mock())
            clock, calls, fixed = [0.0], [], []

            def temps():
                return max(49, 85 - clock[0] / 10), 56 if fixed else 86

            def refresh():
                calls.append(clock[0])
                if clock[0] >= 700:
                    fixed.append(True)

            class Done(Exception):
                pass

            def sleep(seconds):
                clock[0] += seconds
                if clock[0] > 1500:
                    raise Done

            create = type("CreateMutexW", (), {"__call__": lambda self, *a: 1})()
            monitor.update(
                Arc=type("Arc", (), {"read": lambda self: temps(),
                                     "power_limit": lambda self, mw=None: 125000}),
                boinc_may_use_gpu=lambda: True,
                reconcile=lambda t: (max(t) >= 75,) * 2,
                refresh_memory_reading=refresh,
                ct=types.SimpleNamespace(
                    WinDLL=lambda *a, **k: types.SimpleNamespace(CreateMutexW=create),
                    get_last_error=lambda: 0),
                time=types.SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
            with self.assertRaises(Done):
                monitor["main"]()
            handler = monitor["RotatingFileHandler"]
            self.assertEqual(handler.call_args.args[0], TRIAL / "Amicable cooldown.log")
        # First at 6 minutes, then every 5 minutes until the reading drops.
        self.assertEqual(calls, [360, 660, 960])


class AmicablePair(unittest.TestCase):
    def test_each_number_is_the_sum_of_the_other_ones_divisors(self):
        a = {3: 2, 5: 1, 7: 2, 19: 1, 12671: 1, 728869: 1, 4107707: 1}
        b = {3: 2, 5: 1, 19: 1, 43: 1, 79: 1, 19013: 1, 41381: 1, 780803: 1}

        def number_and_sum(factors):
            number = total = 1
            for prime, power in factors.items():
                self.assertTrue(all(prime % d for d in range(2, int(prime**.5) + 1)))
                number *= prime**power
                total *= (prime**(power + 1) - 1) // (prime - 1)
            return number, total - number

        self.assertEqual(number_and_sum(a), (1589359064441918826735, 1784246134642660603665))
        self.assertEqual(number_and_sum(b), (1784246134642660603665, 1589359064441918826735))


if __name__ == "__main__":
    unittest.main()
