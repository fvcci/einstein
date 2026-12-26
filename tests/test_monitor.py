"""Offline tests for the monitor. They never touch BOINC, the GPU or Windows.

Run from the repo root: python3 -I tests/test_monitor.py
"""
import logging
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import types
import unittest

MONITOR = Path(__file__).resolve().parents[1] / "monitor" / "Amicable cooldown.py"
RUNS, IN_USE = "not suspended", "suspended: computer is in use"


def load(path=MONITOR):
    # Functions read these globals, so replacing an entry replaces the call.
    return runpy.run_path(str(path))["main"].__globals__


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
        with tempfile.TemporaryDirectory() as folder:
            # The monitor logs beside itself, so run a copy.
            monitor = load(shutil.copy(MONITOR, Path(folder) / "cooldown.py"))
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
            try:
                with self.assertRaises(Done):
                    monitor["main"]()
            finally:
                logging.shutdown()
                logging.getLogger().handlers.clear()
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
