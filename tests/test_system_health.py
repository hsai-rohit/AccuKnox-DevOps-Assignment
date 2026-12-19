import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import system_health


class SystemHealthTests(unittest.TestCase):
    def setUp(self):
        self.cpu = patch.object(system_health.psutil, "cpu_percent", return_value=20.0)
        self.memory = patch.object(
            system_health.psutil, "virtual_memory", return_value=SimpleNamespace(percent=30.0)
        )
        self.disk = patch.object(
            system_health.psutil, "disk_usage", return_value=SimpleNamespace(percent=40.0)
        )
        self.pids = patch.object(system_health.psutil, "pids", return_value=[1, 2])
        for item in (self.cpu, self.memory, self.disk, self.pids):
            item.start()
            self.addCleanup(item.stop)

    def run_main(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = system_health.main(args)
        return result, output.getvalue()

    def test_normal_metrics(self):
        result, output = self.run_main([])
        self.assertEqual(result, 0)
        self.assertIn("OK CPU: 20.0%", output)
        self.assertIn("OK Processes: 2", output)

    def test_each_threshold_triggers_alert(self):
        for flag, name in [("--cpu-threshold", "CPU"), ("--memory-threshold", "Memory"),
                           ("--disk-threshold", "Disk"), ("--max-processes", "Processes")]:
            with self.subTest(name=name):
                result, output = self.run_main([flag, "1"])
                self.assertEqual(result, 1)
                self.assertIn("ALERT " + name, output)

    def test_equal_threshold_is_not_exceeded(self):
        result, output = self.run_main(["--cpu-threshold", "20", "--max-processes", "2"])
        self.assertEqual(result, 0)
        self.assertIn("OK CPU", output)

    def test_optional_logging_appends(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "health.log"
            self.run_main(["--log-file", str(path)])
            self.run_main(["--log-file", str(path)])
            self.assertEqual(path.read_text(encoding="utf-8").count("OK CPU"), 2)

    def test_metric_failure(self):
        with patch.object(system_health.psutil, "disk_usage", side_effect=OSError("bad path")):
            with contextlib.redirect_stderr(io.StringIO()) as error:
                self.assertEqual(system_health.main(["--disk-path", "/missing"]), 2)
            self.assertIn("bad path", error.getvalue())

    def test_log_failure_returns_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing" / "health.log"
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(system_health.main(["--log-file", str(path)]), 2)

    def test_invalid_arguments(self):
        for args in (["--cpu-threshold", "nan"], ["--disk-threshold", "101"],
                     ["--max-processes", "-1"]):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    system_health.main(args)
                self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
