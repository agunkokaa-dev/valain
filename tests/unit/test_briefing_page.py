"""P10.30, P10.31: the page of the Market briefing, and what its buttons hand to the live page."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from valain.app import server

PAGE = Path(server.__file__).with_name("static")


@pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs node")
def test_the_page_says_what_was_worked_out_and_nothing_old(tmp_path: Path) -> None:
    """The scripts of both pages, with a made-up Binance: see briefing_page_check.mjs."""
    ran = subprocess.run(
        ["node", Path(__file__).with_name("briefing_page_check.mjs"), PAGE, tmp_path],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert (ran.returncode, ran.stdout) == (0, "OK\n"), ran.stderr
