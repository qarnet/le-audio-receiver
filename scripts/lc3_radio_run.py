#!/usr/bin/env python3
"""Fresh session-bound finite RF content capture and receiver transport checks.

--execute resets both already-provisioned nRF boards after byte verification.
No flash, erase, role inference, arbitrary adapter selection, or acceptance waiver.
SPDX-License-Identifier: MIT
"""

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid

from bap_central_corpus import FrozenSource
from lc3_evidence import seal, verify
from hil.receiver import (
    parse_stream_summary,
    scan_raw_warnings,
    validate_stream_transport,
)
from hil.lifecycle import (
    CleanupFailure,
    CleanupStack,
    FixtureLock,
    create_run_dir,
    validate_output_root,
)
from hil.model import load_logical_fixture, load_physical_binding
from hil.serial_io import SerialConsole, strip_vt100
from hil.session import load_session, revalidate_session
from lc3_decode_run import Cancelled
from lc3_delivery import account, parse_receiver
from lc3_reference import require, sha256
from lc3_rtt import RTTReader, rtt_rows
from i2s_words import decode as decode_i2s, load_archive


def evaluate_receiver(raw, delivery):
    """Check teardown evidence from the armed run against the mapped SDUs."""
    violations = scan_raw_warnings(raw)
    text = strip_vt100(raw.decode("utf-8"))
    arm = re.search(
        r"LC3_RX_ARM nonce=([0-9a-f]{32}) records=\d+ bytes=\d+\r?$", text, re.M
    )
    summaries = parse_stream_summary(text)
    if text.count("LC3_RX_ARM") != 1 or not arm or arm.group(1) != delivery["nonce"]:
        violations.append("missing, stale or duplicate receiver arm")
    elif parse_stream_summary(text[: arm.start()]):
        violations.append("stream summary before receiver arm")
    if len(re.findall(r"Stream\[[^\r\n]*?\] summary:", text)) != len(summaries):
        violations.append("malformed receiver summary")
    streams = {s["slot"]: s for s in delivery["streams"]}
    if sorted(s["slot"] for s in summaries) != sorted(streams):
        violations.append("expected exactly one summary for each receiver slot")
    else:
        # Teardown resets shared audio counters after the first summary. A
        # second Mode A slot can legitimately have zero decoded frames.
        if not any(s["decoded"] for s in summaries):
            violations.append("no decoded frames in receiver summaries")
        for summary in summaries:
            slot = summary["slot"]
            stream = streams[slot]
            failures = validate_stream_transport(summary, stream["intended"])
            if summary["plc"] > summary["decoded"]:
                failures.append("PLC exceeds total decoded frames")
            if summary["sdus"] != summary["rx_valid"]:
                failures.append("SDUs and rx_valid disagree")
            if summary["rx_valid"] != len(stream["received_indices"]):
                failures.append("rx_valid differs from mapped payload count")
            for field in ("decode_err", "i2s_underrun", "stream_reset"):
                if summary[field]:
                    failures.append(f"{field}={summary[field]}")
            violations.extend(f"slot {slot}: {failure}" for failure in failures)
    return {"passed": not violations, "summaries": summaries, "violations": violations}


def execute(args):
    require(args.execute, "explicit --execute required for physical reset/RF capture")
    logic_selector = None
    if args.logic_driver is not None:
        logic_selector = re.fullmatch(
            r"fx2lafw:conn=([0-9]{1,3})\.([0-9]{1,3})", args.logic_driver
        )
        require(
            logic_selector is not None,
            "only an explicit FX2 bus/address selector is supported",
        )
        require(
            1200000 <= args.logic_samples <= 6000000,
            "logic sample budget outside range",
        )
    repo = Path(__file__).resolve().parents[1]
    fixture = load_logical_fixture(str(args.fixture))
    binding = load_physical_binding(str(args.binding), fixture)
    session = load_session(
        str(args.session_manifest), str(args.fixture), str(args.binding)
    )
    source = FrozenSource.load(
        repo / "tests/fixtures/lc3_reference",
        args.profile,
        args.mode,
        source="syn.noise_fir" if args.mode == "mono" else None,
        route=None if args.mode == "mono" else "noise_vs_envelope",
    )
    images = {
        "receiver_cpuapp": args.receiver_build / "le-audio-receiver/zephyr/zephyr.hex",
        "receiver_flpr": args.receiver_build / "flpr/zephyr/zephyr.hex",
        "source_hci": args.source_build / "zephyr/zephyr.hex",
    }
    elf = args.receiver_build / "le-audio-receiver/zephyr/zephyr.elf"
    config = (elf.parent / ".config").read_text()
    require(
        "CONFIG_HIL_LC3_SDU_TRACE=y" in config, "receiver lacks trace configuration"
    )
    image_hashes = {name: sha256(path.read_bytes()) for name, path in images.items()}
    for path in (*images.values(), elf):
        require(
            not any(c in str(path.resolve()) for c in "{}\n\r"), "unsafe image path"
        )
    root_parent = validate_output_root(str(args.output_root))
    root = Path(create_run_dir(root_parent, args.run_id))
    cleanup = CleanupStack()
    report = {
        "status": "incomplete",
        "capture_complete": False,
        "accepted": False,
        "scope": "exact RF content and receiver summaries, tracing overhead unmeasured",
        "session_sha256": session.sha256,
        "images": image_hashes,
        "profile": args.profile,
        "mode": args.mode,
        "checkpoints": [],
    }
    outcome = "failed"
    number = 0

    def command(argv, timeout=60):
        nonlocal number
        prefix = root / f"command-{number:03d}"
        number += 1
        with (
            prefix.with_suffix(".stdout").open("xb") as out,
            prefix.with_suffix(".stderr").open("xb") as err,
        ):
            process = subprocess.Popen(
                argv,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=err,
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
        # Command outputs retain complete raw discovery evidence, including all
        # DP/AP/FICR and udev queries, rather than only this success marker.
        report["checkpoints"].append(name)
        return resolved

    def verify_reset(probe, selected):
        require(re.fullmatch(r"[A-Za-z0-9]+", probe) is not None, "unsafe probe serial")
        argv = [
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
            "reset halt",
        ]
        checks = []
        for name in selected:
            require(
                sha256(images[name].read_bytes()) == image_hashes[name],
                "image changed before verification",
            )
            checks.append("verify_image {" + str(images[name].resolve()) + "}")
        argv.extend(
            [
                "-c",
                "set verify_rc [catch {"
                + "; ".join(checks)
                + "} verify_msg]; reset run; if {$verify_rc} {error $verify_msg}",
                "-c",
                "shutdown",
            ]
        )
        result = command(argv)
        require(
            result.returncode == 0
            and not re.search(
                r"(?im)^\s*(?:warn(?:ing)?|error)\s*:", result.stdout + result.stderr
            ),
            "image verification/reset failed or warned",
        )

    old_term = signal.signal(
        signal.SIGTERM, lambda signum, frame: (_ for _ in ()).throw(Cancelled())
    )
    try:
        FixtureLock.acquire(root_parent, fixture.fixture_id, cleanup=cleanup)
        live = identity("01-initial")
        receiver = live.roles["receiver"]
        (root / "devices.json").write_bytes(session.raw_bytes)
        (root / "receiver.config").write_text(config)
        report["elf_sha256"] = sha256(elf.read_bytes())
        symbols = command(["nm", "-g", str(elf.resolve())])
        symbol = re.findall(r"(?m)^([0-9a-fA-F]+)\s+\w\s+_SEGGER_RTT$", symbols.stdout)
        require(
            symbols.returncode == 0 and len(symbol) == 1,
            "RTT symbol not uniquely resolved from candidate ELF",
        )
        console = SerialConsole(
            "receiver",
            receiver.serial.path,
            receiver.serial.baud,
            str(root / "receiver.log"),
            dtr=receiver.serial.dtr,
            rts=receiver.serial.rts,
        )
        cleanup.register("receiver console", console.close)
        console.open()
        require(console.wait_reader_ready(3), "receiver console not ready")
        identity("02-console-ready")
        console.mark_rx()
        verify_reset(receiver.probe.serial, ("receiver_cpuapp", "receiver_flpr"))
        console.wait_line(lambda line: "BLE ready" in line, 15)
        identity("03-receiver-reset")
        verify_reset(live.roles["source"].probe.serial, ("source_hci",))
        identity("04-source-reset")
        barrier = root / "arm-ack.json"
        submission = root / "submission"
        unit = "lc3-radio-" + uuid.uuid4().hex
        supervisor = [
            "sudo",
            "-n",
            "systemd-run",
            "--unit=" + unit,
            "--wait",
            "--pipe",
            "--collect",
            "-p",
            "User=" + pwd.getpwuid(os.getuid()).pw_name,
            "-p",
            "RuntimeMaxSec=180",
            "-p",
            "TimeoutStopSec=15",
            "-p",
            "KillMode=control-group",
            "-p",
            "WorkingDirectory=" + str(repo),
            "-p",
            "Environment=PATH=" + os.environ["PATH"],
        ]
        env_tool, nix_tool = shutil.which("env"), shutil.which("nix")
        if env_tool is None or nix_tool is None:
            raise RuntimeError("missing env/nix")
        supervisor.extend(
            [
                env_tool,
                "-u",
                "ZEPHYR_BASE",
                nix_tool,
                "develop",
                "--offline",
                "--command",
                str(repo / "scripts/bin/fw-attach-dongle"),
                "--session-manifest",
                session.path,
                "--fixture",
                str(args.fixture.resolve()),
                "--binding",
                str(args.binding.resolve()),
                "--output-root",
                str(root),
                "--run-id",
                "attach",
                "--timeout",
                "150",
                "--",
                sys.executable,
                str(repo / "scripts/bap_central.py"),
                "--adapter",
                "@HCI@",
                "--corpus-profile",
                args.profile,
                "--corpus-evidence",
                str(submission),
                "--corpus-barrier",
                str(barrier),
            ]
        )
        if args.mode == "mono":
            supervisor.extend(["--mono", "--corpus-source", "syn.noise_fir"])
        else:
            supervisor.extend(["--corpus-route", "noise_vs_envelope"])
            if args.mode == "stereo_b":
                supervisor.append("--stereo")
        (root / "supervisor.json").write_text(json.dumps(supervisor, indent=2) + "\n")
        central_log = (root / "central.log").open("xb")
        cleanup.register("central log", central_log.close)
        process = subprocess.Popen(
            supervisor,
            stdout=central_log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

        def stop_central():
            # The system service owns detached privileged descendants. Killing
            # only the supervisor process group cannot safely replace this stop.
            if process.poll() is None:
                stopped = command(["sudo", "-n", "systemctl", "stop", unit], 30)
                require(stopped.returncode == 0, "owned service stop failed")
                process.wait(timeout=10)
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

        cleanup.register("central service", stop_central)
        deadline = time.monotonic() + 120
        nonce = None
        while time.monotonic() < deadline:
            child = root / "attach/child.stdout"
            raw = child.read_bytes() if child.is_file() else b""
            require(len(raw) <= 2_000_000, "central readiness log exceeds budget")
            matches = re.findall(rb"CORPUS_READY nonce=([0-9a-f]{32})", raw)
            require(len(matches) <= 1, "duplicate source readiness")
            if matches:
                nonce = matches[0].decode()
                break
            require(process.poll() is None, "central exited before receiver arm")
            time.sleep(0.02)
        if nonce is None:
            raise RuntimeError("central readiness deadline exhausted")
        report["nonce"] = nonce
        reader = RTTReader(
            receiver.probe.serial, int(symbol[0], 16), root / "receive.rtt"
        )
        cleanup.register("RTT capture", reader.close)
        reader.start()  # Attachment's dual-probe identity checks have ended.
        console.write("lc3trace arm " + nonce + "\r\n")
        console.wait_line(lambda line: "LC3_RX_ARM nonce=" + nonce in line, 3)
        logic_process = None
        logic_identity = None
        identity_callback = None
        if args.logic_driver is not None:
            selected = logic_selector
            if selected is None:
                raise RuntimeError(
                    "only an explicit FX2 bus/address selector is supported"
                )

            def analyzer_identity():
                listing = command(["lsusb", "-d", "0925:3881"], 10)
                found = re.findall(
                    r"Bus ([0-9]+) Device ([0-9]+): ID 0925:3881", listing.stdout
                )
                require(
                    listing.returncode == 0
                    and len(found) == 1
                    and tuple(map(int, found[0])) == tuple(map(int, selected.groups())),
                    "selected analyzer missing/ambiguous or re-enumerated",
                )
                device = f"/dev/bus/usb/{int(selected.group(1)):03d}/{int(selected.group(2)):03d}"
                response = command(
                    ["udevadm", "info", "--query=property", "--name=" + device], 10
                )
                props = dict(
                    line.split("=", 1)
                    for line in response.stdout.splitlines()
                    if "=" in line
                )
                require(
                    response.returncode == 0
                    and props.get("ID_VENDOR_ID") == "0925"
                    and props.get("ID_MODEL_ID") == "3881"
                    and props.get("ID_PATH"),
                    "analyzer USB identity unavailable",
                )
                return {
                    key: props.get(key)
                    for key in ("ID_VENDOR_ID", "ID_MODEL_ID", "ID_PATH", "ID_SERIAL")
                }

            identity_callback = analyzer_identity
            logic_identity = identity_callback()
            logic_out = (root / "logic.stdout").open("xb")
            cleanup.register("logic stdout", logic_out.close)
            logic_err = (root / "logic.stderr").open("xb")
            cleanup.register("logic stderr", logic_err.close)
            logic_argv = [
                "sigrok-cli",
                "--driver",
                args.logic_driver,
                "--config",
                "samplerate=12m",
                "--channels",
                "D0,D1,D2,D3",
                "--samples",
                str(args.logic_samples),
                "--output-file",
                str(root / "logic.sr"),
            ]
            (root / "logic-command.json").write_text(
                json.dumps(
                    {
                        "argv": logic_argv,
                        "identity": logic_identity,
                        "nonce": nonce,
                        "scope": "passive sample window; no wire nonce or expected-output verdict",
                    },
                    indent=2,
                )
                + "\n"
            )
            logic_process = subprocess.Popen(
                logic_argv,
                stdin=subprocess.DEVNULL,
                stdout=logic_out,
                stderr=logic_err,
                start_new_session=True,
            )

            def stop_logic():
                if logic_process.poll() is None:
                    try:
                        os.killpg(logic_process.pid, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                    try:
                        logic_process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        os.killpg(logic_process.pid, signal.SIGKILL)
                        logic_process.wait(timeout=3)

            cleanup.register("passive logic capture", stop_logic)
        with barrier.open("x") as file:
            json.dump({"nonce": nonce}, file)
        process.wait(timeout=60)
        require(process.returncode == 0, "finite source failed")
        console.write("lc3trace dump " + nonce + "\r\n")
        console.wait_line(lambda line: "LC3_RX_END nonce=" + nonce in line, 5)
        time.sleep(0.2)
        if logic_process is not None:
            if identity_callback is None:
                raise RuntimeError("missing analyzer identity owner")
            logic_process.wait(timeout=10)
            require(
                logic_process.returncode == 0
                and not (root / "logic.stderr").read_bytes(),
                "passive logic capture failed/warned",
            )
            require(
                identity_callback() == logic_identity,
                "analyzer identity changed after capture",
            )
            samples, metadata = load_archive(root / "logic.sr", args.logic_samples)
            words, geometry = decode_i2s(samples)
            (root / "logic-words.pcm").write_bytes(words)
            geometry.update(
                metadata=metadata,
                archive_sha256=sha256((root / "logic.sr").read_bytes()),
            )
            (root / "logic-words.json").write_text(
                json.dumps(geometry, indent=2) + "\n"
            )
            report["logic"] = {
                "sample_count": args.logic_samples,
                "decoded_frames": geometry["frames"],
                "identity": logic_identity,
                "fresh_wire_identity": False,
                "exact_expected_output": False,
            }
        reader.close()
        identity("05-post-capture")
        console.close()
        identity("06-post-close")
        raw = (root / "receiver.log").read_bytes()
        begins = re.findall(rb"LC3_RX_BEGIN[^\r\n]+", raw)
        ends = re.findall(rb"LC3_RX_END[^\r\n]+", raw)
        require(
            len(begins) == len(ends) == 1, "missing/duplicate receiver episode framing"
        )
        export = (
            b"\n".join(
                [
                    begins[0],
                    *rtt_rows((root / "receive.rtt").read_bytes(), nonce),
                    ends[0],
                ]
            )
            + b"\n"
        )
        (root / "receive-export.log").write_bytes(export)
        delivery = account(
            source,
            json.loads((submission / "intent.json").read_text()),
            (submission / "submission.jsonl").read_text(),
            json.loads((submission / "result.json").read_text()),
            parse_receiver(export, nonce),
            nonce,
        )
        (root / "delivery.json").write_text(json.dumps(delivery, indent=2) + "\n")
        report.update(
            status="capture-complete",
            capture_complete=True,
            complete_delivery=delivery["complete_delivery"],
        )
        report["receiver_transport"] = evaluate_receiver(raw, delivery)
        require(
            report["receiver_transport"]["passed"], "receiver transport check failed"
        )
        outcome = "passed"
    except BaseException as error:
        report["error"] = str(error) or type(error).__name__
        report["status"] = (
            "cancelled"
            if isinstance(error, (Cancelled, KeyboardInterrupt))
            else "failed"
        )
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
                "fixture_id": fixture.fixture_id,
                "run_id": args.run_id,
                "outcome": outcome,
                "accepted": False,
                "session_sha256": session.sha256,
                **image_hashes,
            },
        )
        verify(root)
    print(json.dumps(report))
    return 0 if report["capture_complete"] and not failures else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--session-manifest", type=Path, required=True)
    parser.add_argument(
        "--fixture", type=Path, default=Path("tests/hil/fixture-xiao-source.json")
    )
    parser.add_argument("--binding", type=Path, required=True)
    parser.add_argument("--receiver-build", type=Path, required=True)
    parser.add_argument("--source-build", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--profile", choices=("10ms", "7p5ms"), default="10ms")
    parser.add_argument(
        "--logic-driver", help="Optional freshly resolved fx2lafw:conn=BUS.ADDRESS"
    )
    parser.add_argument("--logic-samples", type=int, default=6000000)
    parser.add_argument(
        "--mode", choices=("mono", "stereo_a", "stereo_b"), required=True
    )
    try:
        return execute(parser.parse_args())
    except (Exception, Cancelled) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
