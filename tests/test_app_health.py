import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from scripts import app_health


class AppHealthTests(unittest.TestCase):
    def run_main(self, args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = app_health.main(args)
        return result, output.getvalue()

    @patch("scripts.app_health.requests.get")
    def test_http_success(self, get):
        get.return_value = Mock(status_code=200)
        result, output = self.run_main(["http://example.test/"])
        self.assertEqual(result, 0)
        self.assertIn("UP: HTTP 200", output)
        get.assert_called_once_with("http://example.test/", timeout=5.0, verify=True)
        get.return_value.close.assert_called_once()

    @patch("scripts.app_health.requests.get")
    def test_http_error_statuses(self, get):
        for status in (404, 500):
            with self.subTest(status=status):
                get.return_value = Mock(status_code=status)
                result, output = self.run_main(["http://example.test/"])
                self.assertEqual(result, 1)
                self.assertIn(f"DOWN: HTTP {status}", output)

    @patch("scripts.app_health.requests.get")
    def test_timeout_connection_and_certificate_errors(self, get):
        cases = [
            (requests.exceptions.Timeout("late"), "timeout"),
            (requests.exceptions.ConnectionError("offline"), "connection error"),
            (requests.exceptions.SSLError("bad certificate"), "TLS certificate error"),
        ]
        for exception, message in cases:
            with self.subTest(message=message):
                get.side_effect = exception
                result, output = self.run_main(["https://example.test/"])
                self.assertEqual(result, 1)
                self.assertIn(message, output)

    @patch("scripts.app_health.requests.get")
    def test_retry_then_success(self, get):
        get.side_effect = [requests.exceptions.Timeout("late"), Mock(status_code=200)]
        result, output = self.run_main(["http://example.test/", "--retries", "1"])
        self.assertEqual(result, 0)
        self.assertEqual(get.call_count, 2)
        self.assertIn("attempt 2", output)

    @patch("scripts.app_health.requests.get", side_effect=requests.exceptions.Timeout("late"))
    def test_retry_exhaustion_returns_down(self, get):
        result, output = self.run_main(["http://example.test/", "--retries", "2"])
        self.assertEqual(result, 1)
        self.assertEqual(get.call_count, 3)
        self.assertIn("after 3 attempt(s)", output)

    @patch("scripts.app_health.time.monotonic", side_effect=[1.0, 3.0])
    @patch("scripts.app_health.requests.get", return_value=Mock(status_code=200))
    def test_slow_response_is_down(self, get, clock):
        result, output = self.run_main(["http://example.test/", "--max-response-time", "1"])
        self.assertEqual(result, 1)
        self.assertIn("response took", output)

    @patch("scripts.app_health.requests.get")
    def test_custom_ca_and_status(self, get):
        get.return_value = Mock(status_code=204)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ca.crt"
            path.write_text("test", encoding="utf-8")
            result, output = self.run_main(
                ["https://example.test/", "--ca-cert", str(path), "--expected-status", "204"]
            )
            self.assertEqual(result, 0)
            self.assertEqual(get.call_args.kwargs["verify"], str(path))
            self.assertIn("HTTP 204", output)

    def test_invalid_arguments(self):
        cases = [["ftp://example.test"], ["https://user:pass@example.test"],
                 ["http://example.test", "--timeout", "nan"],
                 ["http://example.test", "--retries", "-1"],
                 ["https://example.test", "--ca-cert", "missing-ca.crt"]]
        for args in cases:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    app_health.main(args)
                self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
