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

    def test_extracts_only_blocking_domains(self):
        rules = [
            "||ads.example.com^",
            "||cdn.example.org^",
            "@@||safe.example.com^",
            "||example.com/path$script",
            "example.com##.ad",
            "@@||allowed.example.net^$document",
        ]
        self.assertEqual(
            extract_domains(rules),
            ["ads.example.com", "cdn.example.org"],
        )

    def test_allowlist_never_becomes_a_blocking_domain(self):
        rules = parse_rules("@@||safe.example.com^\n||blocked.example.com^\n")
        self.assertEqual(extract_domains(rules), ["blocked.example.com"])

    def test_hosts_entries_are_extracted_as_domains(self):
        rules = parse_rules("0.0.0.0 ads.example.com tracker.example.org\n")
        self.assertEqual(
            extract_domains(rules),
            ["ads.example.com", "tracker.example.org"],
        )


if __name__ == "__main__":
    unittest.main()
