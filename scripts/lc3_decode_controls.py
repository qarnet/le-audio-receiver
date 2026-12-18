#!/usr/bin/env python3
"""Actual native codec/session controls, separate from numerical acceptance.

SPDX-License-Identifier: MIT
"""

import argparse
import json
from pathlib import Path
import struct
import sys

from lc3_decode_compare import compare, decode as native_decode, samples
from lc3_decode_build import identity as build_identity
from lc3_decode_run import (
    GAP_SEQUENCE,
    GAP_CADENCE,
    GAP_LEFT,
    GAP_RIGHT,
    GAP_BOTH,
    GAP_REBASE,
)
from lc3_reference import (
    CorpusError,
    member,
    pcm_wav,
    require,
    sha256,
    validate_reference,
    validate_sources,
)


def execute(args):
    context = build_identity(args.executable)
    strict_context = (
        build_identity(args.strict_executable, strict=True)
        if args.strict_executable
        else None
    )
    index, resources = validate_sources(args.root)
    reference = validate_reference(args.root, resources)
    cases = {(c["source_id"], c["profile"]): c for c in reference["cases"]}
    require(
        not args.output.resolve().is_relative_to(args.root.resolve()),
        "output inside corpus",
    )
    args.output.mkdir()
    args.owns_output = True
    args.attempts = []

    def decode(*parameters):
        name = f"attempt-{len(args.attempts):03d}"
        args.attempts.append(name)
        return native_decode(*parameters, evidence=args.output / name)

    def check_rebase(raw, us, channels, octets, count):
        # A backwards timestamp alone is ambiguous. Production rebases without
        # PLC. Compare with a fresh decoder fed only the remaining packets.
        size = channels * octets
        mid = count // 2 * size
        compact = raw[:mid] + raw[mid + size :]
        expected, _ = decode(args.executable, compact, us, channels, octets, count - 1)
        actual, _ = decode(args.executable, raw, us, channels, octets, count, GAP_REBASE)
        require(actual == expected, "timestamp rebase changed delivered history")

    rows = []
    for profile, geometry in reference["profiles"].items():
        us, octets = geometry["frame_us"], geometry["octets"]
        if args.strict_executable:
            tone = cases[("syn.tone_1000hz", profile)]
            payload = member(args.root, tone["frames"]["path"]).read_bytes()
            ordinary_tone, _ = decode(
                args.executable, payload, us, 1, octets, tone["frame_count"]
            )
            direct_tone, _ = decode(
                args.executable, payload, us, 1, octets, tone["frame_count"], 2
            )
            strict_tone, _ = decode(
                args.strict_executable, payload, us, 1, octets, tone["frame_count"]
            )
            require(
                ordinary_tone == direct_tone,
                "failing tone wrapper/library isolation differs",
            )
            rows.append(
                {
                    "profile": profile,
                    "check": "failing_tone_compiler_isolation",
                    "wrapper_direct_identical": True,
                    "strict_fp_identical": ordinary_tone == strict_tone,
                    "strict_executable_sha256": sha256(
                        args.strict_executable.read_bytes()
                    ),
                }
            )
        case = cases[("syn.impulse_480samples_at", profile)]
        raw = member(args.root, case["frames"]["path"]).read_bytes()
        expected = samples(
            pcm_wav(member(args.root, case["pcm_full"]["path"]).read_bytes())["pcm"]
        )
        ordinary, log = decode(args.executable, raw, us, 1, octets, case["frame_count"])
        direct, _ = decode(args.executable, raw, us, 1, octets, case["frame_count"], 2)
        session, _ = decode(args.executable, raw, us, 1, octets, case["frame_count"], 3)
        reset, _ = decode(args.executable, raw, us, 1, octets, case["frame_count"], 1)
        require(
            ordinary == direct == session, "wrapper/direct/session isolation differs"
        )
        require(
            compare(samples(ordinary)[::2], expected)["passed"],
            "impulse numerical comparison failed",
        )
        require(
            not compare(samples(reset)[::2], expected)["passed"],
            "wrong-history control not detected",
        )
        reopened, _ = decode(
            args.executable, raw * 2, us, 1, octets, case["frame_count"] * 2, 6
        )
        require(reopened == ordinary * 2, "stop/reopen retained prior decoder history")
        lost, _ = decode(args.executable, raw, us, 1, octets, case["frame_count"], 9)
        require(len(lost) == len(ordinary), "PLC output interval extent changed")
        # Put loss in sustained audio, not a silent tail after an impulse.
        tone = cases[("syn.tone_1000hz", profile)]
        tone_raw = member(args.root, tone["frames"]["path"]).read_bytes()
        clean, _ = decode(
            args.executable, tone_raw, us, 1, octets, tone["frame_count"], 3
        )
        concealed, _ = decode(
            args.executable, tone_raw, us, 1, octets, tone["frame_count"], 9
        )
        direct_plc, _ = decode(
            args.executable, tone_raw, us, 1, octets, tone["frame_count"], 11
        )
        retry, _ = decode(
            args.executable, tone_raw, us, 1, octets, tone["frame_count"], 14
        )
        onset = tone["frame_count"] // 2 * geometry["samples"] * 4
        require(
            concealed == direct_plc
            and concealed[:onset] == clean[:onset]
            and concealed[onset : onset + geometry["samples"] * 4]
            != clean[onset : onset + geometry["samples"] * 4],
            "mono loss placement/response mismatch",
        )
        require(retry == clean, "rejected session SDU poisoned valid retry/history")
        check_rebase(tone_raw, us, 1, octets, tone["frame_count"])
        for control in (GAP_SEQUENCE, GAP_CADENCE, GAP_BOTH):
            recovered, _ = decode(
                args.executable, tone_raw, us, 1, octets, tone["frame_count"], control
            )
            require(recovered == direct_plc, f"mono gap recovery differs: {control}")
        (args.output / (profile + "-runtime.log")).write_bytes(log)
        for name, pcm in (("ordinary", ordinary), ("reset", reset)):
            (args.output / (profile + "-" + name + ".pcm")).write_bytes(pcm)
        rows.append(
            {
                "profile": profile,
                "check": "wrapper_direct_session_and_history",
                "passed": True,
            }
        )
        for route in index["routing"]:
            left, right = (cases[(route[k], profile)] for k in ("left", "right"))
            require(left["frame_count"] == right["frame_count"], "unequal route extent")
            lraw = member(args.root, left["frames"]["path"]).read_bytes()
            rraw = member(args.root, right["frames"]["path"]).read_bytes()
            raw = b"".join(
                lraw[i : i + octets] + rraw[i : i + octets]
                for i in range(0, len(lraw), octets)
            )
            helper, _ = decode(args.executable, raw, us, 2, octets, left["frame_count"])
            modeb, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 4
            )
            modea, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 5
            )
            require(
                helper == modeb == modea,
                "Mode A/B/session sample order or extent differs",
            )
            lmono, _ = decode(args.executable, lraw, us, 1, octets, left["frame_count"])
            rmono, _ = decode(
                args.executable, rraw, us, 1, octets, right["frame_count"]
            )
            baseline = b"".join(
                lmono[i : i + 2] + rmono[i : i + 2] for i in range(0, len(lmono), 4)
            )
            require(
                modea == baseline,
                "stereo source assignment differs from per-channel mono baseline",
            )
            reopened, _ = decode(
                args.executable, raw * 2, us, 2, octets, left["frame_count"] * 2, 8
            )
            require(
                reopened == modea * 2, "Mode A reopen retained prior decoder history"
            )
            reopened_b, _ = decode(
                args.executable, raw * 2, us, 2, octets, left["frame_count"] * 2, 7
            )
            require(
                reopened_b == modeb * 2, "Mode B reopen retained prior decoder history"
            )
            lost, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 10
            )
            require(
                samples(lost)[1::2] == samples(modea)[1::2],
                "left-channel PLC contaminated right-channel history",
            )
            left_plc, _ = decode(
                args.executable, lraw, us, 1, octets, left["frame_count"], 11
            )
            require(
                samples(lost)[::2] == samples(left_plc)[::2],
                "Mode A left loss response/history differs",
            )
            right_lost, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 12
            )
            right_plc, _ = decode(
                args.executable, rraw, us, 1, octets, right["frame_count"], 11
            )
            require(
                samples(right_lost)[::2] == samples(modea)[::2]
                and samples(right_lost)[1::2] == samples(right_plc)[::2],
                "Mode A right loss isolation/response differs",
            )
            both_lost, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 13
            )
            both_direct, _ = decode(
                args.executable, raw, us, 2, octets, left["frame_count"], 11
            )
            require(both_lost == both_direct, "Mode B loss response/history differs")
            check_rebase(raw, us, 2, octets, left["frame_count"])
            for control, expected_pcm in (
                (GAP_LEFT, lost),
                (GAP_RIGHT, right_lost),
                (GAP_SEQUENCE, both_direct),
                (GAP_CADENCE, both_direct),
                (GAP_BOTH, both_direct),
            ):
                recovered, _ = decode(
                    args.executable, raw, us, 2, octets, left["frame_count"], control
                )
                require(
                    recovered == expected_pcm,
                    f"stereo gap recovery differs: {route['id']} control={control}",
                )
            actual = samples(modea)
            metrics = []
            for channel, c in enumerate((left, right)):
                oracle = samples(
                    pcm_wav(member(args.root, c["pcm_full"]["path"]).read_bytes())[
                        "pcm"
                    ]
                )
                metrics.append(compare(actual[channel::2], oracle))
                require(
                    not compare(actual[1 - channel :: 2], oracle)["passed"],
                    "wrong-channel control not detected",
                )
                if not any(oracle):
                    require(not any(actual[channel::2]), "silent channel contaminated")
            # Channel identification compares the independently encoded opposite
            # channel oracle too. It does not rely on helper-call counts.
            require(actual[::2] != actual[1::2], "distinct channels duplicated")
            (args.output / (profile + "-" + route["id"] + ".pcm")).write_bytes(modea)
            rows.append(
                {
                    "profile": profile,
                    "route": route["id"],
                    "routing_equivalence_passed": True,
                    "independent_pcm": metrics,
                    "numerical_passed": all(m["passed"] for m in metrics),
                    "actual_pcm_sha256": sha256(modea),
                }
            )
    report = {
        "schema_version": 1,
        "controls_passed": True,
        "omitted_callback_recovery_passed": True,
        "scope": "native routing/history isolation, not all-corpus numerical acceptance",
        "executable_sha256": sha256(args.executable.read_bytes()),
        "source_index_sha256": sha256((args.root / "source-index.json").read_bytes()),
        "reference_index_sha256": sha256(
            (args.root / "reference-index.json").read_bytes()
        ),
        "attempts": args.attempts,
        "build_identity": context,
        "strict_build_identity": strict_context,
        "rows": rows,
    }
    (args.output / "controls.json").write_text(json.dumps(report, indent=2) + "\n")
    print(
        "PASS: native wrapper/session/routing/history controls; numerical metrics retained separately"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--executable", type=Path, required=True)
    p.add_argument(
        "--strict-executable", type=Path, help="Optional diagnostic FP build"
    )
    p.add_argument("--root", type=Path, default=Path("tests/fixtures/lc3_reference"))
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    try:
        execute(args)
        return 0
    except (CorpusError, OSError) as e:
        if getattr(args, "owns_output", False):
            (args.output / "controls.json").write_text(
                json.dumps(
                    {
                        "controls_passed": False,
                        "status": "incomplete",
                        "error": str(e),
                        "attempts": args.attempts,
                    },
                    indent=2,
                )
                + "\n"
            )
        print(f"FAIL: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
