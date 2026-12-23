"""P2.7: what the README files tell people to do exists."""

import re
from decimal import Decimal
from pathlib import Path

import pytest

from valain.dsl.parser import parse

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs" / "examples"
READMES = [
    *(ROOT / "README.md", EXAMPLES / "README.md"),
    *sorted((ROOT / "src").rglob("README.md")),
]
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


def test_the_examples_are_those_of_the_language_description() -> None:
    spec = (ROOT / "docs" / "spec" / "dsl.md").read_text("utf-8")
    table = (EXAMPLES / "README.md").read_text("utf-8")
    files = {p.stem: p.read_text("utf-8") for p in EXAMPLES.glob("*.dsl")}
    assert len(files) == 5
    for name, source in files.items():
        strategy = parse(source)
        assert strategy.name == name and f"```\n{source.strip()}\n```" in spec
        count = 1
        for _, tree in strategy.lets:
            if isinstance(tree, tuple) and tree[0] == "??":
                low, high = Decimal(str(tree[1])), Decimal(str(tree[2]))
                count *= int((high - low).scaleb(-int(low.as_tuple().exponent))) + 1
        row = next(ln for ln in table.splitlines() if f"({name}.dsl)" in ln)
        assert row.endswith(f"| {strategy.timeframe} | {count} |")


def test_no_claims_about_profit() -> None:
    """Rule S3. The words are only allowed where the text says that it makes no such promise."""
    text = (ROOT / "README.md").read_text("utf-8").lower()
    assert "nothing here says that a strategy will earn money" in text
    for word in ("profitable", "guarantee", "returns of", "make money", "beat the market"):
        assert word not in text
