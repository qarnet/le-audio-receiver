# Developer flashing: Seeed XIAO nRF54L15

This is a **developer workflow**, not a published release or a public-friendly
flashing method. No ready-made release binaries are published. The receiver
is the XIAO nRF54L15 with the I2S DAC; the second XIAO used for standalone
source or Linux HCI central is a different board with the same chip. Never
select the first nRF54L15 probe or assume a fixed probe, serial port, or HCI
index identifies the receiver. For project lab work, first verify
[authorization and session binding](testing/receiver-lab.md).

From the repository root, enter the NCS v3.4.1 dev shell and build. If already
in an old v3.3.0 shell, use `env -u ZEPHYR_BASE nix develop` instead to avoid
mixing its `ZEPHYR_BASE` with the new toolchain:

```sh
nix develop
export PATH="$PWD/scripts/bin:$PATH"
fw-build-54l15
```

The build produces `build/nrf54l15/le-audio-receiver/zephyr/zephyr.hex`
(cpuapp) and `build/nrf54l15/flpr/zephyr/zephyr.hex` (FLPR). Both images are
required; `fw-flash-54l15` loads and verifies each before resetting the
receiver. Do not flash a receiver image onto the source/HCI XIAO.

Before flashing, run `nix-nrf probes` and compare the live raw DP/AP/FICR
identity and stable USB identity against the **receiver** role in the external
two-XIAO session manifest. Resolve the receiver serial explicitly from that
live session, not from family-only discovery. Start the receiver console
capture described below before invoking the helper, which resets the board:

```sh
FW_NRF54L15_PROBE_SERIAL=RECEIVER_PROBE_FROM_LIVE_SESSION fw-flash-54l15
```

Replace the placeholder with the freshly verified receiver probe serial.
The helper requires this variable; it has no family-based fallback. Capture
the receiver console **before** reset so the boot log is retained. Resolve
its live session-bound USB CDC port (115200 8N1, DTR asserted, RTS deasserted)
instead of assuming a tty number. The [HIL session runner](../scripts/hil-runner.py)
revalidates role identity for its owned actions. For source/HCI board flashing
and controlled attachment, follow the separate [dongle workflow](../dongle/README.md).

Normal flashing does not clear stored settings or bonds. The supported
`bt unpair` receiver shell command clears **all receiver bonds** and returns
to open pairing mode when a pairing reset is needed; it does not selectively
remove one peer. Keep `settings_load()` in firmware. No nRF54L15 recovery guarantee or erase
procedure is provided here.

## Historical nRF5340 procedure (not runnable in current tree)

The following is an archived description of the retired E83 implementation,
not an operative prerequisite for XIAO flashing. Original implementation,
board files, helper, and TCL remain in Git history, not the current tree.
These commands and nRF53 APPROTECT/recovery behavior apply only to that old
nRF5340 setup. **Never apply nRF53 erase, recover, or APPROTECT commands to
an nRF54L15.**

### Legacy nRF5340 developer flashing reference

> **Status: legacy engineering only.** This guide is not general user flashing
> guidance and does not describe a supported final receiver or current release
> asset. The Seeed XIAO nRF54L15 is the sole supported final receiver.

## Hardware

- **SoC**: nRF5340 (dual Cortex-M33)
  - `cpuapp`: application core, 1 MB flash, 512 KB RAM
  - `cpunet`: network core, 256 KB flash, 64 KB RAM
- **Module**: Ebyte E83-2G4M03S-TB (nRF5340 module, no external QSPI flash)
- **Dev board base**: nRF5340DK footprint, custom UART0 pinout (CH340X USB-serial), no QSPI
- **Debug probe**: Raspberry Pi Pico running CMSIS-DAP firmware. The probe is
  identified at flash time by the chip behind it (`nrf-probes --find nrf53`);
  never assume a serial↔board mapping from docs; run `nrf-probes`.

## Build system

Project uses Zephyr sysbuild (multi-image). Two images built:

| Domain | Target | Output |
|--------|--------|--------|
| `le-audio-receiver` | `ebyte_e83_nrf5340/nrf5340/cpuapp` | `build/nrf5340/le-audio-receiver/zephyr/zephyr.{elf,hex}` |
| `hci_ipc` | `ebyte_e83_nrf5340/nrf5340/cpunet` | `build/nrf5340/hci_ipc/zephyr/zephyr.{elf,hex}` |

Sysbuild produces top-level merged hexes at:
- `build/nrf5340/merged.hex`: app core (app image only; no MCUboot)
- `build/nrf5340/merged_CPUNET.hex`: net core (hci_ipc image only; no MCUboot)

`hci_ipc` is marked `BUILD_ONLY TRUE` in `sysbuild.cmake`; it is excluded from
`flash_order` and flashed by the app domain runner instead of by a separate
west domain flash.

## Flash workflow

```
fw-flash-5340
```

This helper resolves the probe at flash time: `scripts/probe-serial.local`
override if present, else `nrf-probes --find nrf53` (auto-detect by target
identity), else OpenOCD auto-detection; it then runs
`west flash --build-dir build/nrf5340 -- --cmd-pre-init="adapter serial <SER>"`.
Flashes both cores in one session.

OpenOCD command constructed by west runner:

```
openocd
  -f interface/cmsis-dap.cfg
  -f target/nordic/nrf53.cfg
  -f boards/ebyte/e83_nrf5340/support/flash_nrf5340.tcl
  -c 'transport select swd'
  -c 'adapter speed 1000'
  -c 'set NET_CORE_HEX {/path/to/build/merged_CPUNET.hex}'
  -c init
  -c targets
  -c check_approtect          # pre-load: recover if APPROTECT locked
  -c 'reset init'
  -c 'flash_west merged.hex'  # cmd-load: flashes both cores
  -c 'reset run'
  -c shutdown
```

`flash_west` proc (in `boards/ebyte/e83_nrf5340/support/flash_nrf5340.tcl`):

1. Flashes app core (`merged.hex`, passed as arg by runner)
2. Programs `UICR.APPROTECT`/`UICR.SECUREAPPROTECT` = Unprotected
   (`0x50FA50FA`) so debug access survives resets (see the [historical APPROTECT](development/receiver-internals.md)
   gotcha: an erased UICR hard-locks the debug AP at every reset)
3. Releases net core from FORCEOFF (`nrf53_cpunet_release`)
4. Switches target to `nrf53.cpunet`, halts, probes flash bank 2
5. Flashes net core (`merged_CPUNET.hex`, from `global NET_CORE_HEX`)
6. Programs net `UICR.APPROTECT` = Unprotected
7. `reset run`: both cores start

`check_approtect` proc: if app core APPROTECT is engaged, runs `nrf53_recover` before
the runner's `reset init`, otherwise a no-op.

## CMake runner registration

The custom board `boards/ebyte/e83_nrf5340/board.cmake` registers OpenOCD as the
flash runner and configures all runner arguments. This replaces the previous
`BOARD_FLASH_RUNNER` CACHE hack and `app_set_runner_args()` macro that lived
in `CMakeLists.txt`.

**board.cmake (cpuapp)** calls `board_set_flasher(openocd)` (not
`board_set_flasher_ifnset`): OpenOCD is the sole flasher for this board. The
runner args (`--config`, `--cmd-pre-init`, `--cmd-pre-load`, `--cmd-load`) are
set directly via `board_runner_args(openocd ...)`. One value comes from
`CMakeLists.txt` as a CMake variable (set before `find_package(Zephyr)`):

- `_NET_CORE_HEX`: derived as `${CMAKE_BINARY_DIR}/../merged_CPUNET.hex`,
  resolving to the sysbuild top-level net core hex.

The probe serial is intentionally NOT a configure-time value (it went stale
whenever probes were replugged); `fw-flash-5340` passes it as an extra
runner arg at flash time.

The cpunet board target does not register a flasher; the app-domain runner
flashes both cores in one OpenOCD session (`BUILD_ONLY TRUE` on hci_ipc in
`sysbuild.cmake`).

Items that remain project-level in `CMakeLists.txt` (sysbuild/project-specific,
not board-specific):

- `_NET_CORE_HEX` path derivation (depends on sysbuild output layout)
- `BOARD_ROOT`: exposes the project's `boards/` dir for custom board discovery

## Board definition (`boards/ebyte/e83_nrf5340/`)

The custom board definition for the Ebyte E83-2G4M03S module now absorbs what
was previously an overlay on the nRF5340DK. The board files are:

| File | Absorbs |
|------|---------|
| `*_cpuapp.dts` | Pinctrl (UART0, I2S0), I2S0 enable, QSPI disable, `i2s-audio` alias, clock config (previously in `boards/nrf5340dk_nrf5340_cpuapp.overlay`) |
| `*_cpunet.dts` | Net core pinctrl, flash partitions, shared RAM layout |
| `board.cmake` | Runner registration (previously the `BOARD_FLASH_RUNNER` CACHE hack + `app_set_runner_args()` macro in `CMakeLists.txt`) |
| `Kconfig.defconfig` | `BT_HCI_IPC` default, heap pool sizing for cpuapp |
| `Kconfig.ebyte_e83_nrf5340` | SoC selection for cpuapp/cpunet |
| `pre_dt_board.cmake` | DTC warning suppression (overlapping unit addresses) |

The `boards/ebyte/e83_nrf5340/support/flash_nrf5340.tcl` (moved from `scripts/`) provides the
`flash_west` and `check_approtect` TCL procs used by the OpenOCD runner.
