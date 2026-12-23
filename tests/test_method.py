import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import page_method  # noqa: E402


class MethodPage(unittest.TestCase):
    def test_names_every_source_and_stays_short(self):
        out = page_method.build(lambda t, d, p, b: b)["method/index.html"]
        for inst, _what, paths in page_method.SOURCES:
            self.assertIn(inst, out)
            for path in paths:
                self.assertIn(f'href="{path}"', out)
        self.assertLess(len(re.sub(r"<[^>]+>", " ", out).split()), 600)
        self.assertNotIn("—", out)
        self.assertNotIn("github", out.lower())


if __name__ == "__main__":
    unittest.main()
