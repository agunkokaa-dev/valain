"""P10.30, P10.31, P10.34: the page of the Market briefing, and what its buttons hand on."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from valain.app import server

PAGE = Path(server.__file__).with_name("static")

pytestmark = pytest.mark.skipif(
    not shutil.which("node") and "CI" not in os.environ, reason="needs node"
)


def passes(check: str, tmp_path: Path) -> None:
    ran = subprocess.run(
        ["node", Path(__file__).with_name(check), PAGE, tmp_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr


def test_the_page_says_what_was_worked_out_and_nothing_old(tmp_path: Path) -> None:
    """The scripts of both pages, with a made-up Binance: see briefing_page_check.mjs."""
    passes("briefing_page_check.mjs", tmp_path)


def test_each_tower_is_as_high_as_its_trades_and_hides_only_what_is_behind_it(
    tmp_path: Path,
) -> None:
    """The last 24 hours in 3D, without a page: see towers_check.mjs."""
    passes("towers_check.mjs", tmp_path)
