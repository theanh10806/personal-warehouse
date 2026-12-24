"""Print the GitHub release notes of one version: packaging/release-notes/<version>.md, else its CHANGELOG.md section.

usage: python packaging/extract_notes.py 3.0.0 > notes.md
"""
import re
import sys
from pathlib import Path


def extract(changelog, version):
    m = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", changelog, re.S | re.M)
    return m.group(1).strip() if m else ""


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    version = sys.argv[1].lstrip("v")
    short = Path(__file__).resolve().parent / "release-notes" / f"{version}.md"
    text = Path(__file__).resolve().parents[1].joinpath("CHANGELOG.md").read_text(encoding="utf-8")
    notes = short.read_text(encoding="utf-8").strip() if short.is_file() else extract(text, version)
    print(notes or f"Release {sys.argv[1]}")
