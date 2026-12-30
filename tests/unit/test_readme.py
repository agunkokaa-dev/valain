"""P2.7: what the README files tell people to do exists."""

import os
import re
import shutil
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from valain.data_guard.universe import universe
from valain.dsl.parser import parse

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs" / "examples"
READMES = [
    ROOT / "docs" / "demo.md",
    *sorted((ROOT / "docs").glob("release-*.md")),
    *(ROOT / "README.md", EXAMPLES / "README.md"),
    *sorted((ROOT / "src").rglob("README.md")),
]
MAKEFILE = (ROOT / "Makefile").read_text("utf-8")
TARGETS = set(re.findall(r"^([a-z-]+):", MAKEFILE, re.M))


STAND_IN = """#!/bin/sh
echo "$(basename "$0") $*" >> calls
case "$*" in *"$FAIL"*) exit 1;; esac
case "$*" in *data_guard.snapshot*) echo '{}' > data/snapshots/abc.json;; esac
case "$0" in *curl) for file; do :; done; echo new > "$file";; esac
"""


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
    recipe = MAKEFILE.split("\ndata: uncut\n")[1].split("\n\n")[0]
    # The delisted pairs come from the archive, and nothing is frozen before it was compared.
    names = "margin-tiers markets vision-download ft-download delisted audit snapshot listing"
    loop = f"for step in {names}; do \\\n\t\t$(MAKE) $$step || exit 1; \\\n\tdone"
    assert loop in recipe and set(names.split()) <= TARGETS
    # Only the human cuts the holdout (Rule D2).
    commands = [ln for ln in MAKEFILE.splitlines() if not ln.startswith(("#", "DIRS"))]
    assert not [ln for ln in commands if "cut-holdout" in ln or "data/holdout" in ln]


@pytest.mark.skipif(sys.platform == "win32" or not shutil.which("make"), reason="needs make")
def test_make_data_with_stand_ins(tmp_path: Path) -> None:
    """The real Makefile, but uv, docker and curl only write down how they were called."""
    shutil.copy(ROOT / "Makefile", tmp_path)
    (tmp_path / "data" / "snapshots").mkdir(parents=True)
    (tmp_path / "bin").mkdir()
    for name in ("uv", "docker", "curl"):
        (tmp_path / "bin" / name).write_text(STAND_IN)
        (tmp_path / "bin" / name).chmod(0o755)
    calls = tmp_path / "calls"

    def make(*args: str, fail: str = "nothing") -> tuple[int, list[str]]:
        calls.write_text("")
        # `uv run` sets UV to the real one, which would start the real downloads.
        env = {k: v for k, v in os.environ.items() if k not in ("UV", "MAKEFLAGS")}
        env |= {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "FAIL": fail}
        code = subprocess.run(
            ["make", "UV=uv", *args], cwd=tmp_path, env=env, capture_output=True, timeout=60
        )
        lines = calls.read_text().splitlines()
        return code.returncode, [ln for ln in lines if "universe" not in ln]

    steps = ("--entrypoint", "curl", "vision", "download --config", "delisted", "audit", "snapshot")
    code, ran = make("data", fail="data_guard.delisted")
    assert code != 0 and len(ran) == 5
    assert all(step in line for step, line in zip(steps, ran, strict=False))
    markets = next((tmp_path / "data" / "markets").glob("binance-*.json"))
    markets.write_text("kept")
    code, ran = make("data")  # run again to go on
    assert code == 0 and "data_guard.snapshot" in ran[-2] and "holdout" not in ran[-2]
    assert "data_guard.listing --snapshot" in ran[-1]
    assert not [ln for ln in ran if ln.startswith("curl")] and markets.read_text() == "kept"
    # From here on, newer days in the raw files would make the holdout impossible to cut.
    for target in ("data", "ft-download"):
        code, ran = make(target)
        assert code != 0 and ran == []
    code, ran = make("ft-download", "HOLDOUT_CUT=yes")
    assert code == 0 and len(ran) == 1 and "--timerange 20190901-20270101 " in ran[0]
    # The newest snapshot, but never one of a forward test (L.7).
    (tmp_path / "data" / "snapshots" / "def.json").write_text('{\n  "forward": true\n}\n')
    code, ran = make("listing")
    assert code == 0 and "--snapshot data/snapshots/abc --markets" in ran[0]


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


def test_ci_stops_a_job_that_hangs() -> None:
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
    assert text.count("runs-on:") == text.count("timeout-minutes:")


# What the agent reads: the server's instructions and tool texts, and the report
SPOKEN = [ROOT / "src/valain" / p for p in ("mcp_server/server.py", "validation/verdict.py")]


def test_the_readme_says_that_the_coins_are_hand_picked() -> None:
    limits = (ROOT / "README.md").read_text("utf-8").split("## Known limits")[1]
    assert (
        "five hand-picked coins, not a fair sample of all Binance perps. So even a verdict "
        'without "not final" can carry selection bias.'
    ) in limits
    assert len(universe()) == 5


def test_no_claims_about_profit() -> None:
    """Rule S3. The words are only allowed where the text says that it makes no such promise."""
    pages = [p.read_text("utf-8").lower() for p in (*READMES, *SPOKEN)]
    assert any("nothing here says that a strategy will earn money" in text for text in pages)
    for word in ("profitable", "guarantee", "returns of", "make money", "beat the market"):
        assert not [text for text in pages if word in text], word
