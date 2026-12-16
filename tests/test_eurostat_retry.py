"""Eurostat downloads retry server errors and give up on bad queries."""
import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import eurostat as es  # noqa: E402


def http_error(code):
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(b""))


class Ok:
    def __enter__(self):
        return io.BytesIO(b'{"ok": 1}')

    def __exit__(self, *a):
        return False


class Retry(unittest.TestCase):
    def test_500_then_ok(self):
        waits = []
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(500), http_error(503), Ok()]):
            self.assertEqual(es.download("https://example.org/x", sleep=waits.append), {"ok": 1})
        self.assertEqual(waits, [10, 30])

    def test_gives_up(self):
        with mock.patch("urllib.request.urlopen", side_effect=[http_error(500)] * 4):
            with self.assertRaises(urllib.error.HTTPError):
                es.download("https://example.org/x", sleep=lambda s: None)

    def test_bad_query_not_retried(self):
        m = mock.Mock(side_effect=[http_error(400), Ok()])
        with mock.patch("urllib.request.urlopen", m):
            with self.assertRaises(urllib.error.HTTPError):
                es.download("https://example.org/x", sleep=lambda s: None)
        self.assertEqual(m.call_count, 1)


if __name__ == "__main__":
    unittest.main()
