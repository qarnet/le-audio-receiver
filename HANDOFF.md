# LC3 validation maintenance checkpoint

Paused 2026-12-12 for infrastructure maintenance. Wait for explicit resume
instructions. PB-044 and PB-047 remain In Progress. The objective is to
compare production LC3 decoding with independent PCM and prove fresh,
per-stream delivery of the exact encoded payloads. Backlog.md owns status,
dependencies and acceptance. No PR, merge, release or Done transition.

## Checkout and dependencies

- Work in `feature/independent-lc3-corpus` tracking the same branch on
  `origin` (qarnet/le-audio-receiver). The pre-checkpoint tip was `7f2777d`.
  The feature branch lacked one commit from `main` at `ea8dfe4`. PR #16
  already merged. Ignore historical instructions to resume that PR.
- The original checkout at `$HOME/repos/le-audio-receiver` has unrelated
  local edits to `.envrc` and `AGENTS.md`. Preserve them. Its approved
  direnv environment uses the same flake and lock as this worktree.
  The feature copy of `.envrc` still calls `git_autopull`.
- Use nix-nrf-dev with NCS v3.4.1 in `$HOME/ncs/v3.4.1`, bundle
  `8285d8ad56`, GNU 14.3.0 and Zephyr SDK 1.0.1. Verified nrf
  `b20f8619ba9a5530f8c34b0a130d829947cfe55d`, Zephyr
  `33fa6a7aac6a4401d16a67cb9f27a3483fa02dd6` and liblc3
  `48bbd3eacd36e99a57317a0a4867002e0b09e183`.
- Use the PB-043 frozen corpus. Preserve thresholds, fixture hashes and
  coverage baselines. Keep private reference tools and SQAM data external.
  Logs, native builds, the earlier patch and local PR draft were under
  `/tmp/opencode/lc3-resume.YGGcrjkM`. A detached clean worktree there
  at `le-audio-receiver` was used for coverage. Temporary files may vanish
  during maintenance. Check availability before relying on them.

## Findings and outstanding work

**PB-044.** The new direct mode uses the same executable as the decoder
and session paths to avoid compiler differences. All three produced identical
PCM per case across 40 sources and 72 cases. Each passed 57 and failed RMS
on 15 synthetic cases (8 at 10 ms and 7 at 7.5 ms). Peak absolute error was
12 S16 counts. Interior frames alone exceeded the full-stream allowance
in all failures. Strict FP changed 38 PCM hashes and zero verdicts.
Routing, reset, retry and PLC controls passed. Four of six routing rows
still failed the separate reference comparison.

The trace now supports both durations. Recomputing spectral noise shaping,
inverse transform and overlap in double precision changed samples by at most
one S16 count across the 15 failures. All still failed. Investigate the
shared pre-SNS spectrum, side data, codebooks and window with independent
evidence. Review applicability of the custom comparison before assigning
fault. Do not relax limits. See `tests/native/lc3_decode/README.md` and
the temporary `stage-comparisons.json`.

**PB-047.** Source identity, journal success, episode framing, packet
mapping and UART teardown checks now reject contradictory evidence. Two
real local sockets exercised Mode A loss across sequence wrap and channel
substitution. The runner retains the mapping when receiver checks fail.
No CMSIS-DAP probes were visible. No hardware was touched. Fresh physical
delivery, runtime and trace overhead remain open. The trace image left
268 bytes of static CPUAPP RAM. Measure stack use under load. Follow
`docs/testing/frozen-lc3-playback.md` with fresh dual-board identity and
image verification. Resolve PB-041 wiring and DAC evidence before downstream
I2S and analog work. No RF, analog or full conformance claim.

**Verification.** Final Python discovery passed 477 tests. Before the
7.5 ms synthesis extension, `scripts/test-all.sh` passed 114 of 116 children,
including 51 native suites, 61 Python suites and both Bluetooth simulations.
Stage 1 passed 17 scenarios in 26 runs. ASCS passed 60 cases, 65 phases,
259 exchanges and 269 response records. Coverage required a clean commit
and the matrix then lacked its report. Both passed separately at unmodified
`7f2777d`. Receiver, standalone source and HCI builds passed, along with
73 receiver contract checks at that revision. Run the full gate on the
new clean checkpoint after maintenance. Inspect generated compile database
links separately and keep machine-specific paths out of commits.

## Resume after authorization

Read the current home and repository instructions first. In the feature
worktree, confirm the flake still matches the approved environment. Stop
if it differs or if the tree has acquired unexpected edits.

```sh
cd "$HOME/orca/workspaces/le-audio-receiver-lc3"
git status --short --branch
git worktree list
git log -1 --oneline
git diff --exit-code main HEAD -- flake.nix flake.lock
env -u ZEPHYR_BASE direnv exec "$HOME/repos/le-audio-receiver" bash --norc
```

In that shell, check the pinned environment and run the clean gate first.
Retain failures and resolve them before requesting acceptance.

```sh
nix-nrf bootstrap --ncs-version v3.4.1 --toolchain-bundle-id 8285d8ad56 --check
backlog task PB-044 --plain
backlog task PB-047 --plain
evidence=$(mktemp -d /tmp/lc3-resume.XXXXXXXX)
mkdir "$evidence/gate"
TEST_OUTPUT_DIR="$evidence/gate" scripts/test-all.sh >"$evidence/gate/all.log" 2>&1
tail -n 12 "$evidence/gate/all.log"
git status --short
```

For targeted reproduction, each comparison below returns nonzero on the
known numerical failures. Check each report for complete execution and
compare the PCM hashes. The native README documents the separate trace build.

```sh
python3 -m unittest discover -s scripts
python3 scripts/lc3_reference.py verify --root tests/fixtures/lc3_reference
west build --no-sysbuild -b native_sim/native/64 tests/native/lc3_decode -d "$evidence/native"
for mode in decoder session direct
do
  python3 scripts/lc3_decode_compare.py --mode "$mode" \
    --executable "$evidence/native/zephyr/zephyr.exe" --output "$evidence/$mode"
done
```
