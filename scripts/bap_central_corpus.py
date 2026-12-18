"""Sealed finite LC3 source and checked datagram writer.

SPDX-License-Identifier: MIT
Submission evidence only. No encoder, looping, release tail or RF verdict.
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import select
import socket
import threading
import time

from bap_central_endpoint import frozen_transport_properties
from lc3_reference import (
    CorpusError,
    member,
    require,
    sha256,
    validate_sources,
    validate_reference,
)

TRANSPORT_ROUTES = {
    "noise_vs_envelope": {
        "id": "noise_vs_envelope",
        "left": "syn.noise_fir",
        "right": "syn.tone_triangular_envelope",
    }
}


class CorpusStreamError(RuntimeError):
    pass


@dataclass(frozen=True)
class FrozenSource:
    mode: str
    profile: str
    frame_us: int
    octets: int
    count: int
    payloads: tuple
    source_ids: tuple
    reference_index_sha256: str

    @classmethod
    def load(cls, root, profile, mode, *, source=None, route=None):
        root = Path(root)
        index, resources = validate_sources(root)
        reference = validate_reference(root, resources)
        require(
            profile in reference["profiles"]
            and mode in ("mono", "stereo_a", "stereo_b"),
            "unsupported frozen profile/mode",
        )
        if mode == "mono":
            require(source and not route, "mono corpus mode requires source, not route")
            ids = (source,)
        else:
            require(
                route and not source, "stereo corpus mode requires route, not source"
            )
            matches = [r for r in index["routing"] if r["id"] == route]
            if route in TRANSPORT_ROUTES:
                matches.append(TRANSPORT_ROUTES[route])
            require(len(matches) == 1, "unknown frozen route")
            ids = (matches[0]["left"], matches[0]["right"])
        cases = {(c["source_id"], c["profile"]): c for c in reference["cases"]}
        require(all((s, profile) in cases for s in ids), "unknown frozen source")
        selected = [cases[(s, profile)] for s in ids]
        require(
            len({c["frame_count"] for c in selected}) == 1,
            "unequal frozen stream extents",
        )
        payloads = tuple(
            member(root, c["frames"]["path"]).read_bytes() for c in selected
        )
        require(
            all(sha256(p) == c["frames"]["sha256"] for p, c in zip(payloads, selected)),
            "frozen payload changed after validation",
        )
        geometry = reference["profiles"][profile]
        return cls(
            mode,
            profile,
            geometry["frame_us"],
            geometry["octets"],
            selected[0]["frame_count"],
            payloads,
            ids,
            sha256((root / "reference-index.json").read_bytes()),
        )

    def frame(self, i):
        if not 0 <= i < self.count:
            raise IndexError("finite corpus EOF")
        values = tuple(
            p[i * self.octets : (i + 1) * self.octets] for p in self.payloads
        )
        return (b"".join(values),) if self.mode == "stereo_b" else values


def validate_transports(source, transports):
    """Bind the negotiated LC3 bytes to the writer's ordered channel routes."""
    routes = {"stereo_a": ([1, 2],), "stereo_b": ([3],), "mono": ([1], [2])}
    require(
        isinstance(transports, list)
        and all(isinstance(t, dict) for t in transports)
        and [t.get("channel_alloc") for t in transports] in routes[source.mode],
        "invalid transport channel order",
    )
    size = source.octets * (2 if source.mode == "stereo_b" else 1)
    integers = ("channel_alloc", "write_mtu", "frame_us", "frame_bytes", "codec")
    for t in transports:
        qos = t.get("qos")
        require(
            all(type(t.get(k)) is int for k in integers)
            and t["write_mtu"] >= size
            and t["frame_us"] == source.frame_us
            and t["frame_bytes"] == source.octets
            and isinstance(qos, dict)
            and type(qos.get("Interval")) is int
            and type(qos.get("SDU")) is int
            and isinstance(t.get("configuration_hex"), str),
            "wrong negotiated transport geometry",
        )
        try:
            frozen_transport_properties(
                {
                    "Codec": t["codec"],
                    "Configuration": bytes.fromhex(t["configuration_hex"]),
                    "QoS": qos,
                },
                source.profile,
                expected_channel=t["channel_alloc"],
            )
        except (ValueError, TypeError, OverflowError) as error:
            raise CorpusError(f"invalid transport configuration: {error}") from error


class FiniteWriter:
    """Own duplicate socket descriptors; never mutate caller's blocking flags."""

    def __init__(self, source, transports, *, nonce, evidence, write_timeout=1.0):
        if not isinstance(source, FrozenSource) or not 0 < write_timeout <= 5:
            raise CorpusStreamError("invalid finite source/write budget")
        if len(nonce) != 32 or any(c not in "0123456789abcdef" for c in nonce):
            raise CorpusStreamError("invalid source session nonce")
        required = 2 if source.mode == "stereo_a" else 1
        if len(transports) != required:
            raise CorpusStreamError("frozen mode/transport count mismatch")
        ordered = sorted(
            (dict(t) for t in transports), key=lambda t: t["channel_alloc"]
        )
        allocs = [t["channel_alloc"] for t in ordered]
        if (
            (source.mode == "stereo_a" and allocs != [1, 2])
            or (source.mode == "stereo_b" and allocs != [3])
            or (source.mode == "mono" and allocs[0] not in (1, 2))
        ):
            raise CorpusStreamError("frozen transport channel allocation mismatch")
        size = source.octets * (2 if source.mode == "stereo_b" else 1)
        if any(t["write_mtu"] < size for t in ordered):
            raise CorpusStreamError("acquired MTU cannot carry frozen SDU")
        self.source = source
        self.transports = ordered
        self.nonce = nonce
        self.evidence = Path(evidence)
        self.write_timeout = write_timeout
        self.error = None
        self.complete = False
        self.frames = 0
        self.submitted = [0] * required
        self._sockets = []
        self._thread = None
        self._stop = threading.Event()
        self._done = threading.Event()
        self._journal = None

    def start(self):
        if self._thread is not None:
            return
        self.evidence.mkdir()
        try:
            try:
                validate_transports(self.source, self.transports)
            except CorpusError as error:
                raise CorpusStreamError(str(error)) from error
            sockets = set()
            for t in self.transports:
                duplicate = os.dup(t["fd"])
                try:
                    owned = socket.socket(fileno=duplicate)
                except BaseException:
                    os.close(duplicate)
                    raise
                self._sockets.append(owned)
                stat = os.fstat(owned.fileno())
                identity = (stat.st_dev, stat.st_ino)
                if identity in sockets:
                    raise CorpusStreamError("Mode A requires distinct transport sockets")
                sockets.add(identity)
                if owned.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) not in (
                    socket.SOCK_DGRAM,
                    socket.SOCK_SEQPACKET,
                ):
                    raise CorpusStreamError(
                        "frozen payload requires datagram/SEQPACKET transport"
                    )
            (self.evidence / "intent.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "scope": "source submission, not receiver delivery",
                        "nonce": self.nonce,
                        "clock": "Linux monotonic_ns, not controller time",
                        "profile": self.source.profile,
                        "mode": self.source.mode,
                        "frame_us": self.source.frame_us,
                        "intended_events": self.source.count,
                        "source_ids": self.source.source_ids,
                        "payload_sha256": [sha256(p) for p in self.source.payloads],
                        "reference_index_sha256": self.source.reference_index_sha256,
                        "transports": [
                            {
                                k: t[k]
                                for k in (
                                    "channel_alloc",
                                    "write_mtu",
                                    "frame_us",
                                    "frame_bytes",
                                    "codec",
                                    "configuration_hex",
                                    "qos",
                                )
                                if k in t
                            }
                            for t in self.transports
                        ],
                        "event_payload_sha256": [
                            [sha256(p) for p in self.source.frame(i)]
                            for i in range(self.source.count)
                        ],
                    },
                    indent=2,
                )
                + "\n"
            )
            self._journal = (self.evidence / "submission.jsonl").open("x")
            self._thread = threading.Thread(
                target=self._run, name="finite-lc3-writer", daemon=False
            )
            self._thread.start()
        except BaseException as error:
            self._thread = None
            self.error = error
            self._close()
            self._save_result()
            raise

    def _send(self, sock, payload):
        deadline = time.monotonic() + self.write_timeout
        while not self._stop.is_set():
            try:
                written = sock.send(payload, socket.MSG_DONTWAIT | socket.MSG_NOSIGNAL)
                if written != len(payload):
                    raise CorpusStreamError(
                        f"short ISO write: {written}/{len(payload)}"
                    )
                return written
            except BlockingIOError:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise CorpusStreamError("ISO write budget exhausted")
                select.select([], [sock], [], min(remaining, 0.02))
        raise CorpusStreamError("finite submission cancelled")

    def _run(self):
        started = time.monotonic_ns()
        try:
            for i in range(self.source.count):
                target = started + i * self.source.frame_us * 1000
                wait = (target - time.monotonic_ns()) / 1e9
                if self._stop.is_set() or (wait > 0 and self._stop.wait(wait)):
                    raise CorpusStreamError("finite submission cancelled")
                for stream, payload in enumerate(self.source.frame(i)):
                    entry = {
                        "nonce": self.nonce,
                        "event": i,
                        "stream": stream,
                        "intended_monotonic_ns": target,
                        "submit_monotonic_ns": time.monotonic_ns(),
                        "payload_sha256": sha256(payload),
                        "bytes": len(payload),
                        "submitted": False,
                    }
                    try:
                        self._send(self._sockets[stream], payload)
                        entry["submitted"] = True
                        self.submitted[stream] += 1
                    except Exception as error:
                        entry["error"] = str(error)
                        raise
                    finally:
                        entry["return_monotonic_ns"] = time.monotonic_ns()
                        if self._journal is None:
                            raise CorpusStreamError("submission journal not open")
                        self._journal.write(json.dumps(entry) + "\n")
                        self._journal.flush()
                self.frames += 1
            self.complete = True
        except Exception as error:
            self.error = error
        finally:
            try:
                self._close()
                self._save_result()
            except Exception as error:
                self.error = error
                self.complete = False
            finally:
                self._done.set()

    def _save_result(self):
        (self.evidence / "result.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "nonce": self.nonce,
                    "submission_complete": self.complete,
                    "intended_events": self.source.count,
                    "complete_events": self.frames,
                    "submitted_per_stream": self.submitted,
                    "error": str(self.error) if self.error else None,
                    "scope": "source submission only; no RF/PCM/analog verdict",
                },
                indent=2,
            )
            + "\n"
        )

    def _close(self):
        for owned in self._sockets:
            owned.close()
        self._sockets.clear()
        if self._journal is not None:
            self._journal.close()
            self._journal = None

    def stop(self):
        self._stop.set()

    def join(self, timeout_s=2.0):
        if self._thread is None:
            return True
        self._thread.join(timeout_s)
        return not self._thread.is_alive()
