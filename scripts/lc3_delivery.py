"""Exact finite payload/receiver-episode accounting, not codec or timing proof.

SPDX-License-Identifier: MIT
RX ISOAL sequence is not the sender's HCI sequence. Identify unique payload
occurrences independently; refuse ambiguous repeated-frame mappings.
"""

import json
import re
import struct
import zlib

from lc3_reference import require, sha256

BEGIN = re.compile(
    rb"LC3_RX_BEGIN version=1 nonce=([0-9a-f]{32}) count=(\d+) bytes=(\d+) dropped=(\d+) oversize=(\d+) expired=([01])"
)
ROW = re.compile(
    rb"LC3_RX i=(\d+) slot=([01]) seq=(\d+) flags=([0-3]) ts=(\d+) length=(\d+) crc=([0-9a-f]{8}) data=([0-9a-f]*)"
)


def parse_receiver(raw, nonce):
    require(re.fullmatch(r"[0-9a-f]{32}", nonce) is not None, "invalid receiver nonce")
    require(len(raw) <= 2_000_000, "receiver export exceeds budget")
    lines = raw.replace(b"\r\n", b"\n").splitlines()
    # Shell prompts can prefix the first line; framing is anchored to the marker.
    starts = [
        (i, BEGIN.search(line)) for i, line in enumerate(lines) if BEGIN.search(line)
    ]
    require(len(starts) == 1, "missing/duplicate receiver episode")
    first, begin = starts[0]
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
        not any(
            b"LC3_RX_BEGIN" in line or b"LC3_RX i=" in line
            for line in lines[terminal + 1 :]
        ),
        "extra/replayed receiver episode",
    )
    return records


def account(
    source, intent, submission_lines, terminal, received, nonce, receiver_slots=None
):
    require(intent["nonce"] == terminal["nonce"] == nonce, "wrong source nonce")
    require(
        intent["profile"] == source.profile
        and intent["mode"] == source.mode
        and intent["reference_index_sha256"] == source.reference_index_sha256,
        "wrong source/corpus/profile identity",
    )
    streams = 2 if source.mode == "stereo_a" else 1
    receiver_slots = list(range(streams)) if receiver_slots is None else receiver_slots
    require(
        len(receiver_slots) == streams
        and len(set(receiver_slots)) == streams
        and all(s in (0, 1) for s in receiver_slots),
        "invalid receiver stream binding",
    )
    require(
        intent["intended_events"] == source.count
        and terminal["submission_complete"]
        and terminal["complete_events"] == source.count
        and terminal["submitted_per_stream"] == [source.count] * streams,
        "incomplete source submission",
    )
    expected = [source.frame(i) for i in range(source.count)]
    intended_hashes = [[sha256(p) for p in row] for row in expected]
    require(
        intent["event_payload_sha256"] == intended_hashes,
        "intent payload order mismatch",
    )
    submitted = [json.loads(line) for line in submission_lines.splitlines()]
    require(len(submitted) == source.count * streams, "submission event count mismatch")
    for row, (i, stream) in zip(
        submitted, ((i, s) for i in range(source.count) for s in range(streams))
    ):
        require(
            row["nonce"] == nonce
            and row["event"] == i
            and row["stream"] == stream
            and row["submitted"]
            and row["payload_sha256"] == intended_hashes[i][stream]
            and row["bytes"] == len(expected[i][stream]),
            "submission content/stream mismatch",
        )
    summaries = []
    for slot in range(streams):
        lookup = {}
        for i, row in enumerate(expected):
            lookup.setdefault(row[slot], []).append(i)
        last_index, previous_seq, sequence_epoch, observed_offset = -1, None, 0, None
        matched, invalid, empty = [], [], []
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
                continue
            if not record["payload"]:
                empty.append(seq)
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
