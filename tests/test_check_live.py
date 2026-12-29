import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check_live.sh"

# Stands in for curl. BOT = how many requests get the host's bot check; TITLE = the live title.
FAKE_CURL = """#!/usr/bin/env bash
url="${@: -1}"
case "$*" in *-sI*|*-fsSI*) echo "content-type: image/png"; exit 0;; esac
while [ $# -gt 1 ]; do [ "$1" = -o ] && body="$2"; shift; done
[ -z "$DOWN" ] || exit 22
n=$(cat "$COUNT" 2>/dev/null || echo 0); echo $((n + 1)) > "$COUNT"
if [ "$n" -lt "${BOT:-0}" ]; then echo "<title>One moment, please...</title>" > "$body"; exit 0; fi
case "$url" in
  *sitemap.xml) echo "<loc>https://bulgariainnumbers.eu/inflation/</loc>";;
  *robots.txt) echo "Sitemap: x";;
  *embed*) echo '<body class="embed">';;
  *-wage/) echo "<title>Wages in Bulgaria</title>";;
  *) echo "<title>${TITLE:-Inflation}</title>";;
esac > "$body"
"""


class CheckLive(unittest.TestCase):
    def run_check(self, **env):
        with tempfile.TemporaryDirectory() as tmp:
            curl = Path(tmp) / "curl"
            curl.write_text(FAKE_CURL)
            curl.chmod(0o755)
            page = Path(tmp) / "site" / "inflation"
            page.mkdir(parents=True)
            (page / "index.html").write_text("<title>Inflation</title>")
            r = subprocess.run(["bash", str(SCRIPT)], capture_output=True, text=True, env={
                **os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", "COUNT": f"{tmp}/count",
                "SITE_DIR": f"{tmp}/site", "TRIES": "3", "WAIT": "0", "FIRST_WAIT": "0", **env})
            return r.returncode, "::warning::" in r.stdout, "match the build" in r.stdout

    def test_all_good(self):
        self.assertEqual(self.run_check(), (0, False, True))

    def test_bot_check_that_goes_away(self):
        self.assertEqual(self.run_check(BOT="2"), (0, False, True))

    def test_bot_check_that_stays_is_a_warning(self):
        self.assertEqual(self.run_check(BOT="99"), (0, True, False))

    def test_old_page_or_no_page_fails(self):
        self.assertEqual(self.run_check(TITLE="Old"), (1, False, False))
        self.assertEqual(self.run_check(DOWN="1"), (1, False, False))


if __name__ == "__main__":
    unittest.main()
