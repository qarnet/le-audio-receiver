#!/usr/bin/env python3
"""Generate an exclusive external corpus using a pinned standard-user Windows oracle.

SPDX-License-Identifier: MIT
No downloads, installers, production decoder, remote admin actions or Git writes.
"""

import argparse
import base64
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

from lc3_reference import (
    CorpusError,
    PROFILES,
    TOOL_SHA256,
    NORMATIVE_CONTEXT,
    full_decode_container,
    parse_container,
    pcm_wav,
    require,
    sha256,
    validate_reference,
    validate_sources,
)


def quote(value):
    return "'" + value.replace("'", "''") + "'"


class Windows:
    def __init__(self, args, evidence):
        self.args, self.evidence = args, evidence
        self.options = [
            "-i",
            str(args.identity),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "ConnectTimeout=10",
            "-o",
            "KexAlgorithms=mlkem768x25519-sha256",
        ]
        self.work = None
        self.job_source = Path(__file__).resolve().parent / "windows/lc3_job.cs"
        self.job_sha256 = sha256(self.job_source.read_bytes())
        if args.host_key_alias:
            self.options.extend(["-o", "HostKeyAlias=" + args.host_key_alias])

    def remote(self, name, body):
        script = (
            "$ErrorActionPreference='Stop';$ProgressPreference='SilentlyContinue';"
            + body
        )
        # Windows' default cmd.exe SSH shell has an 8191-character command limit.
        # Transport the fixed-purpose body on stdin, not on its command line.
        bootstrap = "$s=[IO.StreamReader]::new([Console]::OpenStandardInput(),[Text.Encoding]::UTF8,$true,4096,$true);$c=$s.ReadToEnd();$s.Dispose();&([scriptblock]::Create($c))"
        stdin = script.encode("utf-8")
        if len(stdin) > 6000 and self.work is not None:
            # Larger bodies are staged privately to avoid Windows stdin/pipe
            # transport edge cases as well as cmd.exe's argument limit.
            staged = self.evidence / (name + ".ps1")
            staged.write_text(script, encoding="utf-8")
            remote_script = self.work + "\\" + name + ".ps1"
            self.transfer(
                name + "-script-upload", [str(staged)], self.endpoint(remote_script)
            )
            bootstrap = (
                "&([scriptblock]::Create([IO.File]::ReadAllText("
                + quote(remote_script)
                + ",[Text.Encoding]::UTF8)))"
            )
            stdin = None
        encoded = base64.b64encode(bootstrap.encode("utf-16le")).decode("ascii")
        command = [
            "ssh",
            *self.options,
            "-p",
            str(self.args.port),
            "-l",
            self.args.user,
            self.args.host,
            "powershell.exe -NoProfile -NonInteractive -EncodedCommand " + encoded,
        ]
        try:
            result = subprocess.run(
                command, input=stdin, capture_output=True, timeout=100
            )
        except subprocess.TimeoutExpired as error:
            (self.evidence / (name + ".stdout")).write_bytes(error.stdout or b"")
            (self.evidence / (name + ".stderr")).write_bytes(error.stderr or b"")
            (self.evidence / (name + ".command.json")).write_text(
                json.dumps(
                    {"argv": command, "script": script, "timed_out": True}, indent=2
                )
            )
            raise
        for suffix, value in (("stdout", result.stdout), ("stderr", result.stderr)):
            (self.evidence / (name + "." + suffix)).write_bytes(value)
        (self.evidence / (name + ".command.json")).write_text(
            json.dumps(
                {"argv": command, "script": script, "returncode": result.returncode},
                indent=2,
            )
        )
        require(
            result.returncode == 0,
            f"Windows operation failed: {name}; see private evidence",
        )
        return result.stdout.decode("utf-8-sig").strip()

    def transfer(self, name, sources, destination):
        command = [
            "scp",
            *self.options,
            "-P",
            str(self.args.port),
            *sources,
            destination,
        ]
        result = subprocess.run(command, capture_output=True, timeout=100)
        (self.evidence / (name + ".stdout")).write_bytes(result.stdout)
        (self.evidence / (name + ".stderr")).write_bytes(result.stderr)
        require(result.returncode == 0, f"SFTP failed: {name}")

    def endpoint(self, path):
        return f"{self.args.user}@{self.args.host}:" + path.replace("\\", "/")

    def setup(self):
        token = "corpus-" + uuid.uuid4().hex
        body = f"""
$admin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator);
if($admin){{throw 'Standard account required'}};
$exe={quote(self.args.remote_exe)};
if((Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash.ToLower() -ne '{TOOL_SHA256}'){{throw 'Reference executable pin mismatch'}};
$root=Join-Path $env:LOCALAPPDATA 'LEAudioValidation';$work=Join-Path $root '{token}';
if(Test-Path $work){{throw 'Remote workspace exists'}};
New-Item -ItemType Directory -Path (Join-Path $work 'inputs') | Out-Null;
[Console]::WriteLine((@{{work=$work;user=[Security.Principal.WindowsIdentity]::GetCurrent().Name;admin=$admin;tool_sha256='{TOOL_SHA256}'}} | ConvertTo-Json -Compress))
"""
        record = json.loads(self.remote("setup", body))
        require(
            record["admin"] is False and record["tool_sha256"] == TOOL_SHA256,
            "invalid Windows setup",
        )
        self.work = record["work"]
        self.transfer(
            "job-library-upload",
            [str(self.job_source)],
            self.endpoint(self.work + "/lc3_job.cs"),
        )
        return record

    def case(self, name, source_id, samples, profile_name):
        if self.work is None:
            raise CorpusError("Windows session not initialized")
        geometry = PROFILES[profile_name]
        body = f"""
$work={quote(self.work)};$exe={quote(self.args.remote_exe)};$name='{name}';
$admin=([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator);
if($admin -or (Get-FileHash -Algorithm SHA256 -LiteralPath $exe).Hash.ToLower() -ne '{TOOL_SHA256}'){{throw 'Execution identity changed'}};
$dir=Join-Path $work $name;if(Test-Path $dir){{throw 'Case exists'}};New-Item -ItemType Directory -Path $dir | Out-Null;
$input=Join-Path (Join-Path $work 'inputs') '{source_id}.wav';
$library=Join-Path $work 'lc3_job.cs';
if((Get-FileHash -Algorithm SHA256 -LiteralPath $library).Hash.ToLower() -ne '{self.job_sha256}'){{throw 'Job runner identity changed'}};
Add-Type -Path $library -WarningAction Stop;
function RunCodec([string]$label,[string]$arguments){{
 $result=[Lc3Job]::Run($exe,$arguments,$dir,30000);
 [IO.File]::WriteAllText((Join-Path $dir ($label+'.stdout')),$result.Stdout);[IO.File]::WriteAllText((Join-Path $dir ($label+'.stderr')),$result.Stderr);
 [IO.File]::WriteAllText((Join-Path $dir ($label+'.ownership.json')),(@{{timed_out=$result.TimedOut;unexpected_descendants=$result.UnexpectedDescendants;remaining_owned=$result.RemainingOwnedProcesses;exit_code=$result.ExitCode}} | ConvertTo-Json -Compress));
 if($result.TimedOut -or $result.UnexpectedDescendants -or $result.RemainingOwnedProcesses -ne 0 -or $result.ExitCode -ne 0 -or $result.Stderr.Length -ne 0){{throw ('Codec failed: '+$label)}};
}}
RunCodec 'encode' ('-E -q -frame_ms {geometry["frame_us"] / 1000:g} "'+$input+'" reference.bin 96000');
$data=[IO.File]::ReadAllBytes((Join-Path $dir 'reference.bin'));
if($data.Length -lt 18 -or [BitConverter]::ToUInt16($data,0) -ne 52252 -or [BitConverter]::ToUInt16($data,2) -ne 18){{throw 'Unexpected reference header'}};
$count=0;$offset=18;while($offset -lt $data.Length){{if($offset+2 -gt $data.Length){{throw 'Truncated length'}};$size=[BitConverter]::ToUInt16($data,$offset);$offset+=2;
 if($size -ne {geometry["octets"]} -or $offset+$size -gt $data.Length){{throw 'Invalid reference frame'}};$offset+=$size;$count++}};
if($count -ne [int][Math]::Ceiling({samples}/{geometry["samples"]})){{throw 'Frame count mismatch'}};
$normalized=[byte[]]$data.Clone();$extent=[uint32]($count*{geometry["samples"]});[Array]::Copy([BitConverter]::GetBytes($extent),0,$normalized,14,4);
[IO.File]::WriteAllBytes((Join-Path $dir 'full-decode.bin'),$normalized);
RunCodec 'decode-wrapper' '-D -q -dc 1 reference.bin pcm-wrapper.wav';
RunCodec 'decode-full' '-D -q -dc 0 full-decode.bin pcm-full.wav';
$files=@();foreach($file in @('reference.bin','full-decode.bin','pcm-wrapper.wav','pcm-full.wav')){{$hash=Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $dir $file);$files+=@{{name=$file;sha256=$hash.Hash.ToLower()}}}};
[Console]::WriteLine((@{{name=$name;admin=$admin;files=$files;input_sha256=(Get-FileHash -Algorithm SHA256 -LiteralPath $input).Hash.ToLower()}} | ConvertTo-Json -Depth 4 -Compress))
"""
        record = json.loads(self.remote(name, body))
        require(record["admin"] is False, "elevated reference case")
        directory = self.evidence / name
        directory.mkdir()
        self.transfer(
            name + "-download",
            [self.endpoint(self.work + "\\" + name + "/*")],
            str(directory) + "/",
        )
        for entry in record["files"]:
            require(
                sha256((directory / entry["name"]).read_bytes()) == entry["sha256"],
                "download hash mismatch",
            )
        return directory, record


def measure_delay(full, wrapper, source_samples, maximum):
    require(any(full), "silent calibration cannot identify delay")
    candidates = []
    for delay in range(maximum + 1):
        shifted = full[delay * 2 : delay * 2 + source_samples * 2]
        shifted += bytes(source_samples * 2 - len(shifted))
        if shifted == wrapper:
            candidates.append(delay)
    require(len(candidates) == 1, "reference delay/tail calibration not unique")
    return candidates[0]


def generate(args):
    index, resources = validate_sources(args.root)
    require(
        args.output.is_absolute()
        and not args.output.resolve().is_relative_to(
            Path(__file__).resolve().parents[1]
        ),
        "generation output must be absolute and outside repository",
    )
    require(
        not args.output.exists() and args.output.parent.is_dir(),
        "output must be new with an existing parent",
    )
    require(
        not args.output.resolve().is_relative_to(args.root.resolve()),
        "generation output must be external to corpus",
    )
    args.output.mkdir()
    evidence = args.output / "private-evidence"
    evidence.mkdir()
    public = args.output / "corpus"
    public.mkdir()
    # Source index and bytes are copied unchanged, then reference files are added.
    shutil.copytree(args.root / "source", public / "source")
    shutil.copyfile(args.root / "source-index.json", public / "source-index.json")
    client = Windows(args, evidence)
    setup = client.setup()
    inputs = evidence / "inputs"
    inputs.mkdir()
    selected = [r for r in resources.values() if r["reference_encode"]]
    require(
        all(re.fullmatch(r"[a-z][a-z0-9_.-]{1,100}", r["id"]) for r in selected),
        "unsafe resource ID",
    )
    for item in selected:
        shutil.copyfile(args.root / item["path"], inputs / (item["id"] + ".wav"))
    client.transfer(
        "inputs-upload",
        [str(inputs / (r["id"] + ".wav")) for r in selected],
        client.endpoint(setup["work"] + "/inputs/"),
    )
    # Guarded impulse calibrates oracle-only wrapper shift before any acceptance.
    calibration = "syn.impulse_480samples_at"
    require(calibration in resources, "missing guarded calibration input")
    selected.sort(key=lambda r: (r["id"] != calibration, r["id"]))
    cases, delays = [], {}
    for profile_name, geometry in PROFILES.items():
        for item in selected:
            identity = item["id"]
            directories, records = [], []
            for repeat in range(2):
                directory, record = client.case(
                    f"{profile_name}-{identity}-r{repeat}",
                    identity,
                    item["samples"],
                    profile_name,
                )
                require(
                    record["input_sha256"]
                    == sha256((args.root / item["path"]).read_bytes()),
                    "remote source hash mismatch",
                )
                directories.append(directory)
                records.append(record)
            for filename in (
                "reference.bin",
                "full-decode.bin",
                "pcm-wrapper.wav",
                "pcm-full.wav",
            ):
                require(
                    (directories[0] / filename).read_bytes()
                    == (directories[1] / filename).read_bytes(),
                    "reference repeatability failure",
                )
            native = directories[0]
            container = (native / "reference.bin").read_bytes()
            frames = parse_container(container, profile_name, item["samples"])
            require(
                (native / "full-decode.bin").read_bytes()
                == full_decode_container(container, profile_name, item["samples"]),
                "remote normalization mismatch",
            )
            full = pcm_wav((native / "pcm-full.wav").read_bytes())
            wrapper = pcm_wav((native / "pcm-wrapper.wav").read_bytes())
            if identity == calibration:
                delays[profile_name] = measure_delay(
                    full["pcm"], wrapper["pcm"], item["samples"], geometry["samples"]
                )
            case_dir = public / "reference" / profile_name / identity
            case_dir.mkdir(parents=True)
            files = {
                "container": "reference.bin",
                "full_decode_container": "full-decode.bin",
                "pcm_wrapper": "pcm-wrapper.wav",
                "pcm_full": "pcm-full.wav",
            }
            case = {
                "source_id": identity,
                "profile": profile_name,
                "sample_rate_hz": 48000,
                "samples_per_frame": geometry["samples"],
                "octets_per_frame": geometry["octets"],
                "source_samples": item["samples"],
                "source_wav_sha256": sha256((args.root / item["path"]).read_bytes()),
                "source_pcm_sha256": item["pcm_sha256"],
                "normalization": "header_signal_length_only_to_full_frame_extent",
                "wrapper_policy": "dc1_fixed_delay_then_source_length_with_zero_completion",
                "state": "cold_start_then_continuous_per_channel",
                "repeatability": "two_native_runs_byte_identical",
                "frame_count": len(frames),
                "frame_sha256": [sha256(f) for f in frames],
                "delay_samples": delays[profile_name],
                "padding_samples": len(frames) * geometry["samples"] - item["samples"],
                "license_spdx": item["license_spdx"],
                "license_notice": item["license_notice"],
                "commands": [
                    [
                        "LC3.exe",
                        "-E",
                        "-q",
                        "-frame_ms",
                        str(geometry["frame_us"] / 1000),
                        item["path"],
                        "reference.bin",
                        "96000",
                    ],
                    [
                        "LC3.exe",
                        "-D",
                        "-q",
                        "-dc",
                        "1",
                        "reference.bin",
                        "pcm-wrapper.wav",
                    ],
                    [
                        "LC3.exe",
                        "-D",
                        "-q",
                        "-dc",
                        "0",
                        "full-decode.bin",
                        "pcm-full.wav",
                    ],
                ],
            }
            for kind, filename in files.items():
                shutil.copyfile(native / filename, case_dir / filename)
                case[kind] = {
                    "path": (case_dir / filename).relative_to(public).as_posix(),
                    "sha256": sha256((case_dir / filename).read_bytes()),
                }
            (case_dir / "frames.lc3").write_bytes(b"".join(frames))
            case["frames"] = {
                "path": (case_dir / "frames.lc3").relative_to(public).as_posix(),
                "sha256": sha256(b"".join(frames)),
            }
            cases.append(case)
            print(f"verified {profile_name} {identity}", flush=True)
    manifest = {
        "schema_version": 1,
        "normative_context": NORMATIVE_CONTEXT,
        "generator_sha256": sha256(Path(__file__).read_bytes()),
        "job_runner_sha256": client.job_sha256,
        "process_ownership": "suspended_start_kill_on_close_job_with_bounded_drain",
        "profiles": PROFILES,
        "tool": {
            "package": "v1.0.8",
            "executable": "V1.6.1B (2021-06-17)",
            "sha256": TOOL_SHA256,
            "platform": "native Windows I386 under standard SSH account",
        },
        "source_index_sha256": sha256((public / "source-index.json").read_bytes()),
        "scope": "custom independent regression, not full conformance",
        "calibration_source_id": calibration,
        "delay_samples": delays,
        "cases": sorted(cases, key=lambda c: (c["profile"], c["source_id"])),
    }
    (public / "reference-index.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )
    validate_reference(public, resources)
    client.remote(
        "final-state",
        "[Console]::WriteLine(@(Get-Process LC3 -ErrorAction SilentlyContinue).Count)",
    )
    (args.output / "complete.json").write_text(
        json.dumps(
            {
                "status": "verified",
                "cases": len(cases),
                "native_runs": len(cases) * 2,
                "source_index_sha256": manifest["source_index_sha256"],
                "reference_index_sha256": sha256(
                    (public / "reference-index.json").read_bytes()
                ),
                "delay_samples": delays,
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Complete verified corpus: {public}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument(
        "--host-key-alias",
        help="existing approved known_hosts identity when laptop address changes",
    )
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--user", required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--remote-exe", required=True)
    args = parser.parse_args()
    try:
        require(
            args.host_key_alias is None
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.host_key_alias),
            "unsafe host-key alias",
        )
        require(
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.host)
            and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.user),
            "unsafe SSH endpoint",
        )
        require(
            1 <= args.port <= 65535 and args.identity.is_file(), "invalid SSH access"
        )
        require(
            re.fullmatch(r"[A-Za-z]:\\[^\r\n\"]+\.exe", args.remote_exe),
            "invalid external Windows executable path",
        )
        generate(args)
        return 0
    except (CorpusError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(
            f"generation failed; no complete receipt published: {error}",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    sys.exit(main())
