import ipaddress
import re
import urllib.request
from pathlib import Path

SOURCES = {
    "OISD Big": "https://big.oisd.nl/",
    "HaGeZi Pro": "https://cdn.jsdelivr.net/gh/hagezi/dns-blocklists@latest/adblock/pro.txt",
    "StevenBlack": "https://raw.githubusercontent.com/StevenBlack/hosts/master/alternates/fakenews-gambling-social/hosts",
    "GoodbyeAds": "https://raw.githubusercontent.com/jerryn70/GoodbyeAds/master/Formats/GoodbyeAds-AdBlock-Filter.txt",
    "AdGuard DNS": "https://adguardteam.github.io/AdGuardSDNSFilter/Filters/filter.txt",
    "Anti-Adblock": "https://easylist-downloads.adblockplus.org/antiadblockfilters.txt",
}

OUTPUT = Path("docs/combined.txt")

DOMAIN = re.compile(
    r"^(?:\*\.)?(?:[a-zA-Z0-9_-]+\.)+[a-zA-Z]{2,}$"
)

def download(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CombinedAdblockBuilder/1.0"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode("utf-8", errors="replace")

def parse_rules(content):
    rules = []

    for raw in content.splitlines():
        line = raw.strip()

        if not line or line.startswith(("!", "#")):
            continue

        parts = line.split()

        # Convert hosts-file entries into adblock rules
        if len(parts) >= 2:
            try:
                ipaddress.ip_address(parts[0])
                for domain in parts[1:]:
                    domain = domain.lower().rstrip(".")
                    if DOMAIN.fullmatch(domain):
                        rules.append(f"||{domain}^")
                continue
            except ValueError:
                pass

        # Preserve existing AdBlock-compatible syntax
        if line.startswith((
            "||", "@@||", "|", "/", "*",
            "##", "#@#", "#$#", "#?#"
        )):
            if not any(c.isspace() for c in line):
                rules.append(line)
            continue

        # Convert plain domain entries
        if DOMAIN.fullmatch(line):
            rules.append(f"||{line.lower()}^")

    return rules


def main():
    combined = []
    seen = set()
    stats = []

    # Download every source before replacing the existing output
    for name, url in SOURCES.items():
        print(f"Downloading: {name}")
        content = download(url)
        rules = parse_rules(content)

        if not rules:
            raise RuntimeError(f"No usable rules found: {name}")

        before = len(combined)

        for rule in rules:
            key = rule.casefold()
            if key not in seen:
                seen.add(key)
                combined.append(rule)

        stats.append((name, len(rules), len(combined) - before))
        print(f"  Rules: {len(rules)}")

    header = [
        "! Title: Combined Adblock Filters",
        "! Description: Automatically combined filter sources",
        "! Homepage: https://github.com/",
        "! Expires: 1 day",
        "! Generated automatically by GitHub Actions",
        "!",
    ]

    for name, total, unique in stats:
        header.append(
            f"! {name}: {total} rules, {unique} new unique rules"
        )

    header.extend(["!", f"! Total unique rules: {len(combined)}", "!"])

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        "\n".join(header + combined) + "\n",
        encoding="utf-8"
    )

    print(f"Successfully generated {len(combined)} unique rules.")


if __name__ == "__main__":
    main()
