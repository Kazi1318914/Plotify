"""``plotify.__version__`` must match the version that gets published."""

import re
from pathlib import Path

import plotify


def test_version_matches_pyproject():
    pyproject = (Path(__file__).parent.parent / "pyproject.toml").read_text()
    published = re.search(r'^version = "(.+)"$', pyproject, re.MULTILINE).group(1)
    assert plotify.__version__ == published
