"""Log-only read of Telegram's public Bot API documentation: the rich-message method and types, and the
changelog entries that mention them. No token, no request to the bot API, nothing stored or sent.

Usage: python scripts/probe_telegram_rich.py [max_chars] [heading_regex]
  heading_regex narrows the API page to the headings it matches (default: any heading with 'rich').
"""
from __future__ import annotations

import html
import re
import sys

import requests

PAGES = {"api": "https://core.telegram.org/bots/api", "changelog": "https://core.telegram.org/bots/api-changelog"}
WORDS = re.compile(r"rich", re.IGNORECASE)


def text_of(page: str) -> list[str]:
    """Headings and paragraphs/rows in document order as plain text."""
    body = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.DOTALL)
    blocks = re.split(r"(?=<h[34][^>]*>)|</p>|</tr>|</li>", body)
    out = []
    for b in blocks:
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", b))).strip()
        if t:
            out.append(("## " if re.match(r"\s*<h[34]", b) else "") + t)
    return out


def sections(lines: list[str], heading: re.Pattern[str] = WORDS) -> list[str]:
    """Every heading matching `heading` (default: mentions 'rich'), with the lines up to the next heading."""
    out, keep = [], False
    for line in lines:
        if line.startswith("## "):
            keep = bool(heading.search(line))
        if keep:
            out.append(line)
    return out


def main() -> int:
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    heading = re.compile(sys.argv[2]) if len(sys.argv) > 2 else WORDS
    for name, url in PAGES.items():
        if name == "changelog" and len(sys.argv) > 2:
            continue  # a narrowed read is about the API page only
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "docs-probe"})
        except requests.RequestException as exc:
            print(f"{name}: {type(exc).__name__}")
            continue
        print(f"{name}: HTTP {r.status_code} bytes={len(r.content)}")
        if r.status_code != 200:
            continue
        lines = text_of(r.text)
        if name == "api":
            picked = sections(lines, heading)
        else:
            picked = [x for x in lines if WORDS.search(x) or x.startswith("## ")][:120]
        out = "\n".join(picked)
        print(out[:limit] or "(no matching section)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
