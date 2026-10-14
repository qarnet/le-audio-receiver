# Private SQAM decoder regression (PB-042, PB-044)

This lane adds independent reference material without replacing the frozen
72-case corpus. It uses the nine SQAM excerpts prescribed by the pinned Bluetooth
v1.0.8 preparation procedure, at 48 kHz and 96 kbit/s, for 10 ms and 7.5 ms LC3.
LC3plus is excluded. Recordings, portable vendor dependencies and reference
artifacts stay in an exclusive external directory with their original notices.
Private R&D permission does not establish redistribution rights.

## Preparation and reference execution

`scripts/acquire_sqam.py` verifies the prescribed original SQAM archive and
extracts only the selected tracks. `scripts/prepare_sqam_reference.py` verifies
that acquisition, downloads and verifies the prescribed portable SoX 14.4.2
Win32 archive, and creates an exclusive standard-user Windows workspace. It does
not run an installer, vendor batch scripts, elevated processes or change PATH.
The account, SSH identity, host key and pinned LC3 executable must already be
approved and configured. Never accept a new host key automatically.

```sh
python3 scripts/prepare_sqam_reference.py \
  --sqam /configured/external/sqam-acquisition \
  --output /configured/external/new-reference \
  --host APPROVED_WINDOWS_HOST --user APPROVED_STANDARD_ACCOUNT \
  --identity /configured/private/ssh-identity \
  --remote-exe 'C:\configured\approved-reference\LC3.exe'
```

Preparation uses repeatable SoX `-R`, the prescribed trim and mono remix, 0.5 s
fade-in and 0.7 s fade-out, very-high-quality 48 kHz resampling, then 40 kHz and
48 kHz resampling for the prescribed 20 kHz lowpass. No approximate substitute
filter or gain normalization is used. Every source is hashed and checked for
exact duration and PCM geometry. Each profile is encoded and decoded twice by
the pinned native reference. Containers, normalized full-decode containers,
wrapper WAV and full-frame WAV must all be byte-identical across both runs.
Windows Job ownership, bounded runtime, stdout/stderr and exact dependency
hashes remain in private evidence. Failure leaves incomplete material retained;
use a new output root for retries.

## Native scoring

Build `tests/native/lc3_decode` as described in its README, then run:

```sh
python3 scripts/score_sqam_reference.py \
  --root /configured/external/new-reference \
  --executable /configured/external/native-build/zephyr/zephyr.exe \
  --output /configured/external/new-decoder-results
python3 scripts/score_sqam_reference.py --mode session \
  --root /configured/external/new-reference \
  --executable /configured/external/native-build/zephyr/zephyr.exe \
  --output /configured/external/new-session-results
```

The scorer validates the complete 18-case inventory, source hashes, both native
artifact repetitions, individual frame hashes, strict container extent and
full-frame PCM extent before starting production processing. It compares every
untrimmed output sample before volume/ASRC, including final padding. Mono stereo
duplication must be exact. RMS and MAD use the unchanged custom regression
contract documented in `tests/native/lc3_decode/README.md`; no fitted shift,
gain, trimming or automatic resynchronization is allowed.

## Physical CPUAPP scoring

The optional `LC3_SQAM_ROOT`, `LC3_SQAM_SOURCE` and `LC3_SQAM_PROFILE` CMake
arguments embed one complete private case in the diagnostic. Default behavior
still embeds the original six frozen cases. Each private image contains at most
120,060 payload bytes and 1,334 frames. The target exports every mono word with
frame ordinal and CRC32, checks duplication and retains exact decode/PLC/error
counts. Streaming output keeps RAM bounded; no full PCM array is allocated.

**The following command replaces CPUAPP firmware and resets the selected Nordic
lab board.** Resolve its identity and authorized role first using `nix-nrf
probes`. The source/HCI board must remain separate and untouched.

```sh
python3 scripts/sqam_target_matrix.py --execute \
  --root /configured/external/new-reference \
  --output /configured/external/new-physical-matrix \
  --probe EXPLICIT_SERIAL_FROM_LIVE_DISCOVERY \
  --flash-helper /configured/nix-nrf-dev/tcl/nrf54l_flash.tcl
```

The matrix uses the XIAO CPUAPP board target, unique nonces and exclusive build
and child evidence directories. Each child rechecks six DP/AP/FICR and USB
identity checkpoints, opens UART before flash, byte-verifies the image, checks
built preparation and payload identity, and seals its evidence after resource
closure. A private 300 s terminal deadline accommodates the longest transcript
at 115200 baud; it changes transport budget, not numerical tolerance. Failed,
cancelled, missing, cleanup-failed or numerically failed cases cannot produce a
passing matrix. The diagnostic remains installed afterward. Streaming requires
fresh identity and role provisioning.

## Scope and validation

Native and CPUAPP outcomes are separate. An 18-case subset pass does not close
the failing custom synthetic corpus, implement the full prescribed conformance
matrix, or prove RF, FLPR/IPC, I2S, analog, presentation or release acceptance.
This lane does not drive the DAC.

```sh
python3 -m unittest discover -s scripts -p test_score_sqam_reference.py -v
python3 -m unittest discover -s scripts -p test_sqam_target_matrix.py -v
python3 -m unittest discover -s scripts -p test_lc3_target_results.py -v
```

Encoded-file controls challenge PCM/source changes, duplicate or missing cases,
repeat drift, symlinks, truncation, wrong nonce, CRC, terminal count and replay.
Longest transcript tests retain the full 7.5 ms padded extent. Real process
controls verify nonzero exits, immutable logs and timeout containment of a live
descendant. Wrong board builds are refused before hardware access.
