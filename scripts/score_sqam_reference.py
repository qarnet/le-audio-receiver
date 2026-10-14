#!/usr/bin/env python3
"""Score private SQAM references at the untrimmed production decoder boundary.

SPDX-License-Identifier: MIT
Custom regression, not normative conformance. No fitted delay, gain or trimming.
"""

import argparse
import json
from pathlib import Path

from lc3_decode_build import identity as build_identity
from lc3_decode_compare import compare, samples
from lc3_decode_run import run
from lc3_reference import (
    PROFILES,
    full_decode_container,
    json_file,
    member,
    parse_container,
    pcm_wav,
    require,
    sha256,
)
from prepare_sqam_reference import ITEMS, SOX_SHA256, SQAM_ARCHIVE_SHA256


def validate(root):
    record = json_file(root / "preparation.json")
    require(
        record["status"] == "complete"
        and record["sqam_archive_sha256"] == SQAM_ARCHIVE_SHA256
        and record["sox"]["archive_sha256"] == SOX_SHA256,
        "unqualified preparation identity",
    )
    sources = {row["id"]: row for row in record["sources"]}
    expected = {
        ("sqam." + name.lower(), profile)
        for name, _, _, _ in ITEMS
        for profile in PROFILES
    }
    cases = record["cases"]
    require(
        len(sources) == 9
        and len(cases) == len(expected)
        and {(row["source_id"], row["profile"]) for row in cases} == expected,
        "SQAM case inventory mismatch",
    )
    prepared = []
    for row in cases:
        source = sources[row["source_id"]]
        wav = pcm_wav(member(root / "material", source["path"]).read_bytes())
        require(
            sha256(member(root / "material", source["path"]).read_bytes())
            == source["sha256"]
            and wav["samples"] == source["samples"]
            and wav["channels"] == 1,
            "SQAM source drift",
        )
        directory = member(root, row["directory"] + "/reference.bin").parent
        name = directory.name
        require(
            name == f"{row['profile']}-{row['source_id']}-r0",
            "reference repeat identity mismatch",
        )
        native = json_file(root / "private-evidence" / (name + ".stdout"))
        require(
            native["input_sha256"] == source["sha256"] and native["admin"] is False,
            "native reference identity drift",
        )
        require(
            {entry["name"] for entry in native["files"]}
            == {"reference.bin", "full-decode.bin", "pcm-wrapper.wav", "pcm-full.wav"},
            "native artifact inventory mismatch",
        )
        for entry in native["files"]:
            first = member(directory, entry["name"]).read_bytes()
            second = member(
                directory.with_name(name[:-1] + "1"), entry["name"]
            ).read_bytes()
            require(
                sha256(first) == entry["sha256"] and first == second,
                "native artifact drift/repeatability failure",
            )
        container = (directory / "reference.bin").read_bytes()
        frames = parse_container(container, row["profile"], source["samples"])
        require(
            len(frames) == row["frame_count"]
            and [sha256(frame) for frame in frames] == row["frame_sha256"],
            "SQAM frame drift",
        )
        require(
            (directory / "full-decode.bin").read_bytes()
            == full_decode_container(container, row["profile"], source["samples"]),
            "full decode normalization drift",
        )
        oracle = pcm_wav((directory / "pcm-full.wav").read_bytes())
        require(
            oracle["channels"] == 1
            and oracle["samples"] == len(frames) * PROFILES[row["profile"]]["samples"],
            "reference PCM extent mismatch",
        )
        prepared.append((row, b"".join(frames), oracle["pcm"]))
    return prepared


def execute(args):
    cases = validate(args.root)
    provenance = build_identity(args.executable)
    require(
        args.output.parent.is_dir()
        and not args.output.resolve().is_relative_to(args.root.resolve()),
        "invalid score output",
    )
    args.output.mkdir()
    report = {
        "scope": "private SQAM untrimmed custom regression",
        "conformance_acceptance": False,
        "preparation_sha256": sha256((args.root / "preparation.json").read_bytes()),
        "build_identity": provenance,
        "mode": args.mode,
        "executable_sha256": sha256(args.executable.read_bytes()),
        "scorer_sha256": sha256(Path(__file__).read_bytes()),
        "boundary": "untrimmed S16 before volume/ASRC, zero fitted shift/gain",
        "limits": {"rms_squared_s16": "4/3", "normalized_mad": "0.00148"},
        "status": "incomplete",
        "cases": [],
    }

    def save():
        (args.output / "result.json").write_text(json.dumps(report, indent=2) + "\n")

    save()
    for row, payload, oracle in cases:
        name = row["profile"] + "--" + row["source_id"]
        geometry = PROFILES[row["profile"]]
        actual, log = run(
            args.executable,
            payload,
            geometry["frame_us"],
            1,
            geometry["octets"],
            row["frame_count"],
            3 if args.mode == "session" else 0,
            evidence=args.output / (name + "--attempt"),
            timeout=30,
        )
        (args.output / (name + ".pcm")).write_bytes(actual)
        (args.output / (name + ".log")).write_bytes(log)
        stereo = samples(actual)
        require(stereo[::2] == stereo[1::2], "mono channel duplication failed")
        report["cases"].append(
            {
                "source_id": row["source_id"],
                "profile": row["profile"],
                "payload_sha256": sha256(payload),
                "reference_pcm_sha256": sha256(oracle),
                "actual_pcm_sha256": sha256(actual),
                **compare(stereo[::2], samples(oracle)),
            }
        )
        save()
    report.update(
        status="complete", passed=all(row["passed"] for row in report["cases"])
    )
    save()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("decoder", "session"), default="decoder")
    report = execute(parser.parse_args())
    print(
        json.dumps(
            {
                "status": report["status"],
                "passed": sum(row["passed"] for row in report["cases"]),
                "total": len(report["cases"]),
            }
        )
    )
    raise SystemExit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
