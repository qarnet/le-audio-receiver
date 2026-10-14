#!/usr/bin/env python3
"""Own fresh quiet CPUAPP word epochs and passive exact I2S observations.

--execute replaces the session-bound receiver firmware. No source-board changes.
SPDX-License-Identifier: MIT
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

from hil.lifecycle import (
    CleanupFailure,
    CleanupStack,
    FixtureLock,
    create_run_dir,
    validate_output_root,
)
from hil.model import load_logical_fixture, load_physical_binding
from hil.serial_io import SerialConsole
from hil.session import load_session, revalidate_session
from i2s_words import decode, load_archive, match_active_words
from lc3_decode_run import Cancelled
from lc3_evidence import seal, verify
from lc3_reference import json_file, member, require, sha256
from uca222_capture import Capture as AnalogCapture


def execute(args):
    require(
        args.execute, "explicit --execute required for firmware replacement and output"
    )
    require(
        not (args.idle_control and args.cancel_after_ms is not None),
        "conflicting diagnostic controls",
    )
    require(
        args.cancel_after_ms is None or 100 <= args.cancel_after_ms <= 500,
        "invalid diagnostic cancellation budget",
    )
    selected = re.fullmatch(
        r"fx2lafw:conn=([0-9]{1,3})\.([0-9]{1,3})", args.logic_driver
    )
    if selected is None:
        raise RuntimeError("explicit selected FX2 bus/address required")
    config = (args.build / "zephyr/.config").read_text()
    require(
        "CONFIG_SOC_NRF54L15_CPUAPP=y" in config
        and "CONFIG_I2S=y" in config
        and "CONFIG_BT=y" not in config
        and "CONFIG_AUDIO_OFFLOAD_ASRC=y" not in config
        and "CONFIG_NORDIC_VPR_LAUNCHER=y" not in config,
        "candidate is not isolated CPUAPP I2S diagnostic",
    )
    job = json_file(args.word_fixture / "fixture.json")
    require(
        (args.build / "fixture.json").read_bytes()
        == (args.word_fixture / "fixture.json").read_bytes(),
        "built fixture identity mismatch",
    )
    require(
        sha256((args.build / "word_vectors.h").read_bytes()) == job["header_sha256"],
        "built header identity mismatch",
    )
    for row in job["epochs"]:
        for kind in ("input", "expected", "wire_expected"):
            require(
                sha256(
                    (
                        args.word_fixture / f"epoch-{row['epoch']}.{kind}.pcm"
                    ).read_bytes()
                )
                == row[kind + "_sha256"],
                "fixture PCM identity mismatch",
            )
        require(row["peak"] <= 1024, "fixture outside quiet diagnostic peak envelope")
    image = args.build / "zephyr/zephyr.hex"
    require(
        args.flash_helper.is_file() and image.is_file(),
        "missing image/reviewed flash helper",
    )
    for path in (image, args.flash_helper):
        require(
            not any(c in str(path.resolve()) for c in "{}\r\n"),
            "unsafe Tcl image/helper path",
        )
    fixture = load_logical_fixture(str(args.fixture))
    binding = load_physical_binding(str(args.binding), fixture)
    session = load_session(
        str(args.session_manifest), str(args.fixture), str(args.binding)
    )
    root_parent = validate_output_root(str(args.output_root))
    root = Path(create_run_dir(root_parent, args.run_id))
    cleanup = CleanupStack()
    report = {
        "status": "incomplete",
        "accepted": False,
        "epochs": [],
        "checkpoints": [],
        "session_sha256": session.sha256,
        "job_nonce": job["nonce"],
        "image_sha256": sha256(image.read_bytes()),
        "flash_helper_sha256": sha256(args.flash_helper.read_bytes()),
        "scope": "quiet CPU ASRC exact active I2S windows and idle/reopen; startup extent, analog/controller/FLPR unqualified",
    }
    number, outcome = 0, "failed"

    def command(argv, timeout=60):
        nonlocal number
        prefix = root / f"command-{number:03d}"
        number += 1
        with (
            prefix.with_suffix(".stdout").open("xb") as stdout,
            prefix.with_suffix(".stderr").open("xb") as stderr,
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
                prefix.with_suffix(".json").write_text(
                    json.dumps(
                        {"argv": argv, "returncode": process.returncode}, indent=2
                    )
                    + "\n"
                )
        return subprocess.CompletedProcess(
            argv,
            process.returncode,
            prefix.with_suffix(".stdout").read_text(),
            prefix.with_suffix(".stderr").read_text(),
        )

    def identity(name):
        resolved = revalidate_session(
            session, str(args.fixture), str(args.binding), binding, run_cmd=command
        )
        report["checkpoints"].append(name)
        return resolved

    def analyzer_identity():
        listing = command(["lsusb", "-d", "0925:3881"], 10)
        matches = re.findall(
            r"Bus ([0-9]+) Device ([0-9]+): ID 0925:3881", listing.stdout
        )
        require(
            listing.returncode == 0
            and len(matches) == 1
            and tuple(map(int, matches[0])) == tuple(map(int, selected.groups())),
            "selected analyzer unavailable/ambiguous/re-enumerated",
        )
        device = (
            f"/dev/bus/usb/{int(selected.group(1)):03d}/{int(selected.group(2)):03d}"
        )
        props = command(["udevadm", "info", "--query=property", "--name=" + device], 10)
        values = dict(
            line.split("=", 1) for line in props.stdout.splitlines() if "=" in line
        )
        require(
            props.returncode == 0
            and values.get("ID_PATH")
            and values.get("ID_VENDOR_ID") == "0925"
            and values.get("ID_MODEL_ID") == "3881",
            "analyzer USB identity unavailable",
        )
        return {
            key: values.get(key)
            for key in ("ID_PATH", "ID_VENDOR_ID", "ID_MODEL_ID", "ID_SERIAL")
        }

    def capture(name, samples, action=None):
        before = analyzer_identity()
        analog = None
        if action is not None and args.analog_capture:
            analog = AnalogCapture(root / (name + ".wav"), command, cleanup)
            analog.start()
        out = (root / (name + ".stdout")).open("xb")
        err = (root / (name + ".stderr")).open("xb")
        cleanup.register(name + " stdout", out.close)
        cleanup.register(name + " stderr", err.close)
        argv = [
            "sigrok-cli",
            "--loglevel",
            "4",
            "--driver",
            args.logic_driver,
            "--config",
            "samplerate=12m",
            "--channels",
            "D0,D1,D2,D3",
            "--samples",
            str(samples),
            "--output-file",
            str(root / (name + ".sr")),
        ]
        (root / (name + "-command.json")).write_text(
            json.dumps({"argv": argv, "identity": before}, indent=2) + "\n"
        )
        process = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )

        def stop():
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)

        cleanup.register(name + " capture", stop)
        if action is not None:
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                raw = (root / (name + ".stderr")).read_bytes()
                require(len(raw) <= 2_000_000, "capture startup log budget exhausted")
                if b"Received SR_DF_LOGIC" in raw:
                    break
                require(
                    process.poll() is None, "capture exited before sampled readiness"
                )
                time.sleep(0.002)
            else:
                raise RuntimeError("passive sampled readiness timed out")
            action()
        process.wait(timeout=10)
        out.flush()
        err.flush()
        log = (root / (name + ".stderr")).read_text()
        require(
            process.returncode == 0
            and not re.search(
                r"(?i)\b(?:error|warning|failed|overflow|overrun)\b|LIBUSB_TRANSFER_(?:ERROR|TIMED_OUT|STALL|NO_DEVICE|OVERFLOW)",
                log,
            ),
            "logic capture failed/warned",
        )
        require(analyzer_identity() == before, "analyzer changed during capture")
        if analog is not None:
            report.setdefault("relative_analog", {})[name] = analog.finish()
            from relative_audio import measure

            measurements = measure((root / (name + ".wav")).read_bytes())
            (root / (name + ".measurements.json")).write_text(
                json.dumps(measurements, indent=2, allow_nan=False) + "\n"
            )
        return load_archive(root / (name + ".sr"), samples)

    old_term = signal.signal(
        signal.SIGTERM, lambda signum, frame: (_ for _ in ()).throw(Cancelled())
    )
    console = None
    try:
        FixtureLock.acquire(root_parent, fixture.fixture_id, cleanup=cleanup)
        live = identity("01-initial")
        receiver = live.roles["receiver"]
        console = SerialConsole(
            "word-diagnostic",
            receiver.serial.path,
            receiver.serial.baud,
            str(root / "uart.log"),
            dtr=receiver.serial.dtr,
            rts=receiver.serial.rts,
        )
        cleanup.register("diagnostic UART", console.close)
        console.open()
        require(console.wait_reader_ready(3), "UART reader unavailable")

        def contain_output():
            if report["status"] not in (
                "exact-windows-complete",
                "idle-control-complete",
                "cancel-control-complete",
            ):
                # An owned diagnostic crash or cancellation must not rely on
                # its worker reaching stop. Revalidate before the reset fallback.
                current = identity("failure-pre-reset")
                probe = current.roles["receiver"].probe.serial
                stopped = command(
                    [
                        "openocd",
                        "-f",
                        "interface/cmsis-dap.cfg",
                        "-c",
                        "adapter serial " + probe,
                        "-f",
                        "target/nordic/nrf54l.cfg",
                        "-c",
                        "gdb port disabled",
                        "-c",
                        "tcl port disabled",
                        "-c",
                        "telnet port disabled",
                        "-c",
                        "init",
                        "-c",
                        "reset run",
                        "-c",
                        "shutdown",
                    ],
                    30,
                )
                require(
                    stopped.returncode == 0
                    and not re.search(
                        r"(?im)^\s*(?:warn(?:ing)?|error)\s*:",
                        stopped.stdout + stopped.stderr,
                    ),
                    "diagnostic output reset containment failed",
                )

        cleanup.register("diagnostic output containment", contain_output)
        identity("02-console-ready")
        for path in (
            "zephyr/.config",
            "zephyr/zephyr.dts",
            "compile_commands.json",
            "word_vectors.h",
            "fixture.json",
        ):
            (root / Path(path).name).write_bytes((args.build / path).read_bytes())
        require(
            sha256(image.read_bytes()) == report["image_sha256"]
            and sha256(args.flash_helper.read_bytes()) == report["flash_helper_sha256"],
            "candidate/helper changed before flash",
        )
        source_manifest = args.build / "source-hashes.json"
        if source_manifest.is_file():
            recorded = json_file(source_manifest)
            repository = Path(__file__).resolve().parents[1]
            for relative, digest in recorded.items():
                require(
                    sha256(member(repository, relative).read_bytes()) == digest,
                    "built diagnostic source changed: " + relative,
                )
            (root / "source-hashes.json").write_bytes(source_manifest.read_bytes())
            report["build_source_provenance"] = True
        else:
            report["build_source_provenance"] = False
        identity("03-pre-flash")
        console.mark_rx()
        result = command(
            [
                "openocd",
                "-f",
                "interface/cmsis-dap.cfg",
                "-c",
                "adapter serial " + receiver.probe.serial,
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
                "nrf54l_flash {" + str(image.resolve()) + "}",
                "-c",
                "shutdown",
            ],
            120,
        )
        require(
            result.returncode == 0
            and "Verified image:" in result.stdout
            and not re.search(
                r"(?im)^\s*(?:warn(?:ing)?|error)\s*:", result.stdout + result.stderr
            ),
            "flash failed/warned",
        )
        identity("04-post-flash")
        for row in job["epochs"]:
            epoch, nonce = row["epoch"], row["nonce"]
            require(
                console.wait_line(
                    lambda line: (
                        f"WORD_READY job={job['nonce']} nonce={nonce} epoch={epoch}"
                        in line
                    ),
                    15,
                )
                is not None,
                "missing fresh diagnostic ready marker",
            )
            if args.idle_control:
                raw, _ = capture("idle-control", 6000000, lambda: None)
                require(
                    not any((a ^ b) & 1 for a, b in zip(raw, raw[1:])),
                    "no-excitation control has active I2S clock",
                )
                report["idle_control"] = {
                    "clock_quiescent": True,
                    "word_go_sent": False,
                }
                break
            if args.cancel_after_ms is not None:

                def cancelled_action():
                    console.write("word_go " + nonce + "\r\n")
                    time.sleep(args.cancel_after_ms / 1000)
                    console.write("word_cancel " + nonce + "\r\n")

                raw, _ = capture("cancel-active", 1200000, cancelled_action)
                require(
                    any((a ^ b) & 1 for a, b in zip(raw, raw[1:])),
                    "cancel control never observed active I2S clock",
                )
                terminal = console.wait_line(
                    lambda line: f"WORD_END nonce={nonce} epoch={epoch}" in line, 10
                )
                if terminal is None:
                    raise RuntimeError("cancel control missing terminal")
                require(
                    "reason=cancelled" in terminal
                    and "underrun=0 resets=0 repeats=0 writes_failed=0" in terminal,
                    "cancel control unexpected result",
                )
                idle, _ = capture("cancel-idle", 1200000)
                require(
                    not any((a ^ b) & 1 for a, b in zip(idle, idle[1:])),
                    "cancelled output clock did not stop",
                )
                report["cancel_control"] = {
                    "terminal": terminal,
                    "clock_was_active": True,
                    "post_cancel_clock_quiescent": True,
                    "scope": "diagnostic cancellation ownership only, not PCM extent/timing acceptance",
                }
                break
            raw, meta = capture(
                f"epoch-{epoch}",
                6000000,
                lambda: console.write("word_go " + nonce + "\r\n"),
            )
            words, geometry = decode(raw, startup_from_idle=True)
            expected = (args.word_fixture / f"epoch-{epoch}.expected.pcm").read_bytes()
            matched = match_active_words(expected, words)
            (root / f"epoch-{epoch}.words.pcm").write_bytes(words)
            (root / f"epoch-{epoch}.geometry.json").write_text(
                json.dumps(geometry, indent=2) + "\n"
            )
            terminal = console.wait_line(
                lambda line: f"WORD_END nonce={nonce} epoch={epoch}" in line, 10
            )
            if terminal is None:
                raise RuntimeError("missing terminal word episode")
            require(
                f"status=0 submitted={row['data_blocks'] + row['tail_blocks']} underrun=0 resets=0 repeats=0 writes_failed=0 push_failed=0"
                in terminal,
                "diagnostic runtime/submission failure",
            )
            idle, _ = capture(f"idle-{epoch}", 1200000)
            require(
                not any((a ^ b) & 1 for a, b in zip(idle, idle[1:])),
                "I2S clock not quiescent after stop",
            )
            report["epochs"].append(
                {
                    "nonce": nonce,
                    "epoch": epoch,
                    "metadata": meta,
                    "terminal": terminal,
                    "startup_prefix": geometry["startup_prefix"],
                    "exact_window": matched,
                    "post_stop_clock_quiescent": True,
                }
            )
        require(
            args.idle_control
            or args.cancel_after_ms is not None
            or console.wait_line(
                lambda line: f"WORD_COMPLETE job={job['nonce']}" in line, 5
            )
            is not None,
            "missing completed two-epoch job",
        )
        identity("05-post-terminal")
        console.close()
        identity("06-post-close")
        require(
            not re.search(
                rb"<(?:wrn|err)>|WORD_ERROR", (root / "uart.log").read_bytes()
            ),
            "diagnostic UART warned/errored",
        )
        report["status"], outcome = (
            (
                "idle-control-complete"
                if args.idle_control
                else "cancel-control-complete"
                if args.cancel_after_ms is not None
                else "exact-windows-complete"
            ),
            "passed",
        )
    except BaseException as error:
        report["status"] = (
            "cancelled"
            if isinstance(error, (Cancelled, KeyboardInterrupt))
            else "failed"
        )
        report["error"] = str(error) or type(error).__name__
        outcome = "cancelled" if report["status"] == "cancelled" else "failed"
        raise
    finally:
        failures = []
        try:
            cleanup.close()
        except CleanupFailure as error:
            failures = [
                {"name": name, "error": str(reason)} for name, reason in error.failures
            ]
        signal.signal(signal.SIGTERM, old_term)
        report["cleanup_failures"] = failures
        if failures:
            report["status"], outcome = "cleanup-failed", "failed"
        (root / "result.json").write_text(json.dumps(report, indent=2) + "\n")
        seal(
            root,
            {
                "outcome": outcome,
                "accepted": False,
                "image_sha256": report["image_sha256"],
                "job_nonce": job["nonce"],
            },
        )
        verify(root)
    return 0 if outcome == "passed" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--word-fixture", type=Path, required=True)
    parser.add_argument("--flash-helper", type=Path, required=True)
    parser.add_argument("--session-manifest", type=Path, required=True)
    parser.add_argument(
        "--fixture", type=Path, default=Path("tests/hil/fixture-xiao-source.json")
    )
    parser.add_argument("--binding", type=Path, required=True)
    parser.add_argument("--logic-driver", required=True)
    parser.add_argument(
        "--analog-capture",
        action="store_true",
        help="Also record unchanged UCA222 input for relative diagnostics",
    )
    parser.add_argument(
        "--idle-control",
        action="store_true",
        help="Capture unchanged analog/logic path without source excitation",
    )
    parser.add_argument(
        "--cancel-after-ms",
        type=int,
        help="Owned finite cancellation control after sampled readiness",
    )
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    try:
        return execute(parser.parse_args())
    except (Exception, Cancelled) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
