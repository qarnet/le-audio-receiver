"""Exact finite payload/receiver-episode accounting, not codec or timing proof.

SPDX-License-Identifier: MIT
RX ISOAL sequence is not the sender's HCI sequence. Identify unique payload
occurrences independently; refuse ambiguous repeated-frame mappings.
"""

import json
import re
import struct
import zlib

from bap_central_corpus import validate_transports
from lc3_reference import CorpusError, integer, json_file, require, sha256, unique_fields

BEGIN = re.compile(
    rb"LC3_RX_BEGIN version=1 nonce=([0-9a-f]{32}) count=(\d+) bytes=(\d+) dropped=(\d+) oversize=(\d+) expired=([01])$"
)
ROW = re.compile(
    rb"LC3_RX i=(\d+) slot=([01]) seq=(\d+) flags=([0-3]) ts=(\d+) length=(\d+) crc=([0-9a-f]{8}) data=([0-9a-f]*)"
)


def parse_receiver(raw, nonce):
    require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid receiver nonce")
    require(len(raw) <= 2_000_000, "receiver export exceeds budget")
    lines = raw.replace(b"\r\n", b"\n").splitlines()
    # Shell prompts can prefix the first line; framing is anchored to the marker.
    require(
        raw.count(b"LC3_RX_BEGIN") == raw.count(b"LC3_RX_END") == 1,
        "missing/duplicate receiver episode",
    )
    first = next(i for i, line in enumerate(lines) if b"LC3_RX_BEGIN" in line)
    begin = BEGIN.search(lines[first])
    require(begin is not None, "malformed receiver header")
    require(begin.group(1).decode() == nonce, "stale/wrong receiver nonce")
    count, size, dropped, oversize, expired = map(int, begin.groups()[1:])
    require(
        count <= 512 and size <= 32768 and not (dropped or oversize or expired),
        "incomplete/expired receiver capture",
    )
    records = []
    for i in range(count):
        require(first + 1 + i < len(lines), "truncated receiver export")
        match = ROW.fullmatch(lines[first + 1 + i])
        require(match is not None, "malformed receiver record")
        ordinal, slot, seq, flags, ts, length = map(int, match.groups()[:6])
        require(
            ordinal == i and seq <= 65535 and ts <= 0xFFFFFFFF and length <= 240,
            "receiver record order/range mismatch",
        )
        payload = bytes.fromhex(match.group(8).decode())
        require(len(payload) == length, "receiver payload extent mismatch")
        header = struct.pack("<IIHHHH", ordinal, ts, seq, length, slot, flags)
        require(
            zlib.crc32(payload, zlib.crc32(header)) == int(match.group(7), 16),
            "receiver metadata/payload checksum mismatch",
        )
        records.append(
            {
                "slot": slot,
                "sequence": seq,
                "flags": flags,
                "timestamp": ts,
                "payload": payload,
            }
        )
    terminal = first + 1 + count
    require(
        terminal < len(lines)
        and lines[terminal] == f"LC3_RX_END nonce={nonce} count={count}".encode(),
        "missing receiver terminal record",
    )
    require(
        sum(len(r["payload"]) for r in records) == size,
        "receiver byte accounting mismatch",
    )
    require(
        raw.count(b"LC3_RX i=") == count,
        "extra/replayed receiver record",
    )
    return records


def account_files(source, submission, received, nonce):
    """Read the three writer artifacts without last-key-wins JSON semantics."""
    return account(
        source,
        json_file(submission / "intent.json"),
        (submission / "submission.jsonl").read_text(encoding="utf-8"),
        json_file(submission / "result.json"),
        received,
        nonce,
    )


def account(
    source, intent, submission_lines, terminal, received, nonce, receiver_slots=None
):
    require(
        isinstance(intent, dict)
        and isinstance(terminal, dict)
        and isinstance(nonce, str)
        and re.fullmatch(r"[0-9a-f]{32}", nonce) is not None
        and intent.get("nonce") == terminal.get("nonce") == nonce,
        "wrong source nonce",
    )
    for record in (intent, terminal):
        integer(record.get("schema_version"), "source schema", maximum=1)
        require(
            integer(record.get("intended_events"), "intended events") == source.count,
            "wrong intended event count",
        )
    require(
        intent.get("profile") == source.profile
        and intent.get("mode") == source.mode
        and integer(intent.get("frame_us"), "frame duration") == source.frame_us
        and intent.get("source_ids") == list(source.source_ids)
        and intent.get("payload_sha256") == [sha256(p) for p in source.payloads]
        and intent.get("reference_index_sha256") == source.reference_index_sha256,
        "wrong source/corpus/profile identity",
    )
    streams = 2 if source.mode == "stereo_a" else 1
    validate_transports(source, intent.get("transports"))
    receiver_slots = list(range(streams)) if receiver_slots is None else receiver_slots
    require(
        len(receiver_slots) == streams
        and len(set(receiver_slots)) == streams
        and all(type(s) is int and s in (0, 1) for s in receiver_slots),
        "invalid receiver stream binding",
    )
    require(
        terminal.get("submission_complete") is True
        and "error" in terminal
        and terminal["error"] is None
        and integer(terminal.get("complete_events"), "complete events") == source.count
        and terminal.get("submitted_per_stream") == [source.count] * streams
        and all(type(n) is int for n in terminal["submitted_per_stream"]),
        "incomplete source submission",
    )
    expected = [source.frame(i) for i in range(source.count)]
    intended_hashes = [[sha256(p) for p in row] for row in expected]
    require(
        intent.get("event_payload_sha256") == intended_hashes,
        "intent payload order mismatch",
    )
    try:
        submitted = [
            json.loads(line, object_pairs_hook=unique_fields)
            for line in submission_lines.splitlines()
        ]
    except json.JSONDecodeError as error:
        raise CorpusError("malformed submission journal") from error
    require(len(submitted) == source.count * streams, "submission event count mismatch")
    origin, previous_return = None, 0
    for row, (i, stream) in zip(
        submitted, ((i, s) for i in range(source.count) for s in range(streams))
    ):
        require(
            isinstance(row, dict)
            and row.get("nonce") == nonce
            and integer(row.get("event"), "event index", minimum=0) == i
            and integer(row.get("stream"), "stream index", minimum=0) == stream
            and row.get("submitted") is True
            and "error" not in row
            and row.get("payload_sha256") == intended_hashes[i][stream]
            and integer(row.get("bytes"), "payload size") == len(expected[i][stream]),
            "submission content/stream mismatch",
        )
        target, start, end = (
            integer(row.get(key), key, minimum=0, maximum=2**63 - 1)
            for key in ("intended_monotonic_ns", "submit_monotonic_ns", "return_monotonic_ns")
        )
        if origin is None:
            origin = target
        require(
            target == origin + i * source.frame_us * 1000
            and max(target, previous_return) <= start <= end,
            "inconsistent submission timeline",
        )
        previous_return = end
    summaries = []
    for slot in range(streams):
        lookup = {}
        for i, row in enumerate(expected):
            lookup.setdefault(row[slot], []).append(i)
        last_index, previous_seq, sequence_epoch, observed_offset = -1, None, 0, None
        matched, invalid, empty = [], [], []
        faults = {}
        for record in (r for r in received if r["slot"] == receiver_slots[slot]):
            seq = record["sequence"]
            if previous_seq is not None:
                step = (seq - previous_seq) & 65535
                require(
                    0 < step < 32768, "duplicate/reordered/ambiguous receiver sequence"
                )
                sequence_epoch += step
            else:
                sequence_epoch = seq
            previous_seq = seq
            if not (record["flags"] & 1):
                invalid.append(seq)
                faults[sequence_epoch] = "invalid"
                continue
            if not record["payload"]:
                empty.append(seq)
                faults[sequence_epoch] = "empty"
                continue
            matches = lookup.get(record["payload"], [])
            require(matches, "wrong payload or receiver stream")
            require(
                len(matches) == 1,
                "ambiguous repeated SDU occurrence; exact mapping unavailable",
            )
            index = matches[0]
            require(index > last_index, "duplicated/reordered source occurrence")
            last_index = index
            offset = sequence_epoch - index
            if observed_offset is None:
                observed_offset = offset
            require(
                offset == observed_offset,
                "receiver timeline/source occurrence relation changed",
            )
            matched.append(index)
        require(matched, "receiver stream has no independently identified payload")
        missing = [i for i in range(source.count) if i not in matched]
        # Map faults only after the first unique payload anchors the unwrapped
        # sequence. Leading/trailing callbacks can lie outside this finite run.
        losses = [
            {"index": i, "observation": faults.get(observed_offset + i, "no_callback")}
            for i in missing
        ]
        # Preserve frozen minimum valid transport fraction. This is not a PLC
        # verdict; production PLC and runtime gates remain independently required.
        require(
            len(matched) * 10 >= source.count * 9,
            "receiver valid delivery below frozen 90% minimum",
        )
        summaries.append(
            {
                "slot": receiver_slots[slot],
                "intended": source.count,
                "received_indices": matched,
                "missing_indices": missing,
                "losses": losses,
                "outside_extent_faults": [
                    {"sequence": epoch & 65535, "observation": kind}
                    for epoch, kind in faults.items()
                    if not 0 <= epoch - observed_offset < source.count
                ],
                "invalid_receiver_sequences": invalid,
                "empty_receiver_sequences": empty,
                "observed_sequence_offset": observed_offset,
            }
        )
    require(
        all(r["slot"] in receiver_slots for r in received), "unexpected receiver stream"
    )
    return {
        "nonce": nonce,
        "content_mapping_passed": True,
        "complete_delivery": all(not s["missing_indices"] for s in summaries),
        "streams": summaries,
        "scope": "exact valid payload mapping only; PLC/runtime/physical provenance gates separate",
    }
