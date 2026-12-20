# Receiver lab sessions

## Authorization

Before discovery, confirm explicit owner approval for this host and lab,
operation, fixture and intended role. Check the applicable host and project
restrictions, including the approved project connection for serial access.
If scope is missing or conflicts, stop and ask. A checkout, a device node,
a tool allowlist and old run records are not proof. Confirm separately any
required host privileges, service control or access to non-board equipment.

The standing Nordic lab grant covers read/debug, serial, reset, flash,
full erase/recovery, DTR/RTS, RF/Bluetooth tests and firmware replacement
only where its applicability to that exact scope is verified. Within that
scope it does not require repeated per-action or per-run confirmation unless
another applicable rule requires it. This guide grants no access. Never
operate on unknown boards, non-Nordic targets or unrelated peripherals.
Erase and recovery require target and tooling support. There is no validated
project recovery path for nRF54L15. Never use nRF53 recovery on a XIAO.

## Bind the fixture

Use the [System HIL resource and identity contract](../development/system-hil-milestones.md#resource-and-identity-contract)
and [build guide](../development/receiver-build.md). Verify safe wiring,
including the [analyzer setup](logic-analyzer-setup.md) when applicable,
and record exact image provenance. Use `scripts/hil-runner.py` for its
owned evidence lifecycle and required matrix runs. Direct debugger, serial
or board diagnostics may clarify failures, but must meet the same authority,
binding, exclusive ownership, capture and evidence requirements.

Before every target change recheck the external session manifest and live
role identity. Retain raw DP/AP/FICR and stable USB evidence. Require one
unique match per role; stop on ambiguity, replug or mismatch until revalidated.
Capture the relevant console before reset, including resets during flash.

`nix-nrf probes` is the current discovery command. `nrf-probes` is also
used as a JSON backend label; do not assume a shell alias. Use the project
resolver for the full fingerprint, not just the summary table.

It fingerprints each CMSIS-DAP probe's target over SWD (DPIDR → AP IDR map →
FICR INFO.PART/VARIANT). Two XIAOs share the same family: compare raw
fingerprints and USB identity with the bound receiver/source session before
selecting either probe or tty. The runner revalidates these at six lifecycle
checkpoints; do not replace role matching with `--find nrf54`.

**Doc hygiene rule:** never write a static probe-serial↔board table into
docs or handoffs — reference `nix-nrf probes` instead. Any hardware-identity
claim in a handoff MUST include the raw evidence it rests on (DPIDR, AP IDR
map, FICR PART value), not just the conclusion. A 2026-07-05 session lost a
day chasing a phantom APPROTECT problem because a handoff asserted an
inverted probe mapping without evidence.

### Create the external session for either role pair

Resolve both live probes with `nix-nrf probes`. Replace all placeholders,
check the fixture and binding against the approved setup, and use an
approved external directory. The path below is an example.

```bash
python3 scripts/hil-runner.py create-session \
  --fixture tests/hil/fixture-xiao-source.json \
  --binding tests/hil/fixture-xiao-source.local.example.json \
  --session-id UNIQUE_SESSION_ID \
  --receiver-probe RECEIVER_PROBE_FROM_LIVE_DISCOVERY \
  --source-probe SOURCE_PROBE_FROM_LIVE_DISCOVERY \
  --session-root /tmp/opencode/hil-sessions
```

Verify the resulting binding against live hardware. For standalone HIL,
use the source image and skip the HCI build and adapter steps.

### Capturing boot logs during testing

The console must be captured **before** reset. Use a bound external session,
role-resolved serial, and `scripts/hil-runner.py` for the six-checkpoint
identity/evidence lifecycle. For direct diagnostics, open the live matched
receiver or source console before resetting that board. Never reuse an old
tty or probe index from a log.

Preserve immutable run directories. Board erasure or reflashing does not
authorize alteration of prior evidence.

A simulator or host-test failure is evidence, not automatic proof of a
production firmware defect. Before making a potentially behavior-changing
source fix, evaluate the suspected failure on a physical nRF board when authorized and
practical, then retain both simulator and board evidence.

Keep all existing central-only pairing/streaming requirements unless a later
plan deliberately changes those requirements.

## Central-only test rule

For authorized Linux streaming tests, agents run the stream autonomously
via the second XIAO nRF54L15 as Linux HCI central. This board alternates HCI and standalone HIL source
firmware; the receiver is the other XIAO. The stock SAMD11 bridge carries
UART20 P1.9/P1.8 at 1,000,000 baud H4 8N1 without flow control. Select
the adapter by fresh identity, not a fixed HCI index or tty. Use
`scripts/bap_central.py` to stream LC3. No human-operated central is allowed.
For standalone HIL source qualification, use the same second XIAO after
reflashing its source role, not the Linux HCI role concurrently.

During an authorized run the only requested human test input is whether
sound is audible after the run. Always ask about unclear authority or safety.

### Central setup for each authorized Linux streaming session

Build the single-image `xiao_nrf54l15/nrf54l15/cpuapp` SDC controller with
`fw-build-dongle` (`build/dongle/zephyr/zephyr.hex`). Use the verified
external session above. Flash or reset HCI role only with
`fw-flash-dongle` / `fw-reset-dongle`, passing `--session-manifest` (absolute
external `devices.json`), `--fixture`, `--binding`, `--output-root` (existing
external root), and unique `--run-id` each time. These actions recheck raw
DP/AP/FICR and USB identity. Never guess a probe/tty/HCI mapping.

Before attaching, arrange the required system-manager containment described
below. If unavailable or unauthorized, stop. The child example alone does
not provide containment.

Attach the session-bound lab adapter and run the child before each streaming
session (use new run ID; no persistent service):

```bash
fw-attach-dongle --session-manifest /absolute/external/session/devices.json \
  --fixture tests/hil/fixture-xiao-source.json \
  --binding tests/hil/fixture-xiao-source.local.example.json \
  --output-root /existing/external/output --run-id UNIQUE_ATTACH_RUN \
  --timeout 180 -- python3 scripts/bap_central.py --adapter @HCI@ --duration 120
```

`fw-attach-dongle` checks lab BD_ADDR `C0:AA:BB:CC:DD:EE` and HCI settings
`powered le secure-conn cis-central`, substitutes live `@HCI@`, and cleans
up only its owned adapter after the child. Run BAP child **without sudo**.
Fresh pairing uses normal BlueZ discovery. Bonded reconnect adds
`--preserve-bond --peer-addr RECEIVER_ADDRESS_FROM_BOOT_LOG`; raw-HCI
exact-peer connection is not the default. Optional `--mono` selects mono,
no mode flag selects Mode A, and `--stereo` selects Mode B. Standard QoS is
RTN 5 / latency 20 ms at 10 ms interval. Observed loss and PLC are nonzero;
consult `docs/development/pb-019-hci-resume-results.md` for counts and limits.
Use a system-manager `systemd-run` transient service with `User=` set to the
ordinary user, `RuntimeMaxSec=`, `TimeoutStopSec=` and `KillMode=control-group`
for hard containment of detached root descendants; user-manager services and
shell timeout are insufficient. No static adapter mapping or persistent
attachment service.

## Flash

Receiver flash uses `fw-flash-54l15` with
`FW_NRF54L15_PROBE_SERIAL` set to the **freshly role-resolved receiver probe**.
It requires the explicit serial, checks identity, and verifies both CPUAPP and
FLPR; it has no family-wide fallback. Source flash uses
`fw-flash-hil-source-54l15` with freshly role-resolved
`FW_HIL_SOURCE_NRF54L15_PROBE_SERIAL`. HCI firmware uses session-bound
`fw-flash-dongle` as described above. Use the runner's session manifest and
fresh identity checks for every target-changing action; never choose a probe
by target family alone when both XIAOs are attached.

## Serial

nRF54L15 XIAO receiver console uses SAMD11 UART20 bridge at 115200 8N1.
Resolve receiver USB/tty through current bound session and live identity,
not a fixed `/dev/ttyACM*` index. Capture source console separately before
reset; see `scripts/hil-runner.py` session and capture workflows.

Expected after receiver boot: `BLE ready`, `settings_load() OK`,
`Advertising as "LE Audio Receiver"`. During streaming,
`i2s_nrfx: Next buffers not supplied on time` should no longer occur
in steady-state once the PI clock recovery controller converges
(Phase 3). Recovery is automatic (`TRIGGER_PREPARE` + re-arm) if
transient underruns happen.

## Hardware background

Use only the supported OpenOCD helpers. Historical probe-rs observations
below do not authorize a second backend. See [recovery history and wiring](../development/receiver-internals.md).

nRF54L15
RRAM needs no flash driver — with RRAMC write-enable (`mww 0x5004b500
0x101`) it is plain writable memory, so `load_image` + `verify_image`
suffice. **FLPR firmware flashes the same way**: the FLPR code partition
is a RRAM slice at `0x165000` in the app core address space (verified by
write/read-back with both OpenOCD and probe-rs) — relevant for Phase 6
FLPR offload. The build targets the stock `nrf54l15dk` board + a small
overlay (`boards/nrf54l15dk_nrf54l15_cpuapp.overlay`) that remaps UART20
to the Xiao SAMD11 USB CDC bridge (P1.9 TX / P1.8 RX) and I2S20 to Xiao
D0/D1/D2 (P1.4/P1.5/P1.6). Resolve console port through the session binding.
