"""Dataset hash (P2.4): one SHA-256 for a whole data folder, e.g. a snapshot.

The rule is fixed in docs/spec/data-guard.md §9. Changing it changes every hash, so a new rule
needs a new SCHEME name, never a silent edit.
"""

import hashlib
import json
from pathlib import Path

SCHEME = "valain-dataset-v1"


def _fail(error: OSError) -> None:
    raise error


def refuse_holdout(path: Path) -> None:
    if "holdout" in (part.lower() for part in path.resolve().parts):
        raise ValueError(f"{path}: refusing to read the holdout (Rule D2)")


def safe_files(root: Path) -> list[Path]:
    """Every file under root. Refuses links, unreadable or empty folders and the holdout."""
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder")
    refuse_holdout(root)
    files: list[Path] = []
    for folder, dirs, names in root.walk(on_error=_fail):  # by default it skips unreadable folders
        if "holdout" in (d.lower() for d in dirs):  # checked before walk() descends into it
            raise ValueError(f"{folder}: contains the holdout, refusing to read it (Rule D2)")
        for name in [*dirs, *names]:
            path = folder / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"{path} is a link: its target could change or be the holdout")
        files += [folder / name for name in names]
    if not files:
        raise ValueError(f"{root} has no files")
    return files


def file_hashes(root: Path) -> dict[str, str]:
    """SHA-256 of each file's bytes, by its path relative to root (with forward slashes)."""
    files: dict[str, str] = {}
    for path in safe_files(root):
        with path.open("rb") as f:
            files[path.relative_to(root).as_posix()] = hashlib.file_digest(f, "sha256").hexdigest()
    return files


def dataset_hash(root: Path) -> str:
    """SHA-256 of the canonical JSON {"files": {path: sha256}, "scheme": SCHEME}."""
    doc = {"scheme": SCHEME, "files": file_hashes(root)}
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
