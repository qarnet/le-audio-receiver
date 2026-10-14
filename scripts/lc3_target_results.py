#!/usr/bin/env python3
"""Strict fresh-nonce UART PCM analysis; physical provenance belongs to run owner.

SPDX-License-Identifier: MIT
"""

import argparse
import json
from pathlib import Path
import re
import sys
import zlib

from lc3_decode_compare import compare, samples
from lc3_decode_embed import SOURCES, sqam_case
from lc3_reference import (
    CorpusError,
    member,
    pcm_wav,
    require,
    sha256,
    validate_sources,
    validate_reference,
)


def parse(raw, root, nonce, *, sqam=False, source=None, profile=None):
    require(len(raw) <= 2_000_000, "target transcript exceeds budget")
    require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid nonce")
    if sqam:
        case, digest = sqam_case(root, source, profile)
        expected = [case]
    else:
        require(
            source is None and profile is None, "selection requires private SQAM mode"
        )
        _, resources = validate_sources(root)
        reference = validate_reference(root, resources)
        expected = [c for c in reference["cases"] if c["source_id"] in SOURCES]
        digest = sha256((root / "reference-index.json").read_bytes())
    start = f"LC3_START nonce={nonce} reference={digest}".encode()
    lines = raw.replace(b"\r\n", b"\n").splitlines()
    require(lines.count(start) == 1, "missing/duplicate fresh target start")
    first = lines.index(start)
    body = lines[first:]
    require(
        not re.search(rb"(?i)\b(warning|fatal|LC3_TARGET_ERROR)\b", b"\n".join(body)),
        "target runtime diagnostic",
    )
    require(
        sum(line.startswith(b"LC3_START") for line in body) == 1,
        "target restarted during capture",
    )
    cursor, outputs = 1, []
    for case in expected:
        header = (
            f"LC3_CASE source={case['source_id']} profile={case['profile']} "
            f"frames={case['frame_count']} samples={case['samples_per_frame']}"
        ).encode()
        require(
            cursor < len(body) and body[cursor] == header,
            "wrong/missing target case geometry/order",
        )
        cursor += 1
        mono = bytearray()
        for i in range(case["frame_count"]):
            require(cursor < len(body), "truncated target PCM")
            prefix = f"LC3_PCM frame={i} crc=".encode()
            line = body[cursor]
            require(line.startswith(prefix), "wrong target PCM event/order")
            fields = line[len(prefix) :].split(b" ")
            require(
                len(fields) == 2 and re.fullmatch(rb"[0-9a-f]{8}", fields[0]),
                "invalid target PCM checksum",
            )
            encoded = fields[1]
            require(
                len(encoded) == case["samples_per_frame"] * 4
                and re.fullmatch(rb"[0-9a-f]+", encoded),
                "invalid target PCM word extent",
            )
            decoded = bytes.fromhex(encoded.decode("ascii"))
            require(
                zlib.crc32(decoded) == int(fields[0], 16),
                "target PCM checksum mismatch",
            )
            mono.extend(decoded)
            cursor += 1
        end = f"LC3_CASE_END total={case['frame_count']} plc=0 errors=0".encode()
        require(
            cursor < len(body) and body[cursor] == end,
            "target PLC/error/frame count mismatch",
        )
        cursor += 1
        oracle = (
            case["oracle"]
            if sqam
            else pcm_wav(member(root, case["pcm_full"]["path"]).read_bytes())["pcm"]
        )
        metrics = compare(samples(mono), samples(oracle))
        outputs.append((case, bytes(mono), metrics))
    require(
        cursor < len(body)
        and body[cursor] == f"LC3_END nonce={nonce} cases={len(expected)}".encode(),
        "missing/wrong target terminal result",
    )
    require(
        not any(line.startswith(b"LC3_") for line in body[cursor + 1 :]),
        "extra/replayed target output",
    )
    return outputs


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path("tests/fixtures/lc3_reference"))
    p.add_argument("--uart", type=Path, required=True)
    p.add_argument("--nonce", required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        raw = args.uart.read_bytes()
        results = parse(raw, args.root, args.nonce)
        require(
            not args.output.resolve().is_relative_to(args.root.resolve()),
            "output inside corpus",
        )
        args.output.mkdir()
        report = {
            "schema_version": 1,
            "scope": "selected CPUAPP UART PCM analysis; not physical identity acceptance",
            "nonce": args.nonce,
            "uart_sha256": sha256(raw),
            "capture_complete": True,
            "cases": [],
        }
        for case, mono, metrics in results:
            name = f"{case['profile']}--{case['source_id']}.pcm"
            (args.output / name).write_bytes(mono)
            report["cases"].append(
                {
                    "source_id": case["source_id"],
                    "profile": case["profile"],
                    "actual_pcm_sha256": sha256(mono),
                    **metrics,
                }
            )
        report["numerical_passed"] = all(c["passed"] for c in report["cases"])
        (args.output / "target-result.json").write_text(
            json.dumps(report, indent=2) + "\n"
        )
        print(
            json.dumps(
                {
                    "capture_complete": True,
                    "pass": sum(c["passed"] for c in report["cases"]),
                    "fail": sum(not c["passed"] for c in report["cases"]),
                }
            )
        )
        return 0 if report["numerical_passed"] else 1
    except (CorpusError, OSError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
