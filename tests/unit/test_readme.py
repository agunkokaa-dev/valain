"""P2.7: what the README files tell people to do exists."""

import re
from decimal import Decimal
from pathlib import Path

import pytest

from valain.dsl.parser import parse

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs" / "examples"
READMES = [
    ROOT / "docs" / "demo.md",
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
    for link, anchor in re.findall(r"\]\((?!https?://)([^)#]*)#?([^)]*)\)", text):
        target = path.parent / link if link else path
        assert target.exists(), link
        if anchor:
            titles = re.findall(r"^#+ (.*)$", target.read_text("utf-8"), re.M)
            ids = {re.sub(r"[^a-z0-9 _-]", "", t.lower()).replace(" ", "-") for t in titles}
            assert anchor in ids, anchor


def test_the_one_command_runs_every_step_in_order_and_stops_at_an_error() -> None:
    recipe = MAKEFILE.split("\ndata:\n")[1].split("\n\n")[0]
    # The delisted pairs come from the archive, and nothing is frozen before it was compared.
    names = "margin-tiers markets vision-download ft-download delisted audit snapshot"
    loop = f"for step in {names}; do \\\n\t\t$(MAKE) $$step || exit 1; \\\n\tdone"
    assert loop in recipe and set(names.split()) <= TARGETS
    # With a snapshot it must stop before any download, or its holdout can never be cut.
    guard = recipe.split("for step")[0]
    assert "if ls data/snapshots/*.json" in guard and "exit 1" in guard
    # Only the human cuts the holdout (Rule D2).
    commands = [ln for ln in MAKEFILE.splitlines() if not ln.startswith("#")]
    assert not [ln for ln in commands if "holdout" in ln and not ln.startswith("DIRS")]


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
    pages = [p.read_text("utf-8").lower() for p in READMES]
    assert any("nothing here says that a strategy will earn money" in text for text in pages)
    for word in ("profitable", "guarantee", "returns of", "make money", "beat the market"):
        assert not [text for text in pages if word in text], word
