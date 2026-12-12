import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import deploy_ftps as d  # noqa: E402

CPANEL = "# php -- BEGIN cPanel-generated handler, do not edit\nAddHandler application/x-httpd-ea-php83 .php\n# php -- END\n"


class Htaccess(unittest.TestCase):
    def test_keeps_cpanel_lines_and_puts_rules_first(self):
        m = d.merge_rules(CPANEL)
        self.assertTrue(m.startswith(d.BEGIN))
        self.assertIn(CPANEL, m)

    def test_merge_is_stable_and_reversible(self):
        m = d.merge_rules(CPANEL)
        self.assertEqual(d.merge_rules(m), m)
        self.assertEqual(d.strip_rules(m), CPANEL)

    def test_empty_file(self):
        self.assertEqual(d.merge_rules(""), d.HTTPS_RULES)
        self.assertEqual(d.strip_rules(d.HTTPS_RULES), "")

    def test_certificate_renewal_path_is_exempt(self):
        self.assertEqual(d.HTTPS_RULES.count(r"!^/\.well-known/"), 2)


if __name__ == "__main__":
    unittest.main()
