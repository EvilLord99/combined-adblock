import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build import parse_rules, extract_domains


class FilterParserTests(unittest.TestCase):
    def test_preserves_cosmetic_rules_and_exceptions(self):
        source = """
! ordinary comment
example.com##.advert
example.com#@#.keep
example.com#$#body{display:none!important}
example.com#?#.sponsored
example.com#%#//scriptlet('abort-on-property-read', 'foo')
"""
        rules = parse_rules(source)
        self.assertEqual(len(rules), 5)
        self.assertIn("example.com##.advert", rules)
        self.assertIn("example.com#@#.keep", rules)

    def test_converts_hosts_entries(self):
        rules = parse_rules("0.0.0.0 ads.example.com tracker.example.org\n127.0.0.1 localhost\n")
        self.assertEqual(
            rules,
            ["||ads.example.com^", "||tracker.example.org^"],
        )

    def test_converts_plain_domains(self):
        self.assertEqual(parse_rules("ads.example.com\n"), ["||ads.example.com^"])

    def test_preserves_network_and_exception_rules(self):
        rules = parse_rules("||ads.example.com^\n@@||safe.example.com^\n||x.example/a.js$script\n")
        self.assertEqual(
            rules,
            ["||ads.example.com^", "@@||safe.example.com^", "||x.example/a.js$script"],
        )

    def test_ignores_comments_and_malformed_rows(self):
        self.assertEqual(parse_rules("! comment\n# comment\nnot a rule\n"), [])

    def test_extracts_domains_from_simple_domain_rules(self):
        rules = ["||ads.example.com^", "||cdn.example.org^", "||example.com/path$script"]
        self.assertEqual(extract_domains(rules), ["ads.example.com", "cdn.example.org"])


if __name__ == "__main__":
    unittest.main()
