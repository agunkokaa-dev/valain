import tomllib
from pathlib import Path

import valain

ROOT = Path(__file__).resolve().parents[2]


def test_the_version_is_the_same_everywhere() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    locked = tomllib.loads((ROOT / "uv.lock").read_text("utf-8"))["package"]
    assert valain.__version__ == project["version"]
    assert [p["version"] for p in locked if p["name"] == "valain"] == [project["version"]]
    notes = ROOT / "docs" / f"release-v{project['version'].removesuffix('.0')}.md"
    assert f"# Valain {project['version']}" in notes.read_text("utf-8")
