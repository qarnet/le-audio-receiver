#!/usr/bin/env python3
"""Read-only corpus verification and strict pinned LC3 reference extraction.

SPDX-License-Identifier: MIT
No production decoder, vendor execution, network access or expectation regeneration.
"""

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import sys
import tempfile

TOOL_SHA256 = "a393dba8c0ebff212d1ccfefbbbe20898f49428572600b2af050efce81c6df24"
NORMATIVE_CONTEXT = {
    "scope": "custom regression context, not conformance applicability or execution",
    "codec": "Bluetooth LC3, not LC3plus",
    "baseline_specification": "LC3 1.0",
    "mandatory_errata_named_by_adoption_page": [16703, 23224],
    "later_adopted_specification": "LC3 1.0.1",
    "current_linked_test_suite": "LC3.TS.p5",
    "current_linked_ics": "LC3.ICS.p1",
    "current_linked_tcrl": "pkg104; exact LC3 applicability remains PB-050 scope",
    "selected_package_historical_test_suite": "LC3.TS.p01",
    "selected_package": "v1.0.8, not latest listing on LC3 1.0.1 page",
}
PROFILES = {
    "10ms": {"frame_us": 10000, "samples": 480, "octets": 120},
    "7p5ms": {"frame_us": 7500, "samples": 360, "octets": 90},
}


class CorpusError(ValueError):
    """Input cannot be accepted as a complete sealed corpus artifact."""


def require(condition, message):
    if not condition:
        raise CorpusError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def integer(value, name, minimum=1, maximum=2**32 - 1):
    require(type(value) is int and minimum <= value <= maximum, f"invalid {name}")
    return value


def profile(name):
    require(name in PROFILES, "unsupported codec profile")
    return PROFILES[name]


def member(root, relative):
    require(isinstance(relative, str), "resource path must be text")
    path = PurePosixPath(relative)
    require(
        relative
        and not path.is_absolute()
        and str(path) == relative
        and all(p not in (".", "..") for p in path.parts)
        and "\\" not in relative
        and ":" not in relative,
        "unsafe resource path",
    )
    candidate = root.joinpath(*path.parts)
    require(not candidate.is_symlink(), "symlink resource rejected")
    require(
        candidate.resolve().is_relative_to(root.resolve()), "resource escapes corpus"
    )
    require(candidate.is_file(), f"missing resource: {relative}")
    return candidate


def unique_fields(items):
    """Reject ambiguous evidence before JSON decoding can discard an earlier field."""
    result = {}
    for key, value in items:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def json_file(path):
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields
        )
    except (ValueError, UnicodeError) as error:
        raise CorpusError(f"invalid JSON: {path.name}: {error}") from error
    require(isinstance(value, dict), "manifest must be object")
    return value


def pcm_wav(data):
    """Accept complete canonical S16 RIFF PCM, not a truncated WAV prefix."""
    require(
        len(data) >= 44 and data[:4] == b"RIFF" and data[8:12] == b"WAVE", "invalid WAV"
    )
    require(struct.unpack_from("<I", data, 4)[0] + 8 == len(data), "WAV size mismatch")
    offset, chunks = 12, {}
    while offset < len(data):
        require(offset + 8 <= len(data), "truncated WAV chunk")
        tag, size = struct.unpack_from("<4sI", data, offset)
        offset += 8
        require(offset + size <= len(data), "truncated WAV payload")
        require(tag not in chunks, "duplicate WAV chunk")
        chunks[tag] = data[offset : offset + size]
        offset += size + (size & 1)
    require(
        offset == len(data) and b"fmt " in chunks and b"data" in chunks,
        "incomplete WAV",
    )
    require(len(chunks[b"fmt "]) == 16, "unsupported WAV format extension")
    kind, channels, rate, byte_rate, align, bits = struct.unpack(
        "<HHIIHH", chunks[b"fmt "]
    )
    require(
        kind == 1 and bits == 16 and channels in (1, 2) and rate == 48000,
        "unsupported PCM shape",
    )
    pcm = chunks[b"data"]
    require(
        align == channels * 2 and byte_rate == rate * align and len(pcm) % align == 0,
        "invalid PCM sizes",
    )
    require(pcm, "empty PCM")
    return {"channels": channels, "samples": len(pcm) // align, "pcm": pcm}


def parse_container(data, profile_name, source_samples, expected_sha256=None):
    """Parse only the exact 18-byte v1.0.8 mono/48kHz test-container contract."""
    geometry = profile(profile_name)
    integer(source_samples, "source sample count", maximum=4_800_000)
    require(len(data) >= 18, "truncated reference header")
    require(
        expected_sha256 is None or sha256(data) == expected_sha256,
        "container hash mismatch",
    )
    fields = struct.unpack_from("<9H", data)
    require(
        fields[:7] == (0xCC1C, 18, 480, 960, 1, geometry["frame_us"] // 10, 0),
        "unsupported reference header/geometry",
    )
    declared_samples = fields[7] | fields[8] << 16
    require(declared_samples == source_samples, "container source length mismatch")
    count = (source_samples + geometry["samples"] - 1) // geometry["samples"]
    frames, offset = [], 18
    while offset < len(data):
        require(offset + 2 <= len(data), "truncated reference frame length")
        size = struct.unpack_from("<H", data, offset)[0]
        offset += 2
        require(size == geometry["octets"], "inconsistent reference frame length")
        require(offset + size <= len(data), "truncated reference frame")
        frames.append(data[offset : offset + size])
        offset += size
        require(len(frames) <= count, "extra reference frames")
    require(len(frames) == count, "reference frame count mismatch")
    return frames


def full_decode_container(original, profile_name, source_samples):
    frames = parse_container(original, profile_name, source_samples)
    extent = len(frames) * profile(profile_name)["samples"]
    result = bytearray(original)
    struct.pack_into("<HH", result, 14, extent & 0xFFFF, extent >> 16)
    return bytes(result)


def validate_sources(root):
    require(
        not any(
            p.suffix.lower() in (".exe", ".dll") for p in root.rglob("*") if p.is_file()
        ),
        "vendor binary inside corpus",
    )
    index = json_file(root / "source-index.json")
    require(
        type(index.get("schema_version")) is int and index["schema_version"] == 1,
        "unsupported source index",
    )
    files = index.get("files")
    resources = index.get("resources")
    require(
        isinstance(files, list) and files and isinstance(resources, list) and resources,
        "missing source inventory",
    )
    intents = index.get("test_intents")
    if not isinstance(intents, dict) or not intents:
        raise CorpusError("missing test intent definitions")
    for name, definition in intents.items():
        require(
            isinstance(name, str) and isinstance(definition, dict),
            "invalid intent definition",
        )
        for field in ("assertions", "limits"):
            values = definition.get(field)
            require(
                isinstance(values, list)
                and values
                and all(isinstance(v, str) and v for v in values),
                "invalid intent assertions/limits",
            )
    routes = index.get("routing")
    require(isinstance(routes, list), "missing routing inventory")
    seen, resources_by_id = set(), {}
    for entry in files:
        require(isinstance(entry, dict), "invalid source file record")
        name = entry.get("path")
        require(
            isinstance(name, str) and name not in seen, "duplicate/invalid source file"
        )
        seen.add(name)
        require(
            name.startswith("source/") and not name.lower().endswith((".exe", ".dll")),
            "vendor binary rejected",
        )
        require(
            sha256(member(root, name).read_bytes()) == entry.get("sha256"),
            f"source hash mismatch: {name}",
        )
    actual = {
        p.relative_to(root).as_posix()
        for p in (root / "source").rglob("*")
        if p.is_file()
    }
    require(actual == seen, "unindexed or missing source files")
    for resource in resources:
        require(isinstance(resource, dict), "invalid resource record")
        integer(resource.get("samples"), "resource sample count", maximum=4_800_000)
        integer(resource.get("channels"), "resource channel count", maximum=2)
        identity = resource.get("id")
        require(
            isinstance(identity, str) and identity and identity not in resources_by_id,
            "duplicate/invalid resource ID",
        )
        require(
            resource.get("license_spdx") in ("CC0-1.0", "CC-BY-4.0"),
            "unsupported source rights",
        )
        require(
            resource.get("intended_uses") and resource.get("limits"),
            "missing resource purpose/limits",
        )
        require(resource.get("path") in seen, "unsealed stimulus")
        require(resource.get("license_notice") in seen, "unsealed license notice")
        require(
            isinstance(resource.get("intended_uses"), list)
            and all(use in intents for use in resource["intended_uses"]),
            "unknown test intent",
        )
        decoded = pcm_wav(member(root, resource["path"]).read_bytes())
        require(
            decoded["samples"] == resource.get("samples")
            and decoded["channels"] == resource.get("channels"),
            "source geometry mismatch",
        )
        require(
            sha256(decoded["pcm"]) == resource.get("pcm_sha256"),
            "source PCM hash mismatch",
        )
        require(
            resource.get("reference_encode") is (decoded["channels"] == 1),
            "invalid mono reference admission",
        )
        resources_by_id[identity] = resource
    route_ids = set()
    for route in routes:
        require(isinstance(route, dict), "invalid routing record")
        identity = route.get("id")
        require(
            isinstance(identity, str) and identity and identity not in route_ids,
            "duplicate/invalid route ID",
        )
        route_ids.add(identity)
        require(
            isinstance(route.get("uses"), list)
            and route["uses"]
            and all(use in intents for use in route["uses"]),
            "unknown route intent",
        )
        pair = [resources_by_id.get(route.get(key)) for key in ("left", "right")]
        if pair[0] is None or pair[1] is None:
            raise CorpusError("unknown routing resource")
        require(
            pair[0]["channels"] == pair[1]["channels"] == 1,
            "invalid routing resource",
        )
        require(
            pair[0]["samples"] == pair[1]["samples"], "unequal stereo source lengths"
        )
    return index, resources_by_id


def validate_reference(root, resources):
    manifest = json_file(root / "reference-index.json")
    require(
        manifest.get("normative_context") == NORMATIVE_CONTEXT,
        "missing or inconsistent normative context",
    )
    require(isinstance(manifest.get("tool"), dict), "invalid reference tool record")
    cases = manifest.get("cases")
    require(isinstance(cases, list) and cases, "invalid reference case inventory")
    require(
        type(manifest.get("schema_version")) is int
        and manifest["schema_version"] == 1
        and manifest.get("tool", {}).get("sha256") == TOOL_SHA256,
        "unapproved reference identity",
    )
    require(
        manifest.get("source_index_sha256")
        == sha256((root / "source-index.json").read_bytes()),
        "reference/source provenance mismatch",
    )
    expected = {
        (name, p)
        for name, item in resources.items()
        if item["reference_encode"]
        for p in PROFILES
    }
    require(
        manifest.get("profiles") == PROFILES,
        "declared codec profiles differ from pinned contract",
    )
    require(
        manifest.get("calibration_source_id") == "syn.impulse_480samples_at",
        "missing guarded calibration identity",
    )
    delays = manifest.get("delay_samples")
    require(
        isinstance(delays, dict) and set(delays) == set(PROFILES),
        "invalid delay profile inventory",
    )
    for name, geometry in PROFILES.items():
        integer(
            delays[name], "calibrated delay", minimum=0, maximum=geometry["samples"]
        )
    observed, sealed = set(), set()
    for case in cases:
        require(isinstance(case, dict), "invalid reference case record")
        for field in (
            "sample_rate_hz",
            "samples_per_frame",
            "octets_per_frame",
            "source_samples",
            "frame_count",
        ):
            integer(case.get(field), field)
        integer(case.get("padding_samples"), "padding_samples", minimum=0)
        key = (case.get("source_id"), case.get("profile"))
        require(
            key in expected and key not in observed,
            "unexpected/duplicate reference case",
        )
        observed.add(key)
        source = resources[key[0]]
        geometry = profile(key[1])
        require(
            case.get("sample_rate_hz") == 48000
            and case.get("samples_per_frame") == geometry["samples"]
            and case.get("octets_per_frame") == geometry["octets"],
            "declared codec shape mismatch",
        )
        require(
            case.get("source_samples") == source["samples"]
            and case.get("source_pcm_sha256") == source["pcm_sha256"]
            and case.get("source_wav_sha256")
            == sha256(member(root, source["path"]).read_bytes()),
            "case source identity mismatch",
        )
        require(
            case.get("normalization")
            == "header_signal_length_only_to_full_frame_extent"
            and case.get("wrapper_policy")
            == "dc1_fixed_delay_then_source_length_with_zero_completion",
            "undeclared decoder boundary policy",
        )
        require(
            case.get("license_spdx") == source["license_spdx"]
            and case.get("license_notice") == source["license_notice"],
            "reference/source rights mismatch",
        )
        require(
            case.get("state") == "cold_start_then_continuous_per_channel",
            "invalid state policy",
        )
        require(
            case.get("repeatability") == "two_native_runs_byte_identical",
            "unverified repeatability",
        )
        blobs = {}
        for kind in (
            "container",
            "frames",
            "full_decode_container",
            "pcm_full",
            "pcm_wrapper",
        ):
            entry = case.get(kind, {})
            path = entry.get("path")
            require(
                path not in sealed
                and isinstance(path, str)
                and path.startswith("reference/"),
                "invalid/duplicate reference artifact",
            )
            sealed.add(path)
            blobs[kind] = member(root, path).read_bytes()
            require(
                sha256(blobs[kind]) == entry.get("sha256"),
                "reference artifact hash mismatch",
            )
        frames = parse_container(blobs["container"], key[1], source["samples"])
        require(blobs["frames"] == b"".join(frames), "raw frame extraction mismatch")
        require(case.get("frame_count") == len(frames), "declared frame count mismatch")
        require(
            case.get("frame_sha256") == [sha256(f) for f in frames],
            "frame hash/order mismatch",
        )
        require(
            blobs["full_decode_container"]
            == full_decode_container(blobs["container"], key[1], source["samples"]),
            "normalized decoding container mismatch",
        )
        full, wrapper = pcm_wav(blobs["pcm_full"]), pcm_wav(blobs["pcm_wrapper"])
        require(
            full["channels"] == wrapper["channels"] == 1
            and full["samples"] == len(frames) * geometry["samples"]
            and wrapper["samples"] == source["samples"],
            "decoded PCM extent mismatch",
        )
        delay = integer(
            case.get("delay_samples"),
            "decoder delay",
            minimum=0,
            maximum=geometry["samples"],
        )
        require(delay == delays[key[1]], "case differs from fixed calibrated delay")
        # Fixed documented shift and zero completion, never fitted alignment.
        shifted = full["pcm"][delay * 2 : delay * 2 + source["samples"] * 2]
        shifted += bytes(source["samples"] * 2 - len(shifted))
        require(
            shifted == wrapper["pcm"], "wrapper/full PCM delay-tail policy mismatch"
        )
        require(
            case.get("padding_samples") == full["samples"] - source["samples"],
            "padding policy mismatch",
        )
    require(observed == expected, "incomplete reference matrix")
    actual = {
        p.relative_to(root).as_posix()
        for p in (root / "reference").rglob("*")
        if p.is_file()
    }
    require(actual == sealed, "unindexed or missing reference artifacts")
    return manifest


def publish_directory(temporary, destination):
    """Atomic no-replace publication, including existing empty directories."""
    if sys.platform.startswith("linux"):
        libc = ctypes.CDLL(None, use_errno=True)
        require(hasattr(libc, "renameat2"), "atomic no-replace publication unavailable")
        rename = libc.renameat2
        rename.argtypes = [
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_char_p,
            ctypes.c_uint,
        ]
        rename.restype = ctypes.c_int
        if rename(-100, os.fsencode(temporary), -100, os.fsencode(destination), 1):
            number = ctypes.get_errno()
            raise OSError(number, os.strerror(number))
    elif os.name == "nt":
        os.rename(temporary, destination)
    else:
        raise CorpusError("atomic no-replace publication unsupported on this platform")


def layout(args):
    index, resources = validate_sources(args.root)
    reference = validate_reference(args.root, resources)
    routes = [r for r in index["routing"] if r["id"] == args.route]
    require(len(routes) == 1, "unknown stereo route")
    route, geometry = routes[0], profile(args.profile)
    cases = {(c["source_id"], c["profile"]): c for c in reference["cases"]}
    left, right = (
        cases[(route["left"], args.profile)],
        cases[(route["right"], args.profile)],
    )
    require(left["frame_count"] == right["frame_count"], "unequal channel frame counts")
    lraw = member(args.root, left["frames"]["path"]).read_bytes()
    rraw = member(args.root, right["frames"]["path"]).read_bytes()
    n = geometry["octets"]
    mode_b = b"".join(lraw[i : i + n] + rraw[i : i + n] for i in range(0, len(lraw), n))
    lpcm = pcm_wav(member(args.root, left["pcm_full"]["path"]).read_bytes())["pcm"]
    rpcm = pcm_wav(member(args.root, right["pcm_full"]["path"]).read_bytes())["pcm"]
    require(len(lpcm) == len(rpcm), "unequal decoded channel extents")
    stereo = b"".join(lpcm[i : i + 2] + rpcm[i : i + 2] for i in range(0, len(lpcm), 2))
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF",
        36 + len(stereo),
        b"WAVE",
        b"fmt ",
        16,
        1,
        2,
        48000,
        192000,
        4,
        16,
        b"data",
        len(stereo),
    )
    require(
        not args.output.exists() and args.output.parent.is_dir(),
        "layout output must be new",
    )
    require(
        not args.output.resolve().is_relative_to(args.root.resolve()),
        "layout output must be outside frozen corpus",
    )
    temporary = Path(tempfile.mkdtemp(prefix=".lc3-layout-", dir=args.output.parent))
    try:
        artifacts = {
            "modea-left.lc3": lraw,
            "modea-right.lc3": rraw,
            "modeb.lr.lc3": mode_b,
            "pcm-full-stereo.wav": header + stereo,
        }
        for name, data in artifacts.items():
            (temporary / name).write_bytes(data)
        metadata = {
            "schema_version": 1,
            "route": args.route,
            "profile": args.profile,
            "left_source": route["left"],
            "right_source": route["right"],
            "reference_index_sha256": sha256(
                (args.root / "reference-index.json").read_bytes()
            ),
            "frame_count": left["frame_count"],
            "modea_octets_per_sdu_each": n,
            "modeb_octets_per_sdu": 2 * n,
            "modeb_order": "left_frame_then_right_frame_per_interval",
            "pcm_order": "left_word_then_right_word",
            "state": "independent_continuous_per_channel",
            "artifacts": {name: sha256(data) for name, data in artifacts.items()},
        }
        (temporary / "layout.json").write_text(
            json.dumps(metadata, indent=2, sort_keys=True) + "\n"
        )
        publish_directory(temporary, args.output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def extract(args):
    data = args.container.read_bytes()
    require(sha256(data) == args.sha256, "container hash mismatch")
    frames = parse_container(data, args.profile, args.samples, args.sha256)
    normalized = full_decode_container(data, args.profile, args.samples)
    require(not args.output.exists(), "output already exists")
    require(args.output.parent.is_dir(), "output parent missing")
    temporary = Path(tempfile.mkdtemp(prefix=".lc3-extract-", dir=args.output.parent))
    try:
        (temporary / "frames.lc3").write_bytes(b"".join(frames))
        (temporary / "full-decode.bin").write_bytes(normalized)
        (temporary / "extraction.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "profile": args.profile,
                    "source_samples": args.samples,
                    "container_sha256": args.sha256,
                    "frame_count": len(frames),
                    "frame_sha256": [sha256(f) for f in frames],
                },
                indent=2,
            )
            + "\n"
        )
        publish_directory(temporary, args.output)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--root", type=Path, required=True)
    verify.add_argument("--sources-only", action="store_true")
    inventory = commands.add_parser("index")
    inventory.add_argument("--root", type=Path, required=True)
    inventory.add_argument("--markdown", action="store_true")
    inventory.add_argument("--references", action="store_true")
    stereo = commands.add_parser("layout")
    stereo.add_argument("--root", type=Path, required=True)
    stereo.add_argument("--route", required=True)
    stereo.add_argument("--profile", choices=PROFILES, required=True)
    stereo.add_argument("--output", type=Path, required=True)
    adapter = commands.add_parser("extract")
    adapter.add_argument("--container", type=Path, required=True)
    adapter.add_argument("--profile", choices=PROFILES, required=True)
    adapter.add_argument("--samples", type=int, required=True)
    adapter.add_argument("--sha256", required=True)
    adapter.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "extract":
            extract(args)
            print("complete reference extraction published")
        elif args.command == "layout":
            layout(args)
            print("complete stereo layout published")
        else:
            index, resources = validate_sources(args.root)
            if args.command == "index":
                if args.references:
                    reference = validate_reference(args.root, resources)
                    if args.markdown:
                        print("# Frozen reference data index\n")
                        print(
                            "Generated from verified `reference-index.json`. Data availability is not production-decoder or hardware acceptance.\n"
                        )
                        print(
                            f"{len(reference['cases'])} cases, two byte-identical native Windows generation passes per case. External executable: V1.6.1B from package v1.0.8.\n"
                        )
                        print(
                            "| Source | Profile | Frames | Frame bytes | Source samples | Full PCM samples | Padding | Delay | Raw frames | Full PCM | Wrapper PCM |"
                        )
                        print("|---|---|---:|---:|---:|---:|---:|---:|---|---|---|")
                        for case in reference["cases"]:
                            source = resources[case["source_id"]]
                            print(
                                f"| [{case['source_id']}]({source['path']}) | {case['profile']} | {case['frame_count']} | {case['octets_per_frame']} | {case['source_samples']} | {case['frame_count'] * case['samples_per_frame']} | {case['padding_samples']} | {case['delay_samples']} | [payload]({case['frames']['path']}) | [PCM]({case['pcm_full']['path']}) | [WAV]({case['pcm_wrapper']['path']}) |"
                            )
                        print(
                            "\nFull PCM is untrimmed continuous decoder output before volume/ASRC. Wrapper PCM removes fixed delay and preserves source length, completing unavailable tail with zeros. Raw payloads exclude container/header/length bytes. Source licenses and notices also apply to derivatives. See [source purposes](INDEX.md) and [suite guide](README.md)."
                        )
                    else:
                        for case in reference["cases"]:
                            print(
                                f"{case['profile']}\t{case['source_id']}\t{case['frame_count']} frames\t{case['frames']['path']}"
                            )
                elif args.markdown:
                    print("# Audio resource index\n")
                    print(
                        "Generated from `source-index.json`; resource purposes are intended assertions, not passed test claims.\n"
                    )
                    print(
                        f"{len(resources)} source stimuli; {sum(r['reference_encode'] for r in resources.values())} mono encoder inputs. All are 48 kHz signed 16-bit PCM.\n"
                    )
                    print(
                        "| Resource | Channels | Samples/channel | Reference input | License | Intended uses |"
                    )
                    print("|---|---:|---:|---|---|---|")
                    for identity, item in resources.items():
                        print(
                            f"| [{identity}]({item['path']}) | {item['channels']} | {item['samples']} | {'Mono' if item['reference_encode'] else 'Routing/analog only'} | {item['license_spdx']} | {', '.join(item['intended_uses'])} |"
                        )
                    print("\n## What each use means\n")
                    for name, intent in index["test_intents"].items():
                        print(
                            f"- **{name}**: {'; '.join(intent['assertions'])}. Limits: {'; '.join(intent['limits'])}."
                        )
                    print("\n## Stereo combinations\n")
                    for route in index["routing"]:
                        print(
                            f"- **{route['id']}**: L=`{route['left']}`, R=`{route['right']}`. Uses: {', '.join(route['uses'])}."
                        )
                    print(
                        "\nThese combinations support separate Mode A/Mode B packaging. They do not imply RF or hardware execution. Reference files and their measured delay/tail policy are indexed separately after verified generation. See [suite guide](README.md)."
                    )
                else:
                    for identity, item in resources.items():
                        print(
                            f"{identity}\t{item['channels']}ch\t{item['samples']} samples\t{','.join(item['intended_uses'])}"
                        )
            else:
                cases = 0
                if not args.sources_only:
                    cases = len(validate_reference(args.root, resources)["cases"])
                print(
                    json.dumps(
                        {
                            "sources": len(resources),
                            "reference_cases": cases,
                            "status": "verified",
                        }
                    )
                )
        return 0
    except (CorpusError, OSError, KeyError, TypeError, struct.error) as error:
        print(f"corpus rejected: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
