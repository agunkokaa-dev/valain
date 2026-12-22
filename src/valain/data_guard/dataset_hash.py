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


def file_hashes(root: Path) -> dict[str, str]:
    """SHA-256 of each file's bytes, by its path relative to root (with forward slashes)."""
    if not root.is_dir():
        raise ValueError(f"{root} is not a folder")
    if "holdout" in (part.lower() for part in root.resolve().parts):
        raise ValueError(f"{root}: refusing to read the holdout (Rule D2)")
    files: dict[str, str] = {}
    for folder, dirs, names in root.walk(on_error=_fail):  # by default it skips unreadable folders
        if "holdout" in (d.lower() for d in dirs):  # checked before walk() descends into it
            raise ValueError(f"{folder}: contains the holdout, refusing to read it (Rule D2)")
        for name in [*dirs, *names]:
            path = folder / name
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"{path} is a link: its target could change or be the holdout")
        for name in names:
            path = folder / name
            with path.open("rb") as f:
                files[path.relative_to(root).as_posix()] = hashlib.file_digest(
                    f, "sha256"
                ).hexdigest()
    if not files:
        raise ValueError(f"{root} has no files to hash")
    return files


def dataset_hash(root: Path) -> str:
    """SHA-256 of the canonical JSON {"files": {path: sha256}, "scheme": SCHEME}."""
    doc = {"scheme": SCHEME, "files": file_hashes(root)}
    text = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
