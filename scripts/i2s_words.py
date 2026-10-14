#!/usr/bin/env python3
"""Decode complete 16-bit stereo I2S words from bounded raw sigrok samples.

Geometry/content extraction only. No fresh identity, PCM-oracle or timing verdict.
SPDX-License-Identifier: MIT
"""

import argparse
from array import array
import configparser
import io
import json
from pathlib import Path
import re
import struct
import sys
import zipfile

from lc3_reference import require, sha256

MAX_BYTES = 32_000_000


def load_archive(path, expected_samples):
    """Read one original sigrok device; reject omitted/reordered chunk inventory."""
    require(
        isinstance(expected_samples, int) and 0 < expected_samples <= MAX_BYTES,
        "invalid expected sample count",
    )
    require(Path(path).stat().st_size <= MAX_BYTES, "capture archive exceeds budget")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        names = [entry.filename for entry in entries]
        require(len(names) == len(set(names)), "duplicate archive member")
        require(
            len(names) <= 256 and sum(e.file_size for e in entries) <= MAX_BYTES,
            "expanded capture exceeds budget",
        )
        require(set(names) >= {"version", "metadata"}, "missing sigrok metadata")
        require(
            archive.read("version").strip() == b"2",
            "unsupported sigrok archive version",
        )
        require(
            archive.getinfo("metadata").file_size <= 65536, "oversize capture metadata"
        )
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_file(io.StringIO(archive.read("metadata").decode("utf-8")))
        devices = [
            section for section in parser.sections() if section.startswith("device ")
        ]
        require(devices == ["device 1"], "ambiguous capture device inventory")
        meta = parser["device 1"]
        require(
            meta.get("capturefile") == "logic-1" and meta.getint("unitsize") == 1,
            "unsupported logic sample format",
        )
        probes = meta.getint("total probes")
        require(probes is not None and 1 <= probes <= 8, "unsupported channel count")
        chunks = [name for name in names if re.fullmatch(r"logic-1-[1-9][0-9]*", name)]
        require(
            chunks and chunks == [f"logic-1-{i}" for i in range(1, len(chunks) + 1)],
            "missing/reordered logic chunks",
        )
        require(
            set(names) == {"version", "metadata", *chunks}, "unexpected archive member"
        )
        require(
            sum(archive.getinfo(name).file_size for name in chunks) == expected_samples,
            "capture sample count mismatch",
        )
        raw = b"".join(archive.read(name) for name in chunks)
        return raw, dict(meta)


def decode(raw, *, bclk=0, ws=1, data=2, startup_from_idle=False):
    require(0 < len(raw) <= MAX_BYTES, "raw capture extent outside budget")
    require(
        len({bclk, ws, data}) == 3
        and all(isinstance(v, int) and 0 <= v < 8 for v in (bclk, ws, data)),
        "invalid/overlapping channel mapping",
    )
    clock_mask, ws_mask, data_mask = 1 << bclk, 1 << ws, 1 << data
    boundaries, rises = array("I"), array("I")
    for i in range(1, len(raw)):
        before, after = raw[i - 1], raw[i]
        if (before ^ after) & ws_mask:
            # NXP UM11732 section 3.2 permits WS changes at either leading or
            # trailing clock edges. Sampled-high WS is not itself a format fault.
            boundaries.append(i)
        if not (before & clock_mask) and after & clock_mask:
            rises.append(i)
    require(len(boundaries) >= 3 and rises, "no complete stereo I2S geometry")
    words, cursor, startup_prefix = [], 0, None
    while cursor < len(rises) and rises[cursor] < boundaries[0]:
        cursor += 1
    for ordinal, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
        first = cursor
        while cursor < len(rises) and rises[cursor] < end:
            cursor += 1
        if (
            startup_from_idle
            and ordinal == 0
            and cursor - first < 16
            and boundaries[0] < rises[0]
            and raw[start] & ws_mask
            and not any(value & clock_mask for value in raw[:start])
            and not any(value & data_mask for value in raw[:end])
        ):
            startup_prefix = {
                "start": start,
                "end": end,
                "clock_rises": cursor - first,
                "kind": "unqualified pre-clock pin/synchronization prefix",
                "full_startup_word_verified": False,
            }
            continue
        require(
            cursor - first == 16,
            f"complete halfword start={start} end={end} has {cursor - first} clock rises, expected 16",
        )
        if cursor == len(rises):
            # The final data bit belongs to the following I2S slot. No following
            # sampled edge means this one trailing word cannot be reconstructed.
            break
        edges = rises[first + 1 : cursor + 1]
        value = 0
        for edge in edges:
            value = (value << 1) | bool(raw[edge] & data_mask)
        if value & 0x8000:
            value -= 0x10000
        words.append(
            {
                "channel": 1 if raw[start] & ws_mask else 0,
                "value": value,
                "slot_start": start,
                "first_data_edge": edges[0],
                "last_data_edge": edges[-1],
            }
        )
    require(words, "no reconstructable I2S words")
    unpaired_prefix = int(words[0]["channel"] == 1)
    paired = words[unpaired_prefix:]
    unpaired_suffix = len(paired) % 2
    if unpaired_suffix:
        paired = paired[:-1]
    require(
        paired and all(word["channel"] == i % 2 for i, word in enumerate(paired)),
        "invalid stereo word ordering",
    )
    pcm = struct.pack("<" + "h" * len(paired), *(word["value"] for word in paired))
    return pcm, {
        "samples": len(raw),
        "frames": len(paired) // 2,
        "raw_sha256": sha256(raw),
        "pcm_sha256": sha256(pcm),
        "channels": {"bclk": bclk, "ws": ws, "data": data},
        "complete_halfwords_checked": len(boundaries)
        - 1
        - int(startup_prefix is not None),
        "startup_prefix": startup_prefix,
        "unpaired_prefix_words": unpaired_prefix,
        "unpaired_suffix_words": unpaired_suffix,
        "leading_partial_samples": boundaries[0],
        "trailing_partial_samples": len(raw) - boundaries[-1],
        "words": paired,
        "scope": "wire geometry/content extraction; freshness/oracle/timing not evaluated",
    }


def match_words(expected, captured):
    """One unique whole-window frame alignment; no gain fit or time warping."""
    require(
        expected and captured and len(expected) % 4 == len(captured) % 4 == 0,
        "invalid stereo word comparison extent",
    )
    require(
        len(expected) <= MAX_BYTES and len(captured) <= len(expected),
        "word comparison outside budget",
    )
    matches, offset = [], 0
    while offset <= len(expected) - len(captured):
        found = expected.find(captured, offset)
        if found < 0:
            break
        if found % 4 == 0:
            matches.append(found // 4)
            require(len(matches) <= 1, "ambiguous repeated word window")
        offset = found + 1
    require(len(matches) == 1, "captured words do not match expected window")
    return {
        "expected_start_frame": matches[0],
        "frames": len(captured) // 4,
        "expected_sha256": sha256(expected),
        "captured_sha256": sha256(captured),
        "exact_window_match": True,
        "scope": "one exact word window only; no freshness or complete-stream verdict",
    }


def match_active_words(expected_body, captured):
    """Exact authored onset/window; retain observed zero prefix as separate data.

    Does not accept or calibrate startup-frame geometry/extent. The independent
    body must start nonzero, so a missing first authored frame cannot disappear
    into an arbitrary onset shift.
    """
    require(
        expected_body
        and len(expected_body) % 4 == 0
        and captured
        and len(captured) % 4 == 0,
        "invalid active word extent",
    )
    require(expected_body[:4] != bytes(4), "authored onset must start nonzero")
    start = 0
    while start < len(captured) and captured[start : start + 4] == bytes(4):
        start += 4
    require(start < len(captured), "no authored onset captured")
    result = match_words(expected_body, captured[start:])
    require(
        result["expected_start_frame"] == 0, "first authored frame missing or shifted"
    )
    result["observed_leading_zero_frames"] = start // 4
    result["startup_extent_qualified"] = False
    result["scope"] = (
        "exact authored onset and captured active window; initial zero extent unqualified"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--samples", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--bclk", type=int, default=0)
    parser.add_argument("--ws", type=int, default=1)
    parser.add_argument("--data", type=int, default=2)
    parser.add_argument(
        "--expected", type=Path, help="Independent/authored expected stereo words"
    )
    args = parser.parse_args()
    try:
        raw, metadata = load_archive(args.capture, args.samples)
        pcm, report = decode(raw, bclk=args.bclk, ws=args.ws, data=args.data)
        if args.expected is not None:
            require(
                args.expected.stat().st_size <= MAX_BYTES,
                "expected words exceed budget",
            )
            report["comparison"] = match_words(args.expected.read_bytes(), pcm)
        require(
            not args.output.resolve().is_relative_to(args.capture.resolve()),
            "invalid output location",
        )
        args.output.mkdir()
        (args.output / "words.pcm").write_bytes(pcm)
        report.update(
            archive_sha256=sha256(args.capture.read_bytes()), metadata=metadata
        )
        (args.output / "words.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps({"frames": report["frames"], "scope": report["scope"]}))
        return 0
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
