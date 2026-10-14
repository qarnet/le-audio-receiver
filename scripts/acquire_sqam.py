#!/usr/bin/env python3
"""Acquire approved private EBU SQAM R&D input; never vendor scripts or installers.

Recordings stay external. Notices do not establish redistribution rights.
SPDX-License-Identifier: MIT
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import urllib.request
import zipfile

from lc3_reference import require

URL = "https://qc.ebu.io/testmaterial/523/1/download/"
EXPECTED = "7d6fcd0fc42354637291792534b61bf129612f221f8efef97b62e8942a8686aa"
TRACKS = (
    "10.flac",
    "27.flac",
    "35.flac",
    "40.flac",
    "50.flac",
    "53.flac",
    "60.flac",
    "69.flac",
    "70.flac",
)
NOTICE = """EBU Sound Quality Assessment Material (SQAM)
Copyright remains with EBU and original rights holders.
Source: https://tech.ebu.ch/publications/sqamcd
Published download condition: By downloading this file you agree not to use this
material for commercial purposes other than as a R&D tool.
Owner authorized private R&D acquisition/use on 2026-10-13.
No project MIT/Apache relicensing or repository redistribution grant is claimed.
Do not commit, publish or redistribute these recordings without verified rights.
"""


def acquire(output, approved):
    repository = Path(__file__).resolve().parents[1]
    require(approved, "explicit approved R&D use required")
    require(
        output.is_absolute() and not output.resolve().is_relative_to(repository),
        "SQAM acquisition output must be absolute and external",
    )
    output.mkdir(mode=0o700)
    (output / "NOTICE.txt").write_text(NOTICE)
    record = {
        "schema_version": 1,
        "url": URL,
        "expected_sha256": EXPECTED,
        "usage": "private R&D only; redistribution not established",
        "status": "incomplete",
    }
    try:
        digest, total, started = hashlib.sha256(), 0, time.monotonic()
        request = urllib.request.Request(
            URL, headers={"User-Agent": "LEAudioReceiver-RD-SQAM-Acquisition/1"}
        )
        with (
            urllib.request.urlopen(request, timeout=30) as response,
            (output / "sqam.zip").open("xb") as destination,
        ):
            require(response.geturl().startswith("https://"), "insecure SQAM redirect")
            record["resolved_url"] = response.geturl()
            while True:
                require(
                    time.monotonic() - started < 1800,
                    "SQAM download deadline exhausted",
                )
                chunk = response.read(262144)
                if not chunk:
                    break
                total += len(chunk)
                require(total <= 1_073_741_824, "SQAM archive exceeds budget")
                digest.update(chunk)
                destination.write(chunk)
        record.update(bytes=total, sha256=digest.hexdigest())
        require(digest.hexdigest() == EXPECTED, "SQAM archive identity mismatch")
        tracks = output / "tracks"
        tracks.mkdir(mode=0o700)
        (tracks / "NOTICE.txt").write_text(NOTICE)
        records = []
        with zipfile.ZipFile(output / "sqam.zip") as archive:
            names = archive.namelist()
            require(len(names) == len(set(names)), "duplicate SQAM archive member")
            for name in TRACKS:
                require(name in names, "missing prescribed SQAM track")
                entry = archive.getinfo(name)
                require(entry.file_size <= 134_217_728, "SQAM track exceeds budget")
                digest = hashlib.sha256()
                with (
                    archive.open(name) as source,
                    (tracks / name).open("xb") as destination,
                ):
                    while chunk := source.read(262144):
                        digest.update(chunk)
                        destination.write(chunk)
                records.append(
                    {
                        "track": name,
                        "bytes": entry.file_size,
                        "sha256": digest.hexdigest(),
                    }
                )
        record.update(status="complete", tracks=records)
    except BaseException as error:
        record.update(status="failed", error=str(error) or type(error).__name__)
        raise
    finally:
        (output / "acquisition.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--approved-rd-use", action="store_true")
    args = parser.parse_args()
    try:
        acquire(args.output, args.approved_rd_use)
        return 0
    except Exception as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
