#!/usr/bin/env python3
"""Prepare new private SQAM reference material using bounded native Windows tools.

Portable pinned SoX dependency only, no installer/admin/vendor-script execution.
Existing frozen corpus stays untouched. Recordings and vendor tools stay external.
SPDX-License-Identifier: MIT
"""

import argparse
import json
from pathlib import Path
import urllib.request
import zipfile

from acquire_sqam import EXPECTED as SQAM_ARCHIVE_SHA256, NOTICE as SQAM_NOTICE
from generate_lc3_reference import Windows, quote
from lc3_reference import (
    PROFILES,
    json_file,
    pcm_wav,
    require,
    sha256,
    parse_container,
    full_decode_container,
)

SOX_URL = "https://sourceforge.net/projects/sox/files/sox/14.4.2/sox-14.4.2-win32.zip"
SOX_SHA256 = "8072cc147cf1a3b3713b8b97d6844bb9389e211ab9e1101e432193fad6ae6662"
ITEMS = (
    ("ABBA", 7, 8, "69.flac"),
    ("Castanets", 0, 8, "27.flac"),
    ("Eddie_Rabbitt", 0, 8, "70.flac"),
    ("Female_Speech_German", 0, 8, "53.flac"),
    ("Glockenspiel", 0, 10, "35.flac"),
    ("Piano_Schubert", 0, 8, "60.flac"),
    ("Violoncello", 0, 10, "10.flac"),
    ("Harpsichord", 39, 9, "40.flac"),
    ("Male_Speech_English", 0, 8, "50.flac"),
)


def acquire_sox(output):
    output.mkdir(mode=0o700)
    (output / "NOTICE.txt").write_text(
        "Portable SoX 14.4.2, GPL/LGPL rights retained in original package.\n"
        "Hash/URL selected by pinned Bluetooth v1.0.8 preparation procedure.\n"
        "Private reference dependency; no installer or system/PATH changes.\n"
    )
    with urllib.request.urlopen(SOX_URL, timeout=30) as response:
        data = response.read(32_000_001)
    require(
        len(data) <= 32_000_000 and sha256(data) == SOX_SHA256,
        "SoX archive identity mismatch",
    )
    (output / "sox.zip").write_bytes(data)
    records = []
    with zipfile.ZipFile(output / "sox.zip") as archive:
        require(
            len(archive.namelist()) == len(set(archive.namelist())),
            "duplicate SoX archive member",
        )
        for entry in archive.infolist():
            relative = Path(entry.filename)
            require(
                not relative.is_absolute()
                and ".." not in relative.parts
                and "\\" not in entry.filename,
                "unsafe SoX archive path",
            )
            require(entry.file_size <= 16_000_000, "SoX member exceeds budget")
            path = output / relative
            if entry.is_dir():
                path.mkdir(parents=True, exist_ok=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            value = archive.read(entry)
            with path.open("xb") as file:
                file.write(value)
            records.append({"name": entry.filename, "sha256": sha256(value)})
    exe = output / "sox-14.4.2/sox.exe"
    require(exe.is_file(), "missing pinned portable SoX executable")
    record = {
        "archive_sha256": SOX_SHA256,
        "executable_sha256": sha256(exe.read_bytes()),
        "files": records,
    }
    (output / "tools.json").write_text(json.dumps(record, indent=2) + "\n")
    return exe, record


def prepare(args):
    repository = Path(__file__).resolve().parents[1]
    require(
        args.output.is_absolute()
        and not args.output.resolve().is_relative_to(repository),
        "SQAM material output must be absolute and external",
    )
    acquisition = json_file(args.sqam / "acquisition.json")
    require(
        acquisition["status"] == "complete"
        and acquisition["sha256"] == SQAM_ARCHIVE_SHA256,
        "prescribed SQAM acquisition identity mismatch",
    )
    pinned = {row["track"]: row["sha256"] for row in acquisition["tracks"]}
    for _, _, _, name in ITEMS:
        require(
            sha256((args.sqam / "tracks" / name).read_bytes()) == pinned[name],
            "SQAM track drift",
        )
    args.output.mkdir(mode=0o700)
    (args.output / "NOTICE.txt").write_text(SQAM_NOTICE)
    evidence = args.output / "private-evidence"
    evidence.mkdir(mode=0o700)
    material = args.output / "material"
    material.mkdir(mode=0o700)
    (material / "NOTICE.txt").write_text(SQAM_NOTICE)
    sox, tool = acquire_sox(evidence / "sox")
    windows = Windows(args, evidence)
    setup = windows.setup()
    work = setup["work"]
    windows.remote(
        "directories",
        f"$work={quote(work)};foreach($name in @('tools','tracks','prepared')){{New-Item -ItemType Directory -Path (Join-Path $work $name) | Out-Null}}",
    )
    files = sorted(path for path in sox.parent.iterdir() if path.is_file())
    windows.transfer(
        "sox-upload", [str(path) for path in files], windows.endpoint(work + "/tools/")
    )
    windows.transfer(
        "tracks-upload",
        [str(args.sqam / "tracks" / name) for _, _, _, name in ITEMS],
        windows.endpoint(work + "/tracks/"),
    )
    pins = {"tools/" + path.name: sha256(path.read_bytes()) for path in files}
    pins.update({"tracks/" + name: pinned[name] for _, _, _, name in ITEMS})
    checks = "".join(
        f"if((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $work {quote(name)})).Hash.ToLower() -ne '{digest}'){{throw 'Dependency identity changed'}};"
        for name, digest in pins.items()
    )
    sources, cases = [], []
    record = {
        "status": "in_progress",
        "setup": setup,
        "sox": tool,
        "sqam_archive_sha256": SQAM_ARCHIVE_SHA256,
        "sources": sources,
        "cases": cases,
        "conformance_acceptance": False,
    }
    record_path = args.output / "preparation.json"

    def checkpoint():
        record_path.write_text(json.dumps(record, indent=2) + "\n")

    checkpoint()
    for name, start, duration, track in ITEMS:
        identity = "sqam." + name.lower()
        body = f"""
$work={quote(work)};{checks}
$library=Join-Path $work 'lc3_job.cs';
if((Get-FileHash -Algorithm SHA256 -LiteralPath $library).Hash.ToLower() -ne '{windows.job_sha256}'){{throw 'Job runner identity changed'}};
Add-Type -Path $library -WarningAction Stop;
$exe=Join-Path $work 'tools/sox.exe';$dir=Join-Path $work 'prepared';
function RunSox([string]$label,[string]$arguments){{
 $result=[Lc3Job]::Run($exe,$arguments,$dir,30000);
 [IO.File]::WriteAllText((Join-Path $dir ($label+'.stdout')),$result.Stdout);
 [IO.File]::WriteAllText((Join-Path $dir ($label+'.stderr')),$result.Stderr);
 [IO.File]::WriteAllText((Join-Path $dir ($label+'.ownership.json')),(@{{arguments=$arguments;timed_out=$result.TimedOut;unexpected_descendants=$result.UnexpectedDescendants;remaining_owned=$result.RemainingOwnedProcesses;exit_code=$result.ExitCode}} | ConvertTo-Json -Compress));
 if($result.TimedOut -or $result.UnexpectedDescendants -or $result.RemainingOwnedProcesses -ne 0 -or $result.ExitCode -ne 0 -or $result.Stderr.Length -ne 0){{throw ('SoX failed: '+$label)}};
}}
RunSox '{identity}-trim' '-R "../tracks/{track}" {identity}.trim.wav trim {start} {duration} remix -';
RunSox '{identity}-fade' '-R {identity}.trim.wav {identity}.fade.wav fade 0.5 {duration} 0.7';
RunSox '{identity}-rate' '-R {identity}.fade.wav {identity}.48.wav rate -vs 48000';
RunSox '{identity}-lowpass' '-R {identity}.48.wav {identity}.40.wav rate -vs 40000';
RunSox '{identity}-final' '-R {identity}.40.wav ../inputs/{identity}.wav rate -vs 48000';
[Console]::WriteLine((Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $work 'inputs/{identity}.wav')).Hash.ToLower());
"""
        digest = windows.remote(identity + "-prepare", body)
        source = material / (identity + ".wav")
        windows.transfer(
            identity + "-source-download",
            [windows.endpoint(work + "/inputs/" + source.name)],
            str(source),
        )
        require(sha256(source.read_bytes()) == digest, "prepared source download drift")
        wav = pcm_wav(source.read_bytes())
        require(
            wav["channels"] == 1,
            "prepared source geometry mismatch",
        )
        samples = len(wav["pcm"]) // 2
        require(samples == duration * 48000, "prepared source extent mismatch")
        sources.append(
            {
                "id": identity,
                "track": track,
                "track_sha256": pinned[track],
                "sha256": digest,
                "samples": samples,
                "path": source.name,
            }
        )
        checkpoint()
        for profile in PROFILES:
            repeats = []
            frames = []
            for repeat in range(2):
                directory, native = windows.case(
                    f"{profile}-{identity}-r{repeat}", identity, samples, profile
                )
                require(native["input_sha256"] == digest, "reference input drift")
                container = (directory / "reference.bin").read_bytes()
                frames = parse_container(container, profile, samples)
                require(
                    (directory / "full-decode.bin").read_bytes()
                    == full_decode_container(container, profile, samples),
                    "reference normalization drift",
                )
                pcm = pcm_wav((directory / "pcm-full.wav").read_bytes())
                require(
                    len(pcm["pcm"]) == len(frames) * PROFILES[profile]["samples"] * 2,
                    "full reference extent mismatch",
                )
                repeats.append(directory)
            for filename in (
                "reference.bin",
                "full-decode.bin",
                "pcm-wrapper.wav",
                "pcm-full.wav",
            ):
                require(
                    (repeats[0] / filename).read_bytes()
                    == (repeats[1] / filename).read_bytes(),
                    "native reference repeatability failure",
                )
            cases.append(
                {
                    "source_id": identity,
                    "profile": profile,
                    "frame_count": len(frames),
                    "frame_sha256": [sha256(frame) for frame in frames],
                    "repeatability": "two_native_runs_byte_identical",
                    "directory": str(repeats[0].relative_to(args.output)),
                }
            )
            checkpoint()
    windows.transfer(
        "preparation-logs-download",
        [windows.endpoint(work + "/prepared/*")],
        str(evidence) + "/",
    )
    record["status"] = "complete"
    checkpoint()
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sqam", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--user", default="lc3-test")
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--host-key-alias")
    parser.add_argument("--remote-exe", required=True)
    args = parser.parse_args()
    prepare(args)


if __name__ == "__main__":
    main()
