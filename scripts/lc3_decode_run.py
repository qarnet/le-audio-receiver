"""Bounded native decoder process and encoded result boundary.

SPDX-License-Identifier: MIT
"""

import json
import os
from pathlib import Path
import re
import resource
import signal
import struct
import subprocess
import tempfile
import threading
import time

from lc3_reference import CorpusError, require, sha256

DIAGNOSTIC_LIMIT = 65536
GAP_SEQUENCE, GAP_CADENCE, GAP_LEFT, GAP_RIGHT, GAP_BOTH, GAP_REBASE = range(15, 21)
RESULT = re.compile(
    rb"^LC3_RESULT blocks=(\d+) samples=(\d+) total=(\d+) plc=(\d+) errors=(\d+)$", re.M
)


class NativeRunError(CorpusError):
    def __init__(self, message, attempt):
        super().__init__(message)
        self.attempt = attempt


class Cancelled(BaseException):
    pass


def validate(pcm, trace, stdout, stderr, count, frame_us, channels, control):
    interval = frame_us * 48000 // 1000000 * 2
    output_count = count - int(control == GAP_REBASE)
    require(len(pcm) == output_count * interval * 2, "decoder output extent mismatch")
    require(len(trace) == output_count * 8, "decoder event extent mismatch")
    events = list(struct.iter_unpack("<II", trace))
    expected_events = [(i, interval) for i in range(count)]
    if control == GAP_REBASE:
        del expected_events[count // 2]
    elif control in (GAP_SEQUENCE, GAP_CADENCE, GAP_LEFT, GAP_RIGHT, GAP_BOTH):
        # The next callback must render the missing interval before its own.
        expected_events[count // 2] = (count // 2 + 1, interval)
    require(
        events == expected_events,
        "decoder event order/size mismatch",
    )
    matches = RESULT.findall(stdout)
    require(len(matches) == 1, "missing/duplicate decoder result")
    blocks, words, total, plc, errors = map(int, matches[0])
    expected_plc = 0
    if control in (11, 13, GAP_SEQUENCE, GAP_CADENCE, GAP_BOTH):
        expected_plc = channels
    elif control in (9, 10, 12, GAP_LEFT, GAP_RIGHT):
        expected_plc = 1
    expected_errors = 1 if control == 14 else 0
    require(
        blocks == output_count and words == output_count * interval,
        "decoder interval count mismatch",
    )
    require(
        total == (0 if control == 2 else output_count * channels)
        and plc == expected_plc
        and errors == expected_errors,
        "unexpected decoder PLC/error/frame counts",
    )
    diagnostics = (stdout + stderr).replace(
        b"WARNING: Using a test - not safe - entropy source\n", b""
    )
    require(
        not re.search(rb"(?i)\b(warning|fatal|LC3_ERROR)\b", diagnostics),
        "decoder runtime diagnostic",
    )
    return {
        "blocks": blocks,
        "samples": words,
        "total_frames": total,
        "plc_frames": plc,
        "decode_errors": errors,
    }


def run(
    executable,
    payload,
    frame_us,
    channels,
    octets,
    count,
    control=0,
    *,
    evidence=None,
    timeout=30,
    stage_budget=0,
):
    require(
        frame_us in (7500, 10000)
        and channels in (1, 2)
        and 0 < count <= 10000
        and 0 < timeout <= 300,
        "invalid native run geometry/budget",
    )
    require(
        type(stage_budget) is int
        and 0 <= stage_budget <= 4_194_304
        and (stage_budget == 0 or evidence is not None),
        "invalid synthesis stage budget/evidence",
    )
    header = struct.pack("<4s5I", b"LCD1", frame_us, channels, octets, count, control)
    if evidence is not None:
        evidence = Path(evidence)
        evidence.mkdir()
    expected_pcm = count * (frame_us * 48000 // 1000000) * 4
    expected_trace = count * 8
    hard_limit = max(
        expected_pcm + 1, expected_trace + 1, DIAGNOSTIC_LIMIT + 1, stage_budget + 1
    )
    attempt = {
        "schema_version": 1,
        "geometry": {
            "frame_us": frame_us,
            "channels": channels,
            "octets": octets,
            "count": count,
            "control": control,
        },
        "payload_sha256": sha256(payload),
        "executable_sha256": sha256(Path(executable).read_bytes()),
        "timeout_seconds": timeout,
        "status": "error",
        "returncode": None,
    }
    process = None
    failure = None
    old_term = None
    started = time.monotonic()

    def limits():
        resource.setrlimit(resource.RLIMIT_FSIZE, (hard_limit, hard_limit))

    def cancel(signum, frame):
        raise Cancelled()

    with (
        tempfile.TemporaryFile() as output,
        tempfile.TemporaryFile() as trace_file,
        tempfile.TemporaryFile() as out_log,
        tempfile.TemporaryFile() as err_log,
        tempfile.TemporaryFile() as stage_file,
    ):
        try:
            if threading.current_thread() is threading.main_thread():
                old_term = signal.signal(signal.SIGTERM, cancel)
            env = dict(
                os.environ,
                LC3_OUTPUT_FD=str(output.fileno()),
                LC3_TRACE_FD=str(trace_file.fileno()),
            )
            env.pop("LC3_STAGE_FD", None)
            descriptors = [output.fileno(), trace_file.fileno()]
            if stage_budget:
                env["LC3_STAGE_FD"] = str(stage_file.fileno())
                descriptors.append(stage_file.fileno())
            process = subprocess.Popen(
                [str(executable)],
                stdin=subprocess.PIPE,
                stdout=out_log,
                stderr=err_log,
                env=env,
                pass_fds=tuple(descriptors),
                start_new_session=True,
                preexec_fn=limits,
            )
            first = True
            while True:
                require(time.monotonic() - started < timeout, "decoder timeout")
                require(
                    os.fstat(output.fileno()).st_size <= expected_pcm
                    and os.fstat(trace_file.fileno()).st_size <= expected_trace
                    and os.fstat(out_log.fileno()).st_size <= DIAGNOSTIC_LIMIT
                    and os.fstat(err_log.fileno()).st_size <= DIAGNOSTIC_LIMIT
                    and os.fstat(stage_file.fileno()).st_size <= stage_budget,
                    "decoder output budget exceeded",
                )
                try:
                    process.communicate(
                        input=header + payload if first else None, timeout=0.05
                    )
                    break
                except subprocess.TimeoutExpired:
                    first = False
            attempt["returncode"] = process.returncode
            require(
                process.returncode == 0,
                f"decoder execution failed ({process.returncode})",
            )
        except BaseException as error:
            failure = error
            attempt["status"] = (
                "cancelled"
                if isinstance(error, (Cancelled, KeyboardInterrupt))
                else "error"
            )
        finally:
            # Only this newly created session is owned. Reap immediate process;
            # remove same-session descendants even if its parent exited first.
            if process is not None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=5)
                if process.stdin:
                    process.stdin.close()
                attempt["returncode"] = process.returncode
            if old_term is not None:
                signal.signal(signal.SIGTERM, old_term)
        for stream in (output, trace_file, out_log, err_log, stage_file):
            stream.seek(0)
        pcm = output.read(expected_pcm + 1)
        trace = trace_file.read(expected_trace + 1)
        stage = stage_file.read(stage_budget + 1)
        stdout, stderr = (
            out_log.read(DIAGNOSTIC_LIMIT + 1),
            err_log.read(DIAGNOSTIC_LIMIT + 1),
        )
    if failure is None:
        try:
            require(
                len(stdout) <= DIAGNOSTIC_LIMIT and len(stderr) <= DIAGNOSTIC_LIMIT,
                "decoder diagnostic budget exceeded",
            )
            attempt["statistics"] = validate(
                pcm, trace, stdout, stderr, count, frame_us, channels, control
            )
            require(
                len(stage) <= stage_budget
                and (not stage_budget or stage[:4] in (b"MDI1", b"MDI2")),
                "missing/oversize synthesis stage capture",
            )
            attempt["status"] = "complete"
        except CorpusError as error:
            failure = error
    attempt["elapsed_seconds"] = time.monotonic() - started
    attempt["error"] = (
        ("decoder cancelled" if attempt["status"] == "cancelled" else str(failure))
        if failure
        else None
    )
    attempt["artifacts"] = {
        name: {"bytes": len(data), "sha256": sha256(data)}
        for name, data in (
            ("actual.pcm", pcm),
            ("events.bin", trace),
            ("stdout.log", stdout),
            ("stderr.log", stderr),
        )
    }
    if stage_budget:
        attempt["artifacts"]["synthesis.bin"] = {
            "bytes": len(stage),
            "sha256": sha256(stage),
        }
    if evidence is not None:
        for name, data in (
            ("actual.pcm", pcm),
            ("events.bin", trace),
            ("stdout.log", stdout),
            ("stderr.log", stderr),
        ):
            (evidence / name).write_bytes(data)
        if stage_budget:
            (evidence / "synthesis.bin").write_bytes(stage)
        (evidence / "attempt.json").write_text(json.dumps(attempt, indent=2) + "\n")
    if failure:
        raise NativeRunError(attempt["error"], attempt)
    return pcm, stdout + stderr
