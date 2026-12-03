"""The README is also the PyPI project page, where relative links don't work."""

import re
from pathlib import Path

ROOT = Path(__file__).parent.parent
REPO_FILES = re.compile(r"https://github\.com/Kazi1318914/Plotify/(?:blob|tree)/main/([^)#?\s]+)")
LINKS = re.compile(r"\]\(([^)\s]+)\)|(?:href|src)=\"([^\"]+)\"")


def _links():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    return [markdown or html for markdown, html in LINKS.findall(text)]


def test_readme_has_links():
    assert _links()


def test_readme_links_are_absolute():
    relative = [url for url in _links() if not url.startswith(("https://", "http://", "#"))]
    assert relative == [], "use full GitHub URLs; relative links break on PyPI"


def test_readme_links_into_the_repo_point_at_existing_files():
    missing = [
        url
        for url in _links()
        if (match := REPO_FILES.match(url)) and not (ROOT / match.group(1)).exists()
    ]
    assert missing == []
