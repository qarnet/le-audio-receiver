"""Owned direct fixed-input UCA222 relative capture, not electrical qualification.

No mixer changes, resampling, WAV repair, host-driver mutation or microphone fallback.
SPDX-License-Identifier: MIT
"""

import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import time

from lc3_reference import pcm_wav, require, sha256


def identity(command):
    usb = command(["lsusb", "-d", "08bb:2902"], 10)
    require(
        usb.returncode == 0 and len(re.findall(r"ID 08bb:2902", usb.stdout)) == 1,
        "UCA222 USB identity missing/ambiguous",
    )
    cards = []
    for card in Path("/sys/class/sound").glob("card[0-9]*"):
        if (card / "id").read_text().strip() != "CODEC":
            continue
        response = command(
            ["udevadm", "info", "--query=property", "--path=" + str(card)], 10
        )
        props = dict(
            line.split("=", 1) for line in response.stdout.splitlines() if "=" in line
        )
        if (
            response.returncode == 0
            and props.get("ID_VENDOR_ID") == "08bb"
            and props.get("ID_MODEL_ID") == "2902"
        ):
            require(props.get("ID_PATH"), "capture USB path unavailable")
            cards.append(
                {
                    key: props.get(key)
                    for key in ("ID_PATH", "ID_VENDOR_ID", "ID_MODEL_ID", "ID_SERIAL")
                }
            )
    require(len(cards) == 1, "direct CODEC capture card not uniquely resolved")
    mixer = command(
        [
            "sg",
            "audio",
            "-c",
            shlex.join(["amixer", "-D", "hw:CARD=CODEC", "contents"]),
        ],
        10,
    )
    require(
        mixer.returncode == 0 and not mixer.stderr, "capture mixer inventory failed"
    )
    require(
        not re.search(
            r"(?i)name='[^']*(?:capture[^']*(?:volume|switch|gain)|AGC)[^']*'",
            mixer.stdout,
        ),
        "capture gain/AGC control contradicts fixed-input policy",
    )
    require(
        "Capture Channel Map" in mixer.stdout and "chmap-fixed=FL,FR" in mixer.stdout,
        "stereo input mapping unavailable",
    )
    return {
        "usb": cards[0],
        "endpoint": "hw:CARD=CODEC,DEV=0",
        "input_policy": "fixed line input; no recording gain/AGC control",
        "raw_mixer": mixer.stdout,
        "mixer_sha256": sha256(mixer.stdout.encode()),
    }


class Capture:
    def __init__(self, output, command, cleanup, *, seconds=4):
        require(
            type(seconds) is int and 1 <= seconds <= 130, "invalid capture duration"
        )
        self.output = Path(output)
        self.command, self.seconds = command, seconds
        self.before = identity(command)
        self.logs = []
        self.process = None
        self.wave_file = None
        cleanup.register("UCA222 capture", self.close)

    def start(self):
        require(
            not self.output.exists() and self.process is None,
            "capture output/owner already used",
        )
        self.wave_file = self.output.open("xb")
        for suffix in (".stdout", ".stderr"):
            self.logs.append(Path(str(self.output) + suffix).open("xb"))
        argv = [
            "arecord",
            "--device",
            self.before["endpoint"],
            "--format",
            "S16_LE",
            "--rate",
            "48000",
            "--channels",
            "2",
            "--duration",
            str(self.seconds),
            "--file-type",
            "wav",
            "--dump-hw-params",
        ]
        self.argv = ["sg", "audio", "-c", "exec " + shlex.join(argv)]
        self.process = subprocess.Popen(
            self.argv,
            stdin=subprocess.DEVNULL,
            stdout=self.wave_file,
            stderr=self.logs[1],
            start_new_session=True,
        )
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            require(self.process.poll() is None, "ADC exited before sampled readiness")
            if self.output.is_file() and self.output.stat().st_size >= 44 + 4096:
                return
            time.sleep(0.005)
        raise RuntimeError("ADC sampled readiness timed out")

    def finish(self):
        if self.process is None:
            raise RuntimeError("ADC capture not started")
        self.process.wait(timeout=self.seconds + 5)
        for log in self.logs:
            log.flush()
        if self.wave_file is not None:
            self.wave_file.flush()
        diagnostics = Path(str(self.output) + ".stderr").read_text()
        require(
            self.process.returncode == 0
            and not re.search(
                r"(?i)\b(?:error|warning|overrun|xrun|underrun|failed)\b|rate is not accurate",
                diagnostics,
            ),
            "ADC capture failed/warned",
        )
        after = identity(self.command)
        require(
            after["usb"] == self.before["usb"]
            and after["endpoint"] == self.before["endpoint"],
            "capture identity changed",
        )
        data = self.output.read_bytes()
        parsed = pcm_wav(data)
        require(
            parsed["channels"] == 2 and parsed["samples"] == self.seconds * 48000,
            "ADC format/extent mismatch",
        )
        return {
            "before": self.before,
            "after": after,
            "argv": self.argv,
            "stdout_wav": str(self.output),
            "wav_sha256": sha256(data),
            "frames": len(parsed["pcm"]) // 4,
            "sample_rate": 48000,
            "channels": 2,
            "format": "S16_LE",
            "scope": "relative capture only; no calibrated headroom/fidelity/presentation acceptance",
        }

    def close(self):
        if self.process is not None and self.process.poll() is None:
            try:
                os.killpg(self.process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.process.wait(timeout=5)
        for log in self.logs:
            log.close()
        if self.wave_file is not None:
            self.wave_file.close()
