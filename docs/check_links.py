"""Check that relative links/images in the documentation resolve to existing files.

Usage: python docs/check_links.py   (from the repo root; exits 1 if something is broken)
Anchors (#...) and absolute URLs are ignored; markdown and HTML (<img src>, <a href>) forms are checked.
"""

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
FILES = ["README.md", "README.en.md", "AI_ASSISTANT.md", "AI_ASSISTANT.en.md", "CHANGELOG.md", "SECURITY.md",
         "docs/SECURITY.md", "docs/assets/capture/README.md"]
PATTERNS = [re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)"), re.compile(r"""(?:src|href)=["']([^"']+)["']""")]


def main() -> int:
    bad = 0
    for rel in FILES:
        path = ROOT / rel
        if not path.exists():
            print(f"MISSING DOC {rel}")
            bad += 1
            continue
        text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
        for pat in PATTERNS:
            for target in pat.findall(text):
                if re.match(r"^(https?:|mailto:|#)", target):
                    continue
                dest = (path.parent / unquote(target.split("#")[0])).resolve()
                if not dest.exists():
                    print(f"BROKEN {rel}: {target}")
                    bad += 1
    headings = {f: len(re.findall(r"^#{1,6} ", (ROOT / f).read_text(encoding="utf-8"), flags=re.M)) for f in ("README.md", "README.en.md")}
    print("heading counts:", headings)
    if len(set(headings.values())) != 1:
        print("README heading counts differ")
        bad += 1
    print("OK" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
