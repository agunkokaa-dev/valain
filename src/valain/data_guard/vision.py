"""Download USDT-M perp data from the Binance Vision archive (P1.3).

For the user's personal, non-commercial use only: the archive is licensed CC BY-NC-SA 4.0 (Rule
D5, D-009). Never ship, host or redistribute these files.

Only files up to the end of the holdout: later days are for forward tests only (D-036).
Files are stored exactly as published (zip + .CHECKSUM), each verified against Binance's
SHA-256. Monthly and daily files overlap on purpose; P1.4 merges and compares them.
Ghost candles and ghost funding are kept: judging them is the audit's job (P1.4).

Usage: python -m valain.data_guard.vision --out data/raw/binance_vision BTCUSDT SOLUSDT
"""

import argparse
import hashlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from valain.data_guard.holdout import HOLDOUT_END

LIST_URL = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FILE_URL = "https://data.binance.vision/"
ROOT = "data/futures/um"
# (dataset, interval). The same timeframes Freqtrade downloads in P1.2, so P1.4 can compare them.
DATASETS = [
    ("klines", "1m"),
    ("klines", "5m"),
    ("klines", "1h"),
    ("markPriceKlines", "1h"),
    ("fundingRate", ""),  # monthly files only; the archive has no daily funding
]
NOTICE = """Binance Vision data (https://data.binance.vision), licensed CC BY-NC-SA 4.0.
Downloaded for personal, non-commercial use only (Rule D5, D-009).
Do not ship, host or redistribute these files.
"""
_MONTH = re.compile(r"-(\d{4}-\d{2})(?:-\d{2})?\.zip$")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def fetch(url: str, tries: int = 6) -> bytes:
    """GET with retries for network errors. Client errors (404 …) fail at once."""
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                body: bytes = r.read()
                return body
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise RuntimeError(f"HTTP {e.code} for {url}") from e
            err: Exception = e
        except OSError as e:  # timeouts, resets, DNS failures
            err = e
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"giving up after {tries} tries: {url}: {err}")


def parse_listing(xml: str) -> tuple[list[str], bool]:
    """Keys on one S3 listing page, and whether more pages follow."""
    return re.findall(r"<Key>([^<]+)</Key>", xml), "<IsTruncated>true</IsTruncated>" in xml


def list_keys(prefix: str) -> list[str]:
    keys: list[str] = []
    marker = ""
    while True:
        query = urllib.parse.urlencode({"prefix": prefix, "marker": marker})
        page, more = parse_listing(fetch(f"{LIST_URL}?{query}").decode())
        keys += page
        if not more:
            return keys
        if not page:
            raise RuntimeError(f"truncated empty listing for {prefix}")
        marker = page[-1]


def month(key: str) -> str:
    m = _MONTH.search(key)
    if not m:
        raise ValueError(f"no YYYY-MM in archive key: {key}")
    return m.group(1)


def plan(monthly: list[str], daily: list[str]) -> list[str]:
    """Every monthly and every daily zip. Both are needed: some monthly files are truncated
    (SOLUSDT 1m 2022-02 ends on 02-25) while the daily files of those days exist."""
    zips = [k for k in monthly + daily if k.endswith(".zip")]
    for k in zips:
        month(k)  # fail loudly on a key we don't understand
    return sorted(zips)


def plan_symbol(symbol: str) -> list[str]:
    keys: list[str] = []
    for dataset, interval in DATASETS:
        sub = f"{dataset}/{symbol}/" + (f"{interval}/" if interval else "")
        daily = list_keys(f"{ROOT}/daily/{sub}") if interval else []
        found = plan(list_keys(f"{ROOT}/monthly/{sub}"), daily)
        if not found:
            raise RuntimeError(f"no archive files for {symbol} {dataset} {interval}".rstrip())
        keys += found
    return keys


def parse_checksum(text: str, name: str) -> str:
    """The SHA-256 from a Binance '<sha256>  <filename>' CHECKSUM file, checked against name."""
    parts = text.split()
    if len(parts) != 2 or not _SHA256.fullmatch(parts[0]) or parts[1].lstrip("*") != name:
        raise ValueError(f"bad CHECKSUM for {name}: {text[:120]!r}")
    return parts[0]


def download_one(key: str, out: Path) -> str:
    """Fetch one zip into out/<key>, verified. Returns 'new', 'same' or 'replaced'."""
    dest = out / key.removeprefix("data/")
    checksum = fetch(FILE_URL + key + ".CHECKSUM").decode()
    want = parse_checksum(checksum, dest.name)
    existed = dest.exists()
    if existed and hashlib.sha256(dest.read_bytes()).hexdigest() == want:
        return "same"
    body = fetch(FILE_URL + key)
    got = hashlib.sha256(body).hexdigest()
    if got != want:
        raise RuntimeError(f"SHA-256 mismatch for {key}: got {got}, want {want}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    tmp.write_bytes(body)
    tmp.replace(dest)  # atomic: an interrupted run never leaves half a zip under the real name
    dest.with_name(dest.name + ".CHECKSUM").write_text(checksum)
    return "replaced" if existed else "new"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("symbols", nargs="+")
    args = ap.parse_args(argv)
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "NOTICE.txt").write_text(NOTICE)
    for symbol in args.symbols:
        keys = [k for k in plan_symbol(symbol) if month(k) < f"{HOLDOUT_END:%Y-%m}"]
        with ThreadPoolExecutor(args.workers) as ex:
            done = Counter(ex.map(lambda k: download_one(k, out), keys))
        print(f"{symbol}: {len(keys)} files, {dict(done)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
