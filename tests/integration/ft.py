"""Run the pinned Freqtrade in Docker, for the integration tests."""

import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def freqtrade(*args: str) -> None:
    cmd = ["docker", "compose", "-f", "freqtrade/docker-compose.yml", "run", "--rm", "freqtrade"]
    subprocess.run([*cmd, *args], cwd=ROOT, check=True)


def backtest(name: str, strategy: str, datadir: str, *args: str) -> dict[str, Any]:
    return backtests(name, [strategy], "/ft/fixtures/strategies", datadir, *args)[strategy]


def backtests(
    name: str, strategies: list[str], path: str, datadir: str, *args: str
) -> dict[str, dict[str, Any]]:
    """Backtest with the futures test config; name is the results folder under build/results."""
    results = results_folder(name)
    freqtrade(
        *("backtesting", "--config", "/ft/config/funding-test.json"),
        *("--strategy-list", *strategies, "--strategy-path", path, "--datadir", datadir),
        *("--backtest-directory", f"/ft/results/{name}", "--export", "trades", *args),
    )
    latest = json.loads((results / ".last_result.json").read_text())["latest_backtest"]
    with zipfile.ZipFile(results / latest) as zf:
        result = json.loads(zf.read(latest.removesuffix(".zip") + ".json"))
    return dict(result["strategy"])


def results_folder(name: str) -> Path:
    """An empty build/results/<name>, which the container sees as /ft/results/<name>."""
    results = ROOT / "build" / "results" / name
    shutil.rmtree(results, ignore_errors=True)
    results.mkdir(parents=True)
    results.chmod(0o777)  # the container runs as uid 1000, CI's runner as another uid
    return results
