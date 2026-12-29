import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_https.sh"

# Stands in for curl. MISSES = how many times http:// answers 200 before it redirects.
FAKE_CURL = """#!/usr/bin/env bash
url="${@: -1}"; ALL="$*"
while [ $# -gt 1 ]; do [ "$1" = -o ] && body="$2"; shift; done
page() { [ "$BOT" = "$1" ] || [ "$BOT" = all ] && echo "<title>One moment, please...</title>" > "$body"; true; }
case "$ALL" in *-sSI*) echo "strict-transport-security: max-age=1"; exit 0;; esac
case "$url" in
  https://*) page https; echo -n "${HTTPS_CODE:-200} ";;
  http://www.*) echo -n "301 https://bulgariainnumbers.eu/";;
  *) n=$(cat "$COUNT" 2>/dev/null || echo 0); echo $((n + 1)) > "$COUNT"
     if [ "$n" -lt "${MISSES:-0}" ]; then page http; echo -n "200 "
     else echo -n "301 https://bulgariainnumbers.eu/inflation/"; fi;;
esac
"""


class CheckHttps(unittest.TestCase):
    def run_check(self, **env):
        with tempfile.TemporaryDirectory() as tmp:
            curl = Path(tmp) / "curl"
            curl.write_text(FAKE_CURL)
            curl.chmod(0o755)
            out = Path(tmp) / "output"
            out.touch()
            r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, env={
                **os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "COUNT": f"{tmp}/count",
                "GITHUB_OUTPUT": str(out), "TRIES": "3", "WAIT": "0", "FIRST_WAIT": "0", **env})
            return r.returncode, out.read_text()

    def test_all_good(self):
        self.assertEqual(self.run_check(), (0, ""))

    def test_one_missed_redirect_is_retried(self):
        self.assertEqual(self.run_check(MISSES="2"), (0, ""))

    def test_missing_redirect_is_reported_but_rules_stay(self):
        self.assertEqual(self.run_check(MISSES="99"), (1, ""))

    def test_bot_check_page_is_only_a_warning(self):
        self.assertEqual(self.run_check(MISSES="99", BOT="http"), (0, ""))

    def test_other_page_without_redirect_still_fails(self):
        self.assertEqual(self.run_check(MISSES="99", BOT="https"), (1, ""))

    def test_broken_https_takes_the_rules_out(self):
        for code in ("500", "301"):
            self.assertEqual(self.run_check(HTTPS_CODE=code), (1, "broken=true\n"))


if __name__ == "__main__":
    unittest.main()
