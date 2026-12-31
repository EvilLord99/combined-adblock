#!/usr/bin/env python3
"""Download, validate, merge and report the configured adblock filter sources."""

from __future__ import annotations

import ipaddress
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "sources.json"
OUTPUT = ROOT / "docs" / "combined.txt"
DOMAINS_OUTPUT = ROOT / "docs" / "domains.txt"
STATS_OUTPUT = ROOT / "docs" / "statistics.json"
REPORT_OUTPUT = ROOT / "reports" / "update-report.md"
USER_AGENT = "CombinedAdblockUpdater/2.0 (+https://github.com/EvilLord99/combined-adblock)"
TIMEOUT_SECONDS = 120
MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024
RETRIES = 3

DOMAIN_RE = re.compile(
    r"^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+"
    r"[a-zA-Z]{2,63}\.?$"
)
COSMETIC_MARKERS = ("#@#", "##", "#$#", "#?#", "#%#")
ADBLOCK_PREFIXES = ("||", "@@||", "@@", "|", "/", "*")
DOMAIN_RULE_RE = re.compile(r"^\|\|([a-zA-Z0-9.-]+)\^")


def download(url: str) -> str:
    """Download a source with a size limit and a small retry policy."""
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "text/plain,*/*;q=0.8"},
    )
    last_error: Exception | None = None

    for attempt in range(1, RETRIES + 1):
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                payload = response.read(MAX_DOWNLOAD_BYTES + 1)
                if len(payload) > MAX_DOWNLOAD_BYTES:
                    raise RuntimeError(f"Download exceeds {MAX_DOWNLOAD_BYTES} bytes: {url}")
                charset = response.headers.get_content_charset() or "utf-8"
                return payload.decode(charset, errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError, RuntimeError) as exc:
            last_error = exc
            if attempt < RETRIES:
                time.sleep(attempt * 2)

    raise RuntimeError(f"Download failed after {RETRIES} attempts: {url}: {last_error}")


def is_hosts_entry(line: str) -> list[str] | None:
    """Return hostnames from a hosts-file row, or None if it isn't one."""
    parts = line.split()
    if len(parts) < 2:
        return None
    try:
        ipaddress.ip_address(parts[0])
    except ValueError:
        return None

    result = []
    for item in parts[1:]:
        host = item.strip().lower().rstrip(".")
        if host in {"localhost", "localhost.localdomain", "broadcasthost"}:
            continue
        if DOMAIN_RE.fullmatch(host):
            result.append(f"||{host}^")
    return result


def parse_rules(content: str) -> list[str]:
    """Parse hosts and common Adblock Plus/uBlock-compatible filter syntax.

    Cosmetic rules are deliberately checked before generic '#' comments so
    selectors such as example.com##.ad and #@# exceptions are retained.
    """
    rules: list[str] = []

    for raw in content.lstrip("\ufeff").splitlines():
        line = raw.strip()
        if not line:
            continue

        # Hosts format must be detected before normal filter parsing.
        hosts_rules = is_hosts_entry(line)
        if hosts_rules is not None:
            rules.extend(hosts_rules)
            continue

        if line.startswith("!") or line.startswith("[Adblock"):
            continue

        # Cosmetic filtering and cosmetic exceptions.
        if any(marker in line for marker in COSMETIC_MARKERS):
            # Selectors and scriptlet arguments may legitimately contain spaces.
            rules.append(line)
            continue

        # Remaining hash-prefixed lines are comments, not filter rules.
        if line.startswith("#"):
            continue

        # Filter rules must be a single token. This also rejects malformed rows.
        if any(ch.isspace() for ch in line):
            continue

        # Preserve network filters, exceptions, scriptlets and other ABP syntax.
        if line.startswith(ADBLOCK_PREFIXES):
            rules.append(line)
            continue

        # Plain domain-only lists are converted to standard network rules.
        candidate = line.lower().rstrip(".")
        if DOMAIN_RE.fullmatch(candidate):
            rules.append(f"||{candidate}^")

    return rules


def load_config() -> list[dict[str, Any]]:
    data = json.loads(CONFIG.read_text(encoding="utf-8"))
    entries = [item for item in data.get("sources", []) if item.get("enabled", True)]
    if not entries:
        raise RuntimeError("No enabled sources were found in config/sources.json")
    for item in entries:
        if not item.get("name") or not item.get("url"):
            raise RuntimeError(f"Invalid source entry: {item}")
    return entries


def load_previous_stats() -> dict[str, Any]:
    if not STATS_OUTPUT.exists():
        return {}
    try:
        return json.loads(STATS_OUTPUT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        print("WARNING: Previous statistics could not be read; skipping historical checks.")
        return {}


def extract_domains(rules: list[str]) -> list[str]:
    """Extract only blocking domain rules; never turn allowlist rules into blocks.

    Domain output intentionally excludes exceptions, cosmetic filters, URL/path
    rules, and advanced rules that cannot be represented safely as DNS domains.
    """
    domains: set[str] = set()
    for rule in rules:
        # An exception is an allow rule. It must never enter a blocking domain list.
        if rule.startswith("@@"):
            continue

        match = DOMAIN_RULE_RE.match(rule)
        if not match:
            continue

        host = match.group(1).lower().strip(".")
        if DOMAIN_RE.fullmatch(host):
            domains.add(host)

    return sorted(domains)


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8", newline="\n")
    temporary.replace(path)


def main() -> None:
    config = load_config()
    previous = load_previous_stats()
    previous_sources = previous.get("sources", {})
    all_rules: list[str] = []
    seen: set[str] = set()
    source_stats: dict[str, dict[str, int | str]] = {}
    failed_sources: list[str] = []

    for source in config:
        name, url = source["name"], source["url"]
        print(f"Downloading {name}: {url}")
        content = download(url)
        parsed = parse_rules(content)
        minimum = int(source.get("min_rules", 1))

        if len(parsed) < minimum:
            raise RuntimeError(
                f"{name} returned only {len(parsed)} usable rules; minimum is {minimum}. "
                "No output files have been replaced."
            )

        old_count = previous_sources.get(name, {}).get("parsed_rules")
        if isinstance(old_count, int) and old_count >= 5000 and len(parsed) < old_count * 0.40:
            raise RuntimeError(
                f"{name} dropped from {old_count} to {len(parsed)} parsed rules "
                "(over 60% reduction). Review the source before publishing."
            )

        unique_added = 0
        for rule in parsed:
            key = rule.casefold()
            if key not in seen:
                seen.add(key)
                all_rules.append(rule)
                unique_added += 1

        source_stats[name] = {
            "url": url,
            "parsed_rules": len(parsed),
            "new_unique_rules": unique_added,
            "duplicates_removed": len(parsed) - unique_added,
        }
        print(f"  Parsed: {len(parsed):,}; new unique: {unique_added:,}")

    if not all_rules:
        raise RuntimeError("No rules were generated; refusing to replace existing output.")

    domains = extract_domains(all_rules)
    generated_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    header = [
        "! Title: Combined Adblock Filters",
        "! Description: Combined network and cosmetic filters from configured sources",
        "! Homepage: https://github.com/EvilLord99/combined-adblock",
        "! Expires: 1 day",
        "! Generated automatically by GitHub Actions",
        f"! Last updated: {generated_at}",
        "!",
    ]
    for name, stats in source_stats.items():
        header.append(
            f"! {name}: {stats['parsed_rules']:,} parsed, "
            f"{stats['new_unique_rules']:,} new unique"
        )
    header.extend(["!", f"! Total unique rules: {len(all_rules):,}", "!"])

    combined_text = "\n".join(header + all_rules) + "\n"
    domains_text = (
        "! Domain-only extraction from the combined network filter rules\n"
        f"! Generated: {generated_at}\n"
        f"! Total domains: {len(domains):,}\n!\n"
        + "\n".join(domains)
        + "\n"
    )

    statistics = {
        "generated_at": generated_at,
        "total_unique_rules": len(all_rules),
        "total_domains": len(domains),
        "sources": source_stats,
    }
    report_lines = [
        "# Adblock update report",
        "",
        f"- Generated (UTC): {generated_at}",
        f"- Total unique rules: {len(all_rules):,}",
        f"- Extracted domains: {len(domains):,}",
        "",
        "| Source | Parsed rules | New unique rules | Duplicates removed |",
        "|---|---:|---:|---:|",
    ]
    for name, stats in source_stats.items():
        report_lines.append(
            f"| {name} | {stats['parsed_rules']:,} | "
            f"{stats['new_unique_rules']:,} | "
            f"{stats['duplicates_removed']:,} |"
        )
    report_lines += [
        "",
        "The updater stops before publishing if a source is empty, falls below its configured "
        "minimum, or drops by more than 60% compared with the previous successful run "
        "(for sources with at least 5,000 previous rules).",
        "",
    ]

    # All downloads and validation complete before any generated file is replaced.
    atomic_write(OUTPUT, combined_text)
    atomic_write(DOMAINS_OUTPUT, domains_text)
    atomic_write(STATS_OUTPUT, json.dumps(statistics, indent=2, ensure_ascii=False) + "\n")
    atomic_write(REPORT_OUTPUT, "\n".join(report_lines))

    print(
        f"SUCCESS: {len(all_rules):,} unique rules and {len(domains):,} domains generated."
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
