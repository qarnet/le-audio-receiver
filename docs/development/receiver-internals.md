# Receiver internals and diagnostic history

Paths start at the repository root. Use the [build guide](receiver-build.md)
for current targets. Read [lab authorization](../testing/receiver-lab.md)
before hardware work. Historical nRF53 notes do not apply to either XIAO.

## Stack

- App: BAP Unicast Server sink-only, 2 sink ASEs, LC3 decode → I2S
- Receive/session: `audio_stream_session.c` (R6 — exclusive owner of app
  audio receive state: validated codec shape, decoder contexts, per-CIS
  ISO sequence trackers, Mode A assembler, receive counters, mode
  inference, decode/conceal/volume/push with admission/lease discipline);
  `bt_bap.c` keeps only Bluetooth service/lifecycle orchestration plus
  the R7 private teardown transition owner (first close wins, per-slot
  release once, universal close→drain→sink-stop→offload-stop→reset)
- Audio: `audio_sink.h` interface → `audio_i2s.c` (slab/DMA backend)
- Clock recovery: `audio_drift.c` (PI controller, ppm output) → `audio_clock_actuator_none.c` (nRF54L15, ASRC consumes ppm)
- ASRC: `audio_asrc.c` (fixed-point linear stereo, cpuapp) + FLPR offload (`src/flpr/`, handshake/runtime/rings)
- Decode: `audio_decode.c` (LC3 decode + channel routing, unit-testable)
- Controller: physical nRF54L15 receiver and source use SDC; two nRF54L15BSim peers use integrated SW Split with client reliability policy
- DAC: CJMCU-1334 (UDA1334A) or PCM5102A, 3-wire connection with DAC MCK unconnected

## Key Files

| File | Purpose |
|------|---------|
| `src/main.c` | Hardware wiring, watchdog, and advertising-loop adapter (fatal boot order lives in `app_lifecycle.c`) |
| `src/app_lifecycle.c` | Pure fatal boot coordinator: ordered init, cold reboot, advertising restart |
| `src/bt_bap.c` | BAP unicast server, ASCS callbacks, PACS, pairing, advertising, the thin recv adapter (R6: app audio receive state lives in `audio_stream_session.c`), and the R7 private teardown transition owner (`teardown_transition`/`teardown_close_path`: first close wins, per-slot release once, universal close→drain→sink-stop→offload-stop→reset order) |
| `src/bt_pairing_policy.c` | Pure OPEN/BONDED_ONLY policy snapshot; Bluetooth controller work stays in `bt_bap.c` |
| `src/audio_stream_session.c` | Exclusive owner of app audio receive/session state (R6): validated codec shape, decoder ctx, per-CIS ISO seq trackers, Mode A assembler, recv counters, decode/conceal/volume/push, admission/lease (rx_open/rx_close) |
| `src/audio_modea.c` | Bounded two-CIS event assembler and per-channel PLC |
| `src/audio_iso_seq.c` | Pure per-CIS omitted-callback sequence tracker |
| `src/audio_decode.c` | LC3 decode + channel routing (Mode A / Mode B / mono) |
| `src/audio_sink.h` | Platform-neutral audio-sink interface (init, push, stop; R1 stream_open/stream_close admission + drain) |
| `src/audio_i2s.c` | I2S TX driver (slab + DMA, 48 kHz stereo) — implements audio_sink.h |
| `src/audio_shell.c` | Audio diagnostics shell commands (`audio status`, `audio perf`, reset-stats/perf-reset/stop) |
| `src/bt_shell.c` | `bt unpair` pairing-mode reset command (R4) |
| `src/flpr_shell.c` | FLPR production diagnostics (`flpr status/offload/runtime/restart`, R4) |
| `src/flpr_acceptance_shell.c` | FLPR acceptance-harness commands (`flpr ring *`, `flpr stress`, `flpr hang`) — `CONFIG_AUDIO_ACCEPTANCE_DIAGNOSTICS`-gated (R4) |
| `src/audio_drift.c` | PI clock recovery controller (dual-term, ppm output) |
| `src/audio_drift.h` | Controller API |
| `src/audio_rate_convert.c` | Fixed-rate frame-count/remainder converter (I2S drain-rate matching; init/next_frames only, no resampling/copy API) |
| `src/audio_rate_convert.h` | Rate converter public API (unit-testable) |
| `src/audio_timing.h` | Platform timing interface (frequency error, GRTC scheduling) |
| `src/audio_timing_math.c` | Timing math shared across platforms |
| `src/audio_timing_nrf54.c` | nRF54L15 TIMER20-vs-GRTC PCLK frequency measurement |
| `src/audio_timing_none.c` | Simulator timing backend for nRF54L15BSim receiver |
| `src/stream_lifecycle.c` | Stream start/stop lifecycle (unit-testable) |
| `src/audio_clock_actuator.h` | Actuator interface (init, apply_ppm, reset) |
| `tests/unit/actuator_apll/src/audio_clock_actuator_apll_historical.c` | Historical APLL test-local conversion and no-HFCLKAUDIO regression |
| `tests/unit/actuator_sample_adjust_historical/src/audio_clock_actuator_sample_adjust_historical.c` | Historical sample insert/drop actuator, test-local copy (regression testing only) |
| `src/audio_clock_actuator_none.c` | nRF54L15 no-op actuator (ASRC consumes ppm directly) |
| `src/audio_asrc.c` | Fixed-point linear stereo ASRC (cpuapp + FLPR fallback) |
| `src/audio_offload.c` | FLPR offload manager (handshake, IPC, fallback path) |
| `src/flpr/` | FLPR firmware (RISC-V VPR): ASRC, ICMsg/VEVIF IPC |
| `src/flpr_handshake.c` | cpuapp↔FLPR boot handshake + VEVIF (R8: production slot reset/consumer + diagnostic slot registration; stress/fault-hang state moved to flpr_acceptance) |
| `src/flpr_protocol.h` | Shared protocol constants (ring layout, commands) |
| `src/flpr_ring.c` | SPSC ring buffer (shared SRAM, cache-safe) |
| `src/flpr_ring_mgr.c` | Ring manager production core: paired rings, reset, typed ASRC produce/consume, notify, wait, remote restart (R8) |
| `src/flpr_acceptance.c` | Cpuapp FLPR acceptance module (R8): ring test, stalls + ACK correlation, stale produce, report aggregation, stress, fault hang, gates 1–6 — `CONFIG_AUDIO_ACCEPTANCE_DIAGNOSTICS` |
| `src/flpr_control_ack.c` | Shared control-ACK correlation engine (R8): ONE owner for reset + stall ACK correlation |
| `src/flpr/acceptance.c` | FLPR-image acceptance handlers (R8): RING_TEST/STALL/STRESS/FAULT_HANG + diagnostic hooks — `CONFIG_FLPR_ACCEPTANCE_DIAGNOSTICS` |
| `src/flpr_runtime.c` | FLPR runtime: IPC submit, watchdog, fault detection |
| `src/flpr_audio_process.c` | FLPR audio block wrapper (metadata + PCM) |
| `boards/nrf54l15dk_nrf54l15_cpuapp.overlay` | Xiao nRF54L15 remap: UART20 to SAMD11, I2S20 to D0/D1/D2 (MCK on D3/P1.7 — peripheral-needed routing, DAC does not consume it; 3-wire no-MCK at the DAC), pdm20 disabled, TIMER20 reserved, FLPR IPC SRAM regions |
| `prj.conf` | App Kconfig (ACL/ISO buffers, SMP, 2 ASEs, liblc3, FPU, ZMS) |
| `sysbuild.cmake` | Receiver CPUAPP/FLPR sysbuild integration |
| `Kconfig.sysbuild` | nRF54L15 sysbuild configuration |
| `scripts/bap_central.py` | BAP central test driver — thin CLI coordinator (argparse + wiring + flow) plus the `CentralCleanup` idempotent resource owner (fixed teardown order, safe from `finally`; every fatal path raises a module `CentralError` with the message already printed and exit 1 preserved) |
| `dongle/hci_uart/` | XIAO nRF54L15 single-image SDC Linux HCI central, async UART20 H4 bridge and directly tested H4 parser |
| `scripts/hci_dongle.py`, `scripts/bin/fw-{build,flash,reset,attach}-dongle` | Session-bound HCI build, identity-checked flash/reset/attach and scoped cleanup |
| `scripts/bap_central_device.py` | Central device resolution (R9): adapter power, `--peer-addr` exact-peer path, existing Device1 enumeration, bounded `InterfacesAdded` discovery — `DiscoverySession` owns its signal match and StopDiscovery exactly once |
| `scripts/bap_central_security.py` | Central agent/pairing/connect (R9): JustWorks agent factory, raw-HCI fresh-connect strategy (exact `sudo -n` argv, ready + Connected gates), BlueZ preserve-bond Connect strategy, `wait_for_helper_ready` (READY_PREFIX from `hci_raw_connect.py`), RemoveDevice fresh-only, Pairable/Trusted/async Pair, services-resolved, cleanup Disconnect |
| `scripts/bap_central_endpoint.py` | Central BAP source endpoint (R9): constants/LC3 blobs, `MediaEndpoint1` class factory, registration, deferred async Acquire, pending/acquired fd ownership, second-ASE grace, all-or-nothing, mode inference |
| `scripts/bap_central_session.py` | Central LC3 source/writer (R9): lazy liblc3 loader + encoder (stdlib-safe import), sine, per-mode payloads, `StreamSession` writer lifecycle + exact teardown tail |
| `README.md` | Public LE Audio explainer: XIAO receiver, supported sources, docs links |
| `docs/user-guide.md` | Public user guide: boot, pairing modes (NORMAL/BONDING/RESET), flashing notes, troubleshooting |
| `docs/hardware-wiring.md` | Public wiring: DAC choice, XIAO I2S pins, config pins, line-level warning |
| `docs/known-limitations.md` | Public known-limitations list (48 kHz only, 360-frame FLPR fallback, linear volume, pop, duplicate adv, etc.) |
| `docs/supported-sources.md` | Public researched Linux LE Audio source hardware + software requirements (status labels Project-validated / Vendor-supported / Unverified; Intel AX210 project-validated, dongles unverified) |
| `docs/technology/nrf54l15.md` | Current platform technology notes; `docs/technology/nrf5340.md` is historical |

## Gotchas

### Historical nRF5340-only SW Split and recovery recipes

`add_overlay_config()` alone sets Kconfig, but the nRF5340 cpunet DTS
defaults to `bt_hci_sdc` (SoftDevice). Without `add_overlay_dts(...,
bt-ll-sw-split.overlay)` the net core quietly stays on SoftDevice and
`bt_enable()` fails with `Bluetooth init failed: -5`
(`HOST_BUFFER_SIZE` returns `UNSUPPORTED_FEATURE`).

This is a dated nRF5340 CPUNET finding, not an instruction for current
nRF54L15 receiver, XIAO source or integrated nRF54L15BSim controller.

### `settings_load()` must run after `bt_enable()` and before `bt_pacs_register()`

`CONFIG_BT_GATT_DYNAMIC_DB=y` registers PACS/ASCS dynamically. Without
`settings_load()` these characteristics are invisible to remote peers.
The call must be after `bt_enable(NULL)` and before `bt_pacs_register()`.
**Do NOT skip `settings_load()`** to "clear bonds" — it will break PACS registration.

### Settings persistence; nRF53 recovery is historical only

`west flash` only erases the firmware address ranges. The ZMS settings
partition (bonds, PACS registered handles) persists across flashes.
The old `nrf53_recover` + E83 reflash recipe applied to nRF5340 only.
Never run it on either XIAO. For nRF54L15 bonding problems, diagnose both
peers' stored bonds and use supported, identity-checked target-specific
procedures; do not infer that firmware flashing cleared settings.

### nRF5340 APPROTECT is a SOFT branch — an erased UICR bricks debug access

On the nRF5340, debug access after any reset is only open if
`UICR.APPROTECT == 0x50FA50FA` (Unprotected): SystemInit copies that UICR
word into `CTRLAP.APPROTECT.DISABLE` at boot. After a mass erase, UICR reads
`0xFFFFFFFF` → the AP hard-locks at every reset **even though the firmware
boots and runs fine**. Symptoms: `Examination failed` /
`Failed to read memory at 0xe000ed00` on connect while the board happily
advertises. The only way back in is a CTRL-AP recovery (= another mass erase).

Historical `flash_nrf5340.tcl` therefore programmed `UICR.APPROTECT`,
`UICR.SECUREAPPROTECT` (app, `0x00FF8000`/`0x00FF801C`) and net
`UICR.APPROTECT` (`0x01FF8000`) to `0x50FA50FA` after every flash
(`uicr_unprotect_app` / `uicr_unprotect_net`). This is not a current XIAO
flash step; never apply the nRF53 UICR recipe to nRF54L15.

### Recovery coverage: nRF5340 only — the nRF54L15 has NO recovery path

Known gap (documented 2026-07-05, deliberately not fixed yet):

- **nRF5340**: recovery works but is nRF53-specific — `nrf53_recover` /
  `check_approtect` chain to `_nrf_ctrl_ap_recover` in openocd's
  `common.cfg`, which hardcodes the nRF53 CTRL-AP IDR (`0x12880000`).
- **nRF54L15**: **no valid recovery exists in our tooling.** Upstream
  OpenOCD (master) has no `nrf54l_recover`, no flash bank, nothing; the
  generic CTRL-AP proc rejects the 54L's CTRL-AP (different IDR, AP#2).
  If a 54L15 ever ends up APPROTECT-locked, current options are Nordic's
  official path (`nrfutil device recover` — requires a J-Link) or writing
  and testing an adapted CTRL-AP TCL proc against a sacrificial board.
  Nothing we do in normal operation locks the 54L15 (its APPROTECT is not
  the 5340's soft-branch design), but treat this as unprotected territory.

### Do NOT use probe-rs — openocd-master is the only flash backend

Project policy: flashing goes through openocd-master (receiver and source
helpers, and session-bound HCI flash). probe-rs was evaluated 2026-07-05
(0.31.0) and rejected; the following nRF5340 incident is historical:
on the nRF5340 its attach sequence reset-catches the core *before*
SystemInit runs the APPROTECT soft-unlock, concludes the chip is locked,
and its only remedy is `--allow-erase-all` — a full mass erase that also
wipes UICR, re-creating the lock for the next invocation (it bricked debug
access three times during the eval; openocd recovered it each time). It
also has no notion of the dual-core flash ordering (net FORCEOFF release).
It did work on the nRF54L15, but a second backend for one chip is not
worth the complexity.

### Stale bonds cause pairing failures that block PACS/ASCS reads

If a central was previously bonded and the bond info is reloaded from the
settings partition on boot (`settings_load()`), but the central still tries
to pair fresh or the firmware version changed security params, pairing
will fail.  The central then disconnects before it can read the encrypted
PACS/ASCS services.

**Fix:** Clear mismatched peer bonds with the supported identity-checked
procedure (for example remove the bond on the central). The historical
`nrf53_recover` option is not valid for the XIAOs.

### printk and LOG output race on the same UART

When both `printk()` and `LOG_*()` macros write to the same UART console
simultaneously, lines can interleave and become unreadable. Add the
following to `prj.conf` to route `printk()` through the same backend as
`LOG_*()`:

```
CONFIG_LOG_PRINTK=y
```

This serializes output and eliminates garbled lines.

### ZMS settings backend requires explicit flash deps

ZMS needs `CONFIG_FLASH=y`, `CONFIG_FLASH_PAGE_LAYOUT=y`, and
`CONFIG_FLASH_MAP=y`. Without all three, `SETTINGS_ZMS` silently falls
to `SETTINGS_NONE` (no storage, no bond persistence across reboots).

### Board-specific Kconfig belongs in board conf, not prj.conf

`prj.conf` applies to all targets. Board-specific symbols belong in the
corresponding app-level `boards/<board_target>.conf`, not `prj.conf`; an
inapplicable assignment creates a Kconfig "assigned value but got" warning.
The former E83 bypass example is historical, not a current board recipe.

### ACL/ISO TX buffer counts must match the controller

Historically the nRF5340 SW Split controller reported 7 ACL and 6 ISO TX
buffers; that dual-core configuration is not the receiver's current contract.
Host/controller buffer mismatches must still be fixed, not normalized.

On nRF54L15 the SDC controller defaults `BT_CTLR_SDC_ISO_TX_HCI_BUFFER_COUNT=3`.
For sink-only, the board conf sets both `CONFIG_BT_CTLR_SDC_ISO_TX_HCI_BUFFER_COUNT=1`
and `CONFIG_BT_ISO_TX_BUF_COUNT=1` so they match — the host's
`Num of Controller's ISO packets != ISO bt_conn_tx contexts` warning is
silenced at the source, not tolerated.

### Centrals require Just Works pairing

Default `CONFIG_BT_SMP_ENFORCE_MITM=y` forces authenticated pairing.
Without a passkey UI the central shows "incorrect PIN". Disable MITM
(`CONFIG_BT_SMP_ENFORCE_MITM=n`) and add `pairing_accept` /
`pairing_complete` / `pairing_failed` callbacks returning
`BT_SECURITY_ERR_SUCCESS`. See `src/bt_bap.c` pairing callbacks.

### The `sdk-nrf` west project must be named `nrf`

`nrf/modules/modules.cmake` hardcodes `SYSBUILD_NRF_KCONFIG`. Naming it
`sdk-nrf` breaks cmake with "Could not open '/workspace/zephyr/' (EISDIR)".

### WSL2 J-Link

WSL2 requires `usbipd` on the Windows host to bind the J-Link to WSL2.
Without it, `west flash` fails with "Cannot connect to the probe".

### `bt_audio_codec_cfg_get_chan_allocation` returns 0 on success

The API fills `*chan_allocation` via pointer and returns **0 on success**,
negative errno on failure. Checking `if (ret > 0)` silently falls through
to the mono default for every source that sends a valid channel allocation
LTV — making all stereo ASEs appear mono. Use `if (ret == 0)`. See
`lc3_config` in `src/bt_bap.c`.

### Stereo single-ASE (Mode B) needs two LC3 decoders

A BAP source may send one ASE with `chan_count=2` (stereo) rather than two
mono ASEs. In that case, the SDU is `[L_frame][R_frame]` concatenated.
One `lc3_decode` call with stride=2 only fills even (L) positions;
odd (R) positions stay zero → right channel silent. Two independent
`lc3_decoder_t` instances are required: decode L into `stereo_out[0]`
stride 2, R into `stereo_out[1]` stride 2.

Per-channel octets = `(sdu_len / frames_per_sdu) / chan_count`.

This logic lives in `audio_decode_sdu` (`src/audio_decode.c`).

### I2S double-write of same slab block causes DMA corruption

Passing the same `void *block` pointer to `i2s_write` twice queues the
same DMA buffer twice. When the first DMA transfer completes the driver
frees the slab block; the second DMA transfer then operates on freed
memory → underrun or heap corruption. Always allocate a separate slab
block for each `i2s_write` call.

### I2S DMA underrun recovery requires `TRIGGER_PREPARE`

After `i2s_nrfx: Next buffers not supplied on time`, subsequent
`i2s_write` calls return `-EIO` (state 4 = ERROR). Call
`i2s_trigger(dev, TX, I2S_TRIGGER_PREPARE)` to reset to READY, then
re-arm: set `started = false` so the next `audio_i2s_push` pre-fills
and re-triggers.

### `audio_sink_stop` must not clear `configured`

After disconnect, `audio_sink_stop` drops the DMA (`TRIGGER_DROP`) and
resets `started`. Clearing `configured` causes every subsequent
`audio_sink_push` on reconnect to return `-EIO`. Keep `configured = true`
so reconnect works without re-calling `audio_sink_init`.

### Clock recovery actuator must match platform

The production actuator is `NONE` (`src/audio_clock_actuator_none.c`):
nRF54L15 ASRC consumes controller ppm directly, without a physical actuator.
Production APLL was retired. Historical APLL conversion and no-HFCLKAUDIO
tests use `tests/unit/actuator_apll/src/audio_clock_actuator_apll_historical.c`
and do not restore an E83 production path.

The production actuator API is init/apply_ppm/reset only (clock steering,
no data-path adjustment).  The historical SAMPLE_ADJUST actuator — including
its retired `audio_clock_actuator_consume_sample_adjustment()` symbol — is
retained for regression testing only as a test-local copy under
`tests/unit/actuator_sample_adjust_historical/src/`; no longer selectable in
production Kconfig.

### Drift controller: PCLK feedforward + per-block phase PI (Phase 4b.2)

Controller has two explicit inputs:
- `audio_drift_frequency_error_update(local_clock_error_ppm)` — from platform
  timing (nRF54L15: PCLK TIMER20 vs GRTC; BSim uses no-op timing).
  Positive = local PCLK/I2S runs faster than controller. Feedforward correction
  = `-measured` (local fast → negative correction → eventual insert).
- `audio_drift_controller_update(slab_free)` — called ONCE per rendered stereo
  block in `audio_sink_push()`, before slab allocation. Phase error =
  `PHASE_SETPOINT - slab_free` (corrected sign vs earlier code). Combines
  filtered frequency feedforward + phase PI. No floating point; pure 32-bit
  integer with 64-bit intermediate multiplication.

Output sign: positive ppm = consume source faster / drop frame eventually;
negative ppm = consume source slower / insert frame eventually.
Output clamp: `CONFIG_AUDIO_DRIFT_OUTPUT_CLAMP` (default 500; nRF54L15: 2000).
Phase integral clamp: `CONFIG_AUDIO_DRIFT_PHASE_INTEGRAL_CLAMP` (default 500;
nRF54L15: 150).

`audio_sink_sdu_ref_update()` is REMOVED. ISO timestamps go ONLY to
`audio_timing_sdu_ref_update()` for GRTC scheduling. Never call drift
controller from ISR — work/thread context only.

### SDC/MPSL owns RADIO — never access RADIO directly

On nRF54L15 (SDC on cpuapp), MPSL owns the RADIO peripheral. Never configure
or read RADIO registers, RADIO events, RADIO IRQ, or RADIO DPPI publication
subscriber. Any direct RADIO access will conflict with the SoftDevice
Controller runtime. For drift measurement on nRF54L15, use ISO `info->ts` with
`BT_ISO_FLAGS_TS` (controller-clock ISO SDU reference), GRTC future
compare/action (Nordic ISO-time-sync pattern; sample at
`nrf/samples/bluetooth/iso_time_sync/`), and TIMER20 in TIMER mode (PCLK-
derived free-running ticks) with GRTC compare → GPPI → TIMER20 CAPTURE
(hardware-snapshotted counter). Phase 4b.1 logs diagnostics; Phase 4b.2
feeds measured ppm into the PI controller. **Historical: I2S20 FRAMESTART
→ GPPI → TIMER20 COUNT was invalidated — HW validation on 2026-07-26 showed
FRAMESTART fires at DMA buffer boundaries (~100 Hz), not LRCK edges.**
`sdc_hci_cmd_vs_set_event_start_task()` is an ACL-event diagnostic,
not a CIS RX timestamp.

### Zephyr does NOT detect devicetree pinctrl overlaps

Two peripherals claiming the same pin in their `pinctrl-N` default groups produce
**no compile error and no runtime warning**. The last peripheral to init a
contested pin wins the PSEL; the loser silently corrupts. Verify pin assignments
against all enabled peripherals by decoding the resolved `zephyr.dts` (psel
encoding: `NRF_PSEL(fun, port, pin)` = `(fun << 24) | ((port*32+pin) & 0x1ff)`;
see `nrf-pinctrl.h`). This is how the nRF54L15 I2S20 pin conflict (P1.10/P1.11/P1.12
vs pwm20/pdm20) went unnoticed — fixed by moving I2S20 to D0/D1/D2 (P1.4/P1.5/P1.6)
and disabling `&pdm20`.

### CJMCU-1334 (UDA1334A) wiring

| Board | BCK | DIN | LRCK | VIN | GND |
|-------|-----|-----|------|-----|-----|
| nRF54L15 (Seeed Xiao) | D0 (P1.4) | D2 (P1.6) | D1 (P1.5) | 3V3 | GND + AGND |

Config pins (SF0/SF1/MUTE): on the Adafruit UDA1334A breakout these are
**pre-pulled to GND by on-PCB resistors** (R10/R2/R9 — verified against the
Adafruit PCB schematic), so leaving them floating = I2S format + unmuted. On
a bare clone without the pulldowns, wire all three to GND explicitly. MUTE
is LOW = unmuted (inverted vs most mute pins). SCLK/PLL leave unconnected
(internal PLL locks to BCLK). Audio out: Lout / Rout to headphone L/R,
AGND to sleeve.

Either UDA1334A (CJMCU-1334) or PCM5102A works — same 3-wire no-MCK topology.
PCM5102A's spec lead (112 dB / 32-bit / 384 kHz vs 100 dB / 16-bit) is
inaudible at the 48 kHz/16-bit LC3 floor. PCM5102A cheap breakouts need the
SCK pad solder-bridged to GND for 3-wire mode or you get silence/hiss.

## HIL source fixture timing — the pinned lessons (2026-09-09/11)

Historical nRF5340DK source incident below, **not an active XIAO build or
clock recipe**. The source paths in the incident refer to commit `8123b94`.
Current single-CPUAPP XIAO source uses direct GRTC in
`hil/source/app/src/hil_source_controller_time_nrf54.c`; the
CPUNET RTC mirror and nRF53 128 MHz divider are retired. Its Bluetooth TX
processor stack is 2048 after a measured 900-byte stack overflow during a
preserved Mode B row (see `docs/development/pb-035-source-matrix-results.md`).
Keep the incident's telemetry limits and validation discipline, but use the
current source/receiver image pair for isolation, not an old three-image tuple.

The RH3 "Mode B delivery collapse" investigation (ModeA9–ModeA18, 2026-09,
historical host-local evidence under `/tmp/opencode/hil-runs/`, canonical
record [controller clock result](system-hil-rh3-controller-clock-result.md))
took about ten runs over a week. The team initially blamed the SoftDevice
Controller for a fixture defect. Check these assumptions before diagnosing
another delivery failure:

1. **The nRF5340 source app core must run at 128 MHz for this workload.**
   `hil/source/app/src/main.c` calls
   `nrfx_clock_divider_set(NRF_CLOCK_DOMAIN_HFCLK, NRF_CLOCK_HFCLK_DIV_1)`
   before Bluetooth init. Without it the core runs at 64 MHz, two LC3
   encodes do not fit one 10 ms SDU interval, and the fixture starves the
   controller-clock scheduler (the 2026-09-08 baseline: `sub=10907`,
   `skip=10185`, roughly alternate events missed with zero send errors —
   looks exactly like a controller-side flush). Nordic's own real-time
   audio code sets DIV_1 for the same reason:
   `nrf/applications/nrf5340_audio/src/modules/audio_clock.c`,
   `nrf/tests/bluetooth/iso/src/main.c`,
   `zephyr/subsys/bluetooth/audio/shell/bap_usb.c`. Any new HIL source
    feature that added per-SDU CPU work had to re-check throughput at
    128 MHz before inventing controller theories. Do not apply this divider
    setting to the XIAO source.

2. **Schedule against the controller clock, never a host-derived offset.**
   The working scheduler mirrors the CPUNET MPSL RTC into app-core RTC0
   via IPC channel 4 + PPI before Bluetooth starts
   (`hil/source/app/src/hil_source_controller_time.c`, the pattern from
   `nrf/samples/bluetooth/iso_time_sync/src/controller_time_nrf53_app.c`),
   encodes BEFORE the send window, and submits at 3000 us lead / 2000 us
   minimum against that clock. The failed designs derived a
   host-vs-controller offset from `HCI VS ISO Read TX Timestamp` +
   callback time — self-referential bookkeeping that "proved" whatever
   the fixture was already doing.

3. **Know what each telemetry source actually measures.**
   - ISO `sent` callback = controller ACCEPTED the SDU (completion may
     follow enqueue, transmit, or flush — `iso.h`,
     `struct bt_iso_chan_ops.sent`). Instant completions do NOT mean
     on-air success.
   - `HCI VS ISO Read TX Timestamp` = the SCHEDULED event of the last
     provided SDU (re-documented in v2.9.0, DRGN-23708). NOT current
     controller time, NOT air proof.
   - `HCI LE Read ISO TX Sync` = per-SDU sync reference of the last
     SCHEDULED SDU (DRGN-21293); the command SUCCEEDING requires a
     transmitted SDU but the poll is not an aired-SDU counter.
   - Receiver ISO counters = the only peer-delivery truth. They show the
     collapse was real, but not which side caused it.

4. **Investigation discipline (the part that failed hardest).**
    - For this historical nRF53 fixture, validate against the FULL Nordic reference pattern
     (including the RTC mirror and clock setup) before assigning
     controller causation. The ModeA17 draft claimed "exactly the
     iso_time_sync pattern" while omitting its central mechanism.
    - A variation table is only an isolation if every run used the same
      image tuple (historically source/CPUNET/receiver; now XIAO source CPUAPP
      plus receiver CPUAPP/FLPR); dirty-worktree runs with
     different hashes are diagnostics, not isolation evidence.
   - Cite changelog entries by the header that actually governs the
     line, not by adjacency — the ModeA17 draft confidently placed the
     DRGN-23776 fix in the "v3.3.0 block" when it sits in v2.9.0
     (corrected 2026-09-11, `3dc12af`).
   - Do not reopen the withdrawn SDC-defect escalation
     (`docs/development/devzone-sdc-central-iso-tx-question-draft.md`)
     without a clean-commit regression that satisfies the conditions in
     its "Guidance for the next agent" section.
