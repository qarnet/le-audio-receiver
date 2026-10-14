#!/usr/bin/env python3
"""Identity-checked CPUAPP diagnostic owner. --execute replaces selected firmware.

SPDX-License-Identifier: MIT
No RF/I2S output, recovery, erase, or automatic board-role inference.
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

from hil.discovery import fingerprint_cmsis_dap
from hil.evidence import finalize_evidence
from hil.lifecycle import (
    CleanupFailure,
    CleanupStack,
    FixtureLock,
    create_run_dir,
    validate_output_root,
)
from hil.serial_io import SerialConsole
from lc3_decode_run import Cancelled
from lc3_reference import CorpusError, require, sha256
from lc3_target_results import parse
from lc3_decode_embed import sqam_case


def execute(args):
    require(args.execute, "explicit --execute required for firmware replacement")
    require(
        re.fullmatch(r"[A-Za-z0-9]+", args.probe) is not None, "unsafe probe serial"
    )
    build = args.build.resolve()
    image = build / "zephyr/zephyr.hex"
    config = (build / "zephyr/.config").read_text()
    require(
        "CONFIG_SOC_NRF54L15_CPUAPP=y" in config
        and 'CONFIG_BOARD_TARGET="xiao_nrf54l15/nrf54l15/cpuapp"' in config
        and "CONFIG_BT=y" not in config
        and "CONFIG_I2S=y" not in config,
        "diagnostic must be CPUAPP-only without Bluetooth/I2S",
    )
    require(args.flash_helper.is_file(), "missing reviewed flash helper")
    for path in (image, args.flash_helper.resolve()):
        require(not any(c in str(path) for c in "{}\n\r"), "unsafe Tcl path")
    header = (build / "diagnostic_cases.h").read_text()
    nonce = re.search(r'#define LC3_DIAG_NONCE "([0-9a-f]{32})"', header)
    if nonce is None:
        raise CorpusError("missing built diagnostic nonce")
    nonce = nonce.group(1)
    private = args.sqam
    if private:
        selected, reference_digest = sqam_case(args.corpus, args.source, args.profile)
        require(
            f'#define LC3_REFERENCE_INDEX_SHA256 "{reference_digest}"' in header,
            "built SQAM reference identity mismatch",
        )
        require(
            f'{{"{args.source}", "{args.profile}",' in header
            and header.count("static const uint8_t payload_") == 1,
            "built SQAM selection mismatch",
        )
        encoded_payload = re.search(
            r"static const uint8_t payload_0\[\] = \{(.*?)\};", header, re.S
        )
        require(encoded_payload is not None, "missing built SQAM payload")
        if encoded_payload is None:
            raise CorpusError("missing built SQAM payload")
        require(
            bytes(
                int(word, 16)
                for word in re.findall(r"0x([0-9a-f]{2})", encoded_payload.group(1))
            )
            == selected["payload"],
            "built SQAM payload mismatch",
        )
    else:
        require(
            args.source is None and args.profile is None,
            "selection requires private SQAM mode",
        )
        reference_digest = sha256((args.corpus / "reference-index.json").read_bytes())
        require(
            f'#define LC3_REFERENCE_INDEX_SHA256 "{reference_digest}"' in header,
            "built frozen reference identity mismatch",
        )
    case_count = 1 if private else 6
    # Resolve only the explicitly selected live bridge. No tty index mapping.
    candidates = []
    for endpoint in Path("/dev/serial/by-id").iterdir():
        if endpoint.name.endswith(args.probe + "-if02"):
            candidates.append(endpoint.resolve())
    require(len(candidates) == 1, "diagnostic UART bridge not uniquely resolved")
    tty = str(candidates[0])
    output_root = validate_output_root(str(args.output_root))
    root = Path(create_run_dir(output_root, args.run_id))
    cleanup = CleanupStack()
    baseline = None
    command_number = 0
    outcome = "failed"
    report = {
        "status": "incomplete",
        "probe": args.probe,
        "tty": tty,
        "role": "explicit CPUAPP diagnostic; receiver/source role not inferred",
        "nonce": nonce,
        "image_sha256": sha256(image.read_bytes()),
        "flash_helper_sha256": sha256(args.flash_helper.read_bytes()),
        "checkpoints": [],
        "capture_complete": False,
        "numerical_passed": False,
        "private_sqam": private,
        "reference_sha256": reference_digest,
        "selected_source": args.source,
        "selected_profile": args.profile,
    }

    def command(argv, timeout=60):
        nonlocal command_number
        number = command_number
        command_number += 1
        with (
            (root / f"command-{number:02d}.stdout").open("xb") as stdout,
            (root / f"command-{number:02d}.stderr").open("xb") as stderr,
        ):
            process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
            try:
                process.wait(timeout=timeout)
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
                (root / f"command-{number:02d}.json").write_text(
                    json.dumps(
                        {"argv": argv, "returncode": process.returncode}, indent=2
                    )
                    + "\n"
                )
        return subprocess.CompletedProcess(
            argv,
            process.returncode,
            (root / f"command-{number:02d}.stdout").read_text(),
            (root / f"command-{number:02d}.stderr").read_text(),
        )

    def identity(name):
        nonlocal baseline
        argv, raw, markers, failures, status = fingerprint_cmsis_dap(
            command, args.probe
        )
        props_run = command(["udevadm", "info", "--query=property", "--name=" + tty])
        props = dict(
            line.split("=", 1) for line in props_run.stdout.splitlines() if "=" in line
        )
        item = {
            "name": name,
            "markers": markers,
            "failures": failures,
            "status": status,
            "argv": argv,
            "udev": props,
        }
        (root / (name + "-identity.json")).write_text(json.dumps(item, indent=2) + "\n")
        report["checkpoints"].append(item)
        require(
            not failures and status == 0 and props_run.returncode == 0,
            "fresh fingerprint failed",
        )
        require(
            markers["part"] == "0x00054b15" and markers["dpidr"] == "0x6ba02477",
            "not verified nRF54L15",
        )
        require(
            props.get("ID_SERIAL_SHORT") == args.probe
            and props.get("ID_VENDOR_ID") == "2886"
            and props.get("ID_MODEL_ID") == "0066"
            and props.get("ID_USB_INTERFACE_NUM") == "02",
            "probe/UART identity mismatch",
        )
        current = (markers, props.get("ID_PATH"), props.get("ID_SERIAL_SHORT"))
        require(current[1], "missing USB path identity")
        if baseline is None:
            baseline = current
        require(current == baseline, "diagnostic target identity changed")

    old_term = signal.signal(
        signal.SIGTERM, lambda signum, frame: (_ for _ in ()).throw(Cancelled())
    )
    try:
        FixtureLock.acquire(
            output_root, "lc3-diagnostic-" + args.probe, cleanup=cleanup
        )
        identity("01-initial")
        for name in (
            "zephyr/.config",
            "zephyr/zephyr.dts",
            "compile_commands.json",
            "diagnostic_cases.h",
        ):
            data = (build / name).read_bytes()
            (root / Path(name).name).write_bytes(data)
        repository = Path(__file__).resolve().parents[1]
        report["source_sha256"] = {
            name: sha256((repository / name).read_bytes())
            for name in (
                "src/audio_decode.c",
                "src/audio_decode.h",
                "src/audio_stats.c",
                "tests/target/lc3_decode/src/main.c",
                "scripts/lc3_decode_embed.py",
                "scripts/lc3_target_results.py",
                "scripts/lc3_target_run.py",
            )
        }
        console = SerialConsole(
            "lc3-diagnostic", tty, 115200, str(root / "uart.log"), dtr=True, rts=False
        )
        cleanup.register("diagnostic console", console.close)
        console.open()
        require(console.wait_reader_ready(3), "UART reader not ready")
        identity("02-console-ready")
        identity("03-pre-flash")
        mark = console.mark_rx()
        report["mark_offset"] = mark
        require(
            sha256(image.read_bytes()) == report["image_sha256"],
            "image changed before flash",
        )
        require(
            sha256(args.flash_helper.read_bytes()) == report["flash_helper_sha256"],
            "flash helper changed before target action",
        )
        flash = command(
            [
                "openocd",
                "-f",
                "interface/cmsis-dap.cfg",
                "-c",
                "adapter serial " + args.probe,
                "-f",
                "target/nordic/nrf54l.cfg",
                "-f",
                str(args.flash_helper.resolve()),
                "-c",
                "gdb port disabled",
                "-c",
                "tcl port disabled",
                "-c",
                "telnet port disabled",
                "-c",
                "init",
                "-c",
                "nrf54l_flash {" + str(image) + "}",
                "-c",
                "shutdown",
            ],
            120,
        )
        require(
            flash.returncode == 0
            and "Verified image:" in flash.stdout
            and not re.search(
                r"(?i)\b(?:warn|warning|error):", flash.stdout + flash.stderr
            ),
            "flash failed/warned",
        )
        identity("04-post-flash")
        require(
            console.wait_line(
                lambda line: line == f"LC3_END nonce={nonce} cases={case_count}",
                300 if private else 180,
            )
            is not None,
            "target terminal timeout",
        )
        time.sleep(0.2)
        identity("05-post-terminal")
        console.close()
        identity("06-post-close")
        raw = (root / "uart.log").read_bytes()[mark:]
        results = parse(
            raw,
            args.corpus,
            nonce,
            sqam=private,
            source=args.source,
            profile=args.profile,
        )
        report["cases"] = []
        for case, pcm, metrics in results:
            name = f"{case['profile']}--{case['source_id']}.pcm"
            (root / name).write_bytes(pcm)
            report["cases"].append(
                {
                    "source_id": case["source_id"],
                    "profile": case["profile"],
                    "pcm_sha256": sha256(pcm),
                    **metrics,
                }
            )
        report["capture_complete"] = True
        report["numerical_passed"] = all(row["passed"] for row in report["cases"])
        report["status"] = "complete"
        outcome = "passed" if report["numerical_passed"] else "failed"
    except BaseException as error:
        report["error"] = str(error) or type(error).__name__
        report["status"] = (
            "cancelled"
            if isinstance(error, (Cancelled, KeyboardInterrupt))
            else "failed"
        )
        raise
    finally:
        signal.signal(signal.SIGTERM, old_term)
        failures = []
        try:
            cleanup.close()
        except CleanupFailure as error:
            failures = [
                {"name": name, "error": str(reason)} for name, reason in error.failures
            ]
        report["cleanup_failures"] = failures
        if failures:
            outcome = "failed"
            report["status"] = "cleanup_failed"
        (root / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        finalize_evidence(
            str(root),
            fixture_id="lc3-diagnostic",
            run_id=args.run_id,
            capture_capability="none",
            outcome=outcome,
            artifact_identity={"image_sha256": report["image_sha256"]},
        )
    print(
        json.dumps(
            {
                "status": report["status"],
                "capture_complete": report["capture_complete"],
                "numerical_passed": report["numerical_passed"],
            }
        )
    )
    return 0 if report["numerical_passed"] and not failures else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--execute", action="store_true")
    p.add_argument("--probe", required=True)
    p.add_argument("--build", type=Path, required=True)
    p.add_argument("--flash-helper", type=Path, required=True)
    p.add_argument("--corpus", type=Path, default=Path("tests/fixtures/lc3_reference"))
    p.add_argument("--sqam", action="store_true")
    p.add_argument("--source")
    p.add_argument("--profile", choices=("10ms", "7p5ms"))
    p.add_argument("--output-root", type=Path, required=True)
    p.add_argument("--run-id", required=True)
    try:
        return execute(p.parse_args())
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
