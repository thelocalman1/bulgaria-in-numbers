import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetch_inflation  # noqa: E402
import page_method  # noqa: E402


class MethodPage(unittest.TestCase):
    def test_builds_with_codes_and_live_thresholds(self):
        out = page_method.build(lambda t, d, p, b: b, lambda iso: iso)["method/index.html"]
        for code in ("prc_hicp_minr", "une_rt_m", "demo_gind", "nama_10_fte", "earn_mw_cur"):
            self.assertIn(code, out)
        self.assertIn(f"more than {fetch_inflation.MAX_MONTHLY_JUMP:g} percentage points", out)
        self.assertNotIn("—", out)
        self.assertNotIn("github", out.lower())


if __name__ == "__main__":
    unittest.main()
