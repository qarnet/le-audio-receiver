"""Owned raw RTT capture. Fixed OpenOCD argv; private shutdown pipe, no RPC socket.

SPDX-License-Identifier: MIT
"""

import os
from pathlib import Path
import re
import signal
import socket
import struct
import subprocess
import threading
import time

from lc3_reference import require


class RTTReader:
    def __init__(self, probe, address, output, *, budget=150000, deadline=90):
        require(re.fullmatch(r"[A-Za-z0-9]+", probe) is not None, "unsafe RTT probe")
        require(
            0x20000000 <= address < 0x20028000, "RTT control block outside CPUAPP SRAM"
        )
        require(isinstance(budget, int) and budget > 0, "invalid RTT byte budget")
        require(0 < deadline <= 90, "invalid RTT capture deadline")
        self.output = Path(output)
        self.budget, self.deadline = budget, deadline
        self.error = None
        self._stop = threading.Event()
        self._process = None
        self._socket = None
        self._thread = None
        self._logs = []
        self._out = None
        self._started = False
        reservation = socket.socket()
        reservation.bind(("127.0.0.1", 0))
        self.port = reservation.getsockname()[1]
        reservation.close()
        self.argv = [
            "openocd",
            "-c",
            "bindto 127.0.0.1",
            "-c",
            "gdb port disabled",
            "-c",
            "tcl port pipe",
            "-c",
            "telnet port disabled",
            "-f",
            "interface/cmsis-dap.cfg",
            "-c",
            "adapter serial " + probe,
            "-c",
            "transport select swd",
            "-f",
            "target/nordic/nrf54l.cfg",
            "-c",
            "adapter speed 4000",
            "-c",
            "reset_config none connect_deassert_srst",
            "-c",
            "init",
            "-c",
            "targets nrf54l.cpu",
            "-c",
            "poll",
            "-c",
            'if {[nrf54l.cpu curstate] ne "running"} {error "RTT requires running target"}',
            "-c",
            f'rtt setup 0x{address:x} 0x10 "SEGGER RTT"',
            "-c",
            "rtt start",
            "-c",
            "rtt polling_interval 1",
            "-c",
            f"rtt server start {self.port} 0",
        ]

    def start(self):
        require(not self._started and not self._stop.is_set(), "RTT owner already used")
        self._started = True
        try:
            # Claim the evidence file before starting any external process.
            self._out = self.output.open("xb")
            for suffix in (".stdout", ".stderr"):
                self._logs.append(self.output.with_suffix(suffix).open("xb"))
            self._process = subprocess.Popen(
                self.argv,
                stdin=subprocess.PIPE,
                stdout=self._logs[0],
                stderr=self._logs[1],
                start_new_session=True,
            )
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                if self._process.poll() is not None:
                    raise RuntimeError("RTT OpenOCD exited during startup")
                logs = self._check_logs()
                if (
                    f"Listening on port {self.port} for rtt connections".encode()
                    not in logs
                ):
                    time.sleep(0.02)
                    continue
                try:
                    self._socket = socket.create_connection(
                        ("127.0.0.1", self.port), timeout=0.2
                    )
                    break
                except OSError:
                    time.sleep(0.02)
            if self._socket is None:
                raise RuntimeError("RTT listener startup timeout")
            self._socket.settimeout(0.1)
            self._thread = threading.Thread(
                target=self._read, name="owned-lc3-rtt", daemon=False
            )
            self._thread.start()
        except BaseException:
            try:
                self.close()
            except Exception:
                pass  # Preserve the startup exception; close still attempts all resources.
            raise

    def _check_logs(self):
        chunks = []
        for log in self._logs:
            require(
                os.fstat(log.fileno()).st_size <= 1_000_000,
                "RTT process log budget exhausted",
            )
            with open(log.name, "rb") as file:
                chunks.append(file.read(1_000_001))
        raw = b"\n".join(chunks)
        require(
            re.search(rb"(?im)^\s*(?:warn(?:ing)?|error)\s*:", raw) is None,
            "RTT process warned or reported error",
        )
        return raw

    def _read(self):
        started, total = time.monotonic(), 0
        try:
            if self._out is None or self._socket is None:
                raise RuntimeError("RTT resources not opened")
            with self._out as out:
                while not self._stop.is_set():
                    self._check_logs()
                    if time.monotonic() - started >= self.deadline:
                        raise RuntimeError("RTT capture deadline exhausted")
                    try:
                        data = self._socket.recv(4096)
                    except socket.timeout:
                        continue
                    if not data:
                        raise RuntimeError("RTT stream ended before owner close")
                    remaining = self.budget - total
                    out.write(data[:remaining])
                    out.flush()
                    total += len(data)
                    require(total <= self.budget, "RTT byte budget exhausted")
        except Exception as error:
            if not self._stop.is_set():
                self.error = error

    def close(self):
        self._stop.set()
        failures = []
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join(2)
            if self._thread.is_alive():
                failures.append("RTT reader did not stop")
        if self._socket is not None:
            self._socket.close()
        if self._process is not None:
            if self._process.poll() is None:
                try:
                    # OpenOCD signals can interrupt an active libusb transaction
                    # and create real CMSIS-DAP errors. Ask its event loop to stop
                    # through a parent-owned stdin RPC pipe, never a TCP command
                    # server. Only this fixed shutdown packet is exposed here.
                    if self._process.stdin is not None:
                        self._process.stdin.write(b"shutdown\x1a")
                        self._process.stdin.flush()
                except (BrokenPipeError, OSError):
                    pass
                try:
                    self._process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    failures.append("RTT graceful shutdown timed out")
                    try:
                        os.killpg(self._process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    self._process.wait(timeout=3)
            if self._process.stdin is not None:
                self._process.stdin.close()
        if self._out is not None and not self._out.closed:
            self._out.close()
        if self._logs and all(not log.closed for log in self._logs):
            try:
                self._check_logs()
            except Exception as error:
                failures.append(str(error))
        for log in self._logs:
            log.close()
        if self.error:
            failures.append(f"RTT capture failed: {self.error}")
        if failures:
            raise RuntimeError("; ".join(failures))


def receiver_export(uart, rtt, nonce):
    """Keep the original UART dump order when inserting the binary RTT records."""
    require(
        uart.count(b"LC3_RX_BEGIN") == uart.count(b"LC3_RX_END") == 1
        and b"LC3_RX i=" not in uart,
        "missing, duplicate or mixed receiver episode",
    )
    markers = re.findall(rb"LC3_RX_(?:BEGIN|END)[^\r\n]*", uart)
    require(len(markers) == 2, "receiver markers must be on separate lines")
    begin, end = markers
    require(begin.startswith(b"LC3_RX_BEGIN"), "receiver end before begin")
    return b"\n".join([begin, *rtt_rows(rtt, nonce), end, b""])


def rtt_rows(raw, nonce):
    require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid RTT nonce")
    require(len(raw) <= 150000, "RTT export exceeds budget")
    require(raw[:36] == b"LCAR" + nonce.encode(), "wrong/stale RTT episode")
    rows, offset = [], 36
    while offset < len(raw):
        require(
            offset + 24 <= len(raw) and raw[offset : offset + 4] == b"LCR1",
            "truncated/malformed RTT packet",
        )
        i, ts, seq, size, slot, flags, crc = struct.unpack_from(
            "<IIHHHHI", raw, offset + 4
        )
        offset += 24
        require(
            size <= 240 and offset + size <= len(raw), "RTT payload extent mismatch"
        )
        data = raw[offset : offset + size]
        offset += size
        rows.append(
            f"LC3_RX i={i} slot={slot} seq={seq} flags={flags} ts={ts} length={size} crc={crc:08x} data={data.hex()}".encode()
        )
    return rows
