#!/usr/bin/env python3
"""Render bounded, complete frozen streams for CPUAPP diagnostics; no encoding.

SPDX-License-Identifier: MIT
"""

import argparse
import re
from pathlib import Path

from lc3_reference import member, require, sha256, validate_sources, validate_reference
from lc3_reference import PROFILES

SOURCES = ("syn.impulse_480samples_at", "syn.tone_1000hz", "syn.tone_1000hz_16lsb")


def sqam_case(root, source, profile):
    from score_sqam_reference import validate

    selected = [
        (row, payload, oracle)
        for row, payload, oracle in validate(root)
        if row["source_id"] == source and row["profile"] == profile
    ]
    require(len(selected) == 1, "unknown SQAM source/profile")
    row, payload, oracle = selected[0]
    geometry = PROFILES[profile]
    require(
        len(payload) <= 120060 and row["frame_count"] <= 1334,
        "SQAM target budget exceeded",
    )
    case = {
        **row,
        "samples_per_frame": geometry["samples"],
        "octets_per_frame": geometry["octets"],
        "payload": payload,
        "oracle": oracle,
    }
    return case, sha256((root / "preparation.json").read_bytes())


def render(root, nonce, *, sqam=False, source=None, profile=None):
    require(
        re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid diagnostic nonce"
    )
    if sqam:
        case, digest = sqam_case(root, source, profile)
        cases = [case]
    else:
        require(
            source is None and profile is None, "selection requires private SQAM mode"
        )
        _, resources = validate_sources(root)
        reference = validate_reference(root, resources)
        cases = [c for c in reference["cases"] if c["source_id"] in SOURCES]
        require(len(cases) == 6, "incomplete embedded diagnostic inventory")
        digest = sha256((root / "reference-index.json").read_bytes())
    print("/* Frozen complete streams. Generated in build output, never in corpus. */")
    print(f'#define LC3_DIAG_NONCE "{nonce}"')
    print(f'#define LC3_REFERENCE_INDEX_SHA256 "{digest}"')
    for i, c in enumerate(cases):
        payload = (
            c["payload"] if sqam else member(root, c["frames"]["path"]).read_bytes()
        )
        require(
            len(payload) <= (120060 if sqam else 15000),
            "embedded case exceeds diagnostic budget",
        )
        print(f"static const uint8_t payload_{i}[] = {{")
        for j in range(0, len(payload), 24):
            print(",".join(f"0x{b:02x}" for b in payload[j : j + 24]) + ",")
        print("};")
    print("static const struct diagnostic_case cases[] = {")
    for i, c in enumerate(cases):
        us = PROFILES[c["profile"]]["frame_us"]
        print(
            f'{{"{c["source_id"]}", "{c["profile"]}", {us}, {c["samples_per_frame"]}, '
            f"{c['octets_per_frame']}, {c['frame_count']}, payload_{i}}},"
        )
    print("};")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--sqam", action="store_true")
    parser.add_argument("--source")
    parser.add_argument("--profile", choices=tuple(PROFILES))
    args = parser.parse_args()
    render(
        args.root, args.nonce, sqam=args.sqam, source=args.source, profile=args.profile
    )
