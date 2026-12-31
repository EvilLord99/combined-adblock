# Combined Adblock

Automatically generated combined adblocking filters from ten upstream sources.

## Subscription URLs

Use these raw GitHub URLs in a compatible adblocker:

- **Full combined filter:** `https://raw.githubusercontent.com/EvilLord99/combined-adblock/main/docs/combined.txt`
- **Domain-only list:** `https://raw.githubusercontent.com/EvilLord99/combined-adblock/main/docs/domains.txt`

The full filter is intended for Adblock Plus/uBlock Origin-compatible engines. The domain-only file is a simpler extraction and does not contain cosmetic rules or all advanced network-filter options.

## Included sources

Sources are configured in [`config/sources.json`](config/sources.json):

1. OISD Big
2. HaGeZi Pro
3. StevenBlack (fakenews, gambling and social variants)
4. GoodbyeAds
5. AdGuard DNS
6. EasyList Anti-Adblock
7. URLhaus (malicious URLs/domains)
8. HaGeZi Threat Intelligence Feeds (TIF)
9. uBlock Origin Badware Risks
10. AdGuard Annoyances

Only sources with `"enabled": true` are included. Each source has a `min_rules` safeguard to prevent an empty or unexpectedly tiny download from replacing the published files.

## Automation

GitHub Actions runs daily at **08:00 India Standard Time (02:30 UTC)**. You can also start it manually:

1. Open the repository's **Actions** tab.
2. Select **Update Combined Adblock Filters**.
3. Select **Run workflow**.

The workflow runs parser tests, downloads all enabled sources, validates the results, generates outputs and commits only when generated files have changed.

## Generated files

| File | Purpose |
|---|---|
| `docs/combined.txt` | Full merged filter list |
| `docs/domains.txt` | Extracted domain-only list |
| `docs/statistics.json` | Machine-readable source and output statistics |
| `reports/update-report.md` | Human-readable update report |

## Validation and safety

- Deduplicates rules case-insensitively while preserving first-seen order.
- Retains network rules, exceptions and cosmetic filters such as `##`, `#@#`, `#$#`, `#?#` and `#%#`.
- Converts hosts-file entries and plain domains into standard `||domain^` rules.
- Extracts only blocking domain rules into `domains.txt`; allowlist exceptions (`@@`) are excluded.
- Keeps cosmetic and annoyance rules in `combined.txt`, not in `domains.txt`.
- Retries transient download failures and limits source download size.
- Rejects sources below their configured minimum rule count.
- Stops if a source with a sufficiently large previous baseline suddenly loses more than 60% of its parsed rules.
- Writes generated files only after all sources have downloaded and passed validation.

A source update can legitimately change its rule count. If the safety check stops a run, inspect the upstream source and the workflow log before changing the historical baseline or minimum threshold.

## Local testing

Requires Python 3.10 or newer. No third-party Python packages are required.

```bash
python -m unittest discover -s scripts -p "test_*.py" -v
python scripts/build.py
```

## Notes

This repository combines third-party lists; each upstream list retains its own license and usage terms. Review the upstream projects before redistributing or modifying their content.
