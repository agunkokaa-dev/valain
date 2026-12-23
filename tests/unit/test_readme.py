"""P2.7: what the README files tell people to do exists."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
READMES = [ROOT / "README.md", *sorted((ROOT / "src").rglob("README.md"))]
MAKEFILE = (ROOT / "Makefile").read_text("utf-8")
TARGETS = set(re.findall(r"^([a-z-]+):", MAKEFILE, re.M))


@pytest.mark.parametrize("path", READMES, ids=lambda p: p.parent.name)
def test_every_command_and_link_exists(path: Path) -> None:
    text = path.read_text("utf-8")
    named = {a or b for a, b in re.findall(r"^make ([a-z-]+)$|`make ([a-z-]+)`", text, re.M)}
    assert named <= TARGETS, named - TARGETS
    for link in re.findall(r"\]\((?!https?://|#)([^)#]+)", text):
        assert (path.parent / link).exists(), link


def test_the_one_command_runs_known_steps_in_order() -> None:
    steps = re.search(r"for step in (.*); do", MAKEFILE)
    assert steps is not None
    names = steps.group(1).split()
    assert set(names) <= TARGETS
    # The delisted pairs come from the archive, and nothing is frozen before it was compared.
    order = [names.index(n) for n in ("vision-download", "ft-download", "delisted", "audit")]
    assert order == sorted(order) and names[-1] == "snapshot"


def test_no_claims_about_profit() -> None:
    """Rule S3. The words are only allowed where the text says that it makes no such promise."""
    text = (ROOT / "README.md").read_text("utf-8").lower()
    assert "nothing here says that a strategy will earn money" in text
    for word in ("profitable", "guarantee", "returns of", "make money", "beat the market"):
        assert word not in text
