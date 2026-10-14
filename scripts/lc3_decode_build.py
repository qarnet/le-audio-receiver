"""Read actual native build/configuration evidence, including diagnostic flags.

SPDX-License-Identifier: MIT
"""

import json
from pathlib import Path
import shlex

from lc3_reference import require, sha256


def strict_flags(tokens):
    """Check effective final compiler selections, not presence of an early flag."""
    fast = [t for t in tokens if t in ("-ffast-math", "-fno-fast-math", "-Ofast")]
    contract = [t for t in tokens if t.startswith("-ffp-contract=")]
    return bool(
        fast
        and fast[-1] == "-fno-fast-math"
        and contract
        and contract[-1] == "-ffp-contract=off"
    )


def identity(executable, *, strict=False):
    repository = Path(__file__).resolve().parents[1]
    build = Path(executable).resolve().parent.parent
    commands = build / "compile_commands.json"
    config = build / "zephyr/.config"
    if not commands.is_file() or not config.is_file():
        require(not strict, "strict FP executable lacks actual build evidence")
        return {"verified_build_context": False}
    entries = json.loads(commands.read_text())
    codec = [e for e in entries if "/liblc3/src/" in e["file"]]
    require(codec, "build evidence lacks real liblc3 sources")
    flags = []
    for entry in codec:
        tokens = entry.get("arguments") or shlex.split(entry["command"])
        if strict:
            require(
                strict_flags(tokens),
                "strict FP designation contradicts actual compiler flags",
            )
        flags.append(
            {
                "source": Path(entry["file"]).name,
                "argv": tokens,
                "source_sha256": sha256(Path(entry["file"]).read_bytes()),
            }
        )
    return {
        "verified_build_context": True,
        "config_sha256": sha256(config.read_bytes()),
        "compile_commands_sha256": sha256(commands.read_bytes()),
        "codec_compilation": flags,
        "harness_sources": {
            entry["file"]: sha256(Path(entry["file"]).read_bytes())
            for entry in entries
            if Path(entry["file"]).resolve().is_relative_to(repository)
        },
    }
