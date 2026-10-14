#!/usr/bin/env python3
"""Finite private SQAM CPUAPP matrix. --execute replaces selected lab firmware.

SPDX-License-Identifier: MIT
No RF/I2S stimulus, erase/recovery, corpus edits or conformance claim.
"""

import argparse
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

from lc3_reference import require, sha256, member, json_file
from score_sqam_reference import validate


def verify_child(root):
    entries = {}
    for line in member(root, "SHA256SUMS").read_text().splitlines():
        require(
            re.fullmatch(r"[0-9a-f]{64}  [^/\\]+", line) is not None,
            "invalid child manifest row",
        )
        digest, name = line.split("  ", 1)
        require(
            name not in entries and sha256(member(root, name).read_bytes()) == digest,
            "child artifact drift",
        )
        entries[name] = digest
    require(
        set(entries)
        == {
            path.name
            for path in root.iterdir()
            if path.is_file() and path.name not in ("SHA256SUMS", "MANIFEST.md")
        },
        "child evidence inventory mismatch",
    )
    require(
        "result.json" in entries and "uart.log" in entries,
        "missing child outcome or transcript",
    )
    return sha256((root / "SHA256SUMS").read_bytes())


def verify_matrix(root, reference):
    selected = validate(reference)
    report = json_file(root / "matrix.json")
    expected = {(row["source_id"], row["profile"]) for row, _, _ in selected}
    require(
        report["status"] == "complete"
        and report["passed"] is True
        and report["preparation_sha256"]
        == sha256((reference / "preparation.json").read_bytes()),
        "incomplete or changed matrix identity",
    )
    require(
        len(report["cases"]) == 18
        and {(row["source_id"], row["profile"]) for row in report["cases"]} == expected,
        "physical matrix inventory mismatch",
    )
    digests = []
    for row in report["cases"]:
        name = row["profile"] + "--" + row["source_id"] + "--run"
        child_root = root / name
        digest = verify_child(child_root)
        child = json_file(child_root / "result.json")
        require(
            sha256((child_root / "result.json").read_bytes()) == row["result_sha256"],
            "matrix child result drift",
        )
        require(
            row["status"] == "passed"
            and child["status"] == "complete"
            and child["capture_complete"]
            and child["numerical_passed"]
            and not child["cleanup_failures"]
            and len(child["checkpoints"]) == 6,
            "incomplete physical child",
        )
        require(
            child["nonce"] == row["nonce"]
            and child["reference_sha256"] == report["preparation_sha256"]
            and child["selected_source"] == row["source_id"]
            and child["selected_profile"] == row["profile"],
            "physical child identity mismatch",
        )
        digests.append({"child": name, "manifest_sha256": digest})
    return {
        "status": "verified",
        "cases": len(digests),
        "matrix_sha256": sha256((root / "matrix.json").read_bytes()),
        "child_manifests": digests,
    }


def command(argv, log, timeout):
    """Own one build/run child, preserve logs, stop its group on every exit."""
    with log.open("xb") as output:
        process = subprocess.Popen(
            argv, stdout=output, stderr=subprocess.STDOUT, start_new_session=True
        )
        try:
            return process.wait(timeout=timeout)
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=5)
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def execute(args):
    require(args.execute, "explicit --execute required for firmware replacement")
    cases = validate(args.root)
    repository = Path(__file__).resolve().parents[1]
    require(
        args.output.is_absolute()
        and args.output.parent.is_dir()
        and not args.output.resolve().is_relative_to(repository)
        and not args.output.resolve().is_relative_to(args.root.resolve()),
        "matrix output must be exclusive and external",
    )
    args.output.mkdir(mode=0o700)
    report = {
        "status": "incomplete",
        "scope": "physical CPUAPP private SQAM custom regression",
        "conformance_acceptance": False,
        "preparation_sha256": sha256((args.root / "preparation.json").read_bytes()),
        "cases": [
            {
                "source_id": row["source_id"],
                "profile": row["profile"],
                "status": "not_run",
            }
            for row, _, _ in cases
        ],
    }

    def save():
        (args.output / "matrix.json").write_text(json.dumps(report, indent=2) + "\n")

    save()
    old_term = signal.signal(
        signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt())
    )
    try:
        for row in report["cases"]:
            name = row["profile"] + "--" + row["source_id"]
            build = args.output / (name + "--build")
            nonce = uuid.uuid4().hex
            row.update(status="building", nonce=nonce)
            save()
            argv = [
                "west",
                "build",
                "--no-sysbuild",
                "-b",
                "xiao_nrf54l15/nrf54l15/cpuapp",
                str(repository / "tests/target/lc3_decode"),
                "-d",
                str(build),
                "--",
                "-DLC3_DIAG_NONCE=" + nonce,
                "-DLC3_SQAM_ROOT=" + str(args.root),
                "-DLC3_SQAM_SOURCE=" + row["source_id"],
                "-DLC3_SQAM_PROFILE=" + row["profile"],
            ]
            require(
                command(argv, args.output / (name + "--build.log"), 180) == 0,
                "target build failed",
            )
            build_log = (args.output / (name + "--build.log")).read_text()
            require(not re.search(r"(?i)\bwarning:", build_log), "target build warning")
            row["status"] = "running"
            save()
            argv = [
                sys.executable,
                str(repository / "scripts/lc3_target_run.py"),
                "--execute",
                "--probe",
                args.probe,
                "--build",
                str(build),
                "--flash-helper",
                str(args.flash_helper),
                "--corpus",
                str(args.root),
                "--sqam",
                "--source",
                row["source_id"],
                "--profile",
                row["profile"],
                "--output-root",
                str(args.output),
                "--run-id",
                name + "--run",
            ]
            code = command(argv, args.output / (name + "--run.log"), 360)
            result_path = args.output / (name + "--run") / "result.json"
            child = json.loads(result_path.read_text())
            row.update(
                result_sha256=sha256(result_path.read_bytes()),
                capture_complete=child["capture_complete"],
                numerical_passed=child["numerical_passed"],
                cleanup_failures=child["cleanup_failures"],
                status="passed" if code == 0 else "failed",
            )
            row["manifest_sha256"] = verify_child(result_path.parent)
            require(
                len(child["checkpoints"]) == 6
                and child["capture_complete"]
                and not child["cleanup_failures"],
                "incomplete physical child evidence",
            )
            save()
            print(
                json.dumps(
                    {key: row[key] for key in ("source_id", "profile", "status")}
                ),
                flush=True,
            )
        report.update(
            status="complete",
            passed=all(row["status"] == "passed" for row in report["cases"]),
        )
    except BaseException as error:
        report.update(
            status="cancelled" if isinstance(error, KeyboardInterrupt) else "failed",
            error=str(error) or type(error).__name__,
            passed=False,
        )
        raise
    finally:
        signal.signal(signal.SIGTERM, old_term)
        save()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--probe")
    parser.add_argument("--flash-helper", type=Path)
    args = parser.parse_args()
    if args.verify_only:
        require(not args.execute, "verification cannot execute hardware")
        print(json.dumps(verify_matrix(args.output, args.root)))
        return 0
    require(
        args.probe is not None and args.flash_helper is not None,
        "execution needs explicit probe and helper",
    )
    report = execute(args)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
