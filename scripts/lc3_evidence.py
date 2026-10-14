"""Exclusive recursive evidence seals for completed, stopped capture owners.

No symlink traversal or overwrite. Existing flat HIL child manifests stay intact.
SPDX-License-Identifier: MIT
"""

import json
import os
from pathlib import Path
import stat

from lc3_reference import require, sha256


def stable(state):
    # Reading can update atime. Identity, mode, length and write metadata must
    # remain stable; access timestamps are not evidence-content mutations.
    return (
        state.st_dev,
        state.st_ino,
        state.st_mode,
        state.st_size,
        state.st_mtime_ns,
        state.st_ctime_ns,
    )


def inventory(root):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "invalid evidence root")
    records, total = [], 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root).as_posix()
        if relative == "evidence-seal.json":
            continue
        state = path.lstat()
        if stat.S_ISDIR(state.st_mode):
            continue
        require(stat.S_ISREG(state.st_mode), "non-regular evidence: " + relative)
        require(state.st_size <= 16_000_000, "evidence file exceeds budget")
        total += state.st_size
        require(total <= 64_000_000, "evidence tree exceeds budget")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as file:
            before = os.fstat(file.fileno())
            data = file.read(16_000_001)
            after = os.fstat(file.fileno())
        require(
            stable(before) == stable(after) == stable(state)
            and len(data) == state.st_size,
            "evidence changed during hashing: " + relative,
        )
        records.append({"path": relative, "bytes": len(data), "sha256": sha256(data)})
    return records


def seal(root, metadata):
    root = Path(root)
    require(not (root / "evidence-seal.json").exists(), "evidence seal already exists")
    record = {"schema_version": 1, "metadata": metadata, "files": inventory(root)}
    with (root / "evidence-seal.json").open("x") as file:
        json.dump(record, file, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    return record


def verify(root):
    root = Path(root)
    path = root / "evidence-seal.json"
    require(path.is_file() and not path.is_symlink(), "invalid evidence seal")
    record = json.loads(path.read_text())
    require(
        record["schema_version"] == 1 and record["files"] == inventory(root),
        "evidence seal mismatch",
    )
    return record
