# Receiver build and contributor checks

Paths are relative to the repository root. See [agent guidance](../../AGENTS.md)
and [lab authorization](../testing/receiver-lab.md) before any device work.

## Verify the SDK

Use the trusted project shell from the root (`env -u ZEPHYR_BASE nix develop`).
Use direnv only for an already approved environment. The pinned west wrapper
can bootstrap missing dependencies. Stop before invoking it if installation
would be needed and has not been approved. The shell scopes toolchain setup
to west; a working host compiler does not verify the firmware toolchain.

Check `flake.nix`, `flake.lock` and `.github/workflows/firmware-build.yml`.
The default workspace is `$HOME/ncs/v3.4.1`; adjust `sdk` for a verified
custom installation. Run these checks in a subshell and stop on failure:

```bash
(
  set -eu
  sdk="$HOME/ncs/v3.4.1"
  test "$ZEPHYR_BASE" = "$sdk/zephyr"
  test "$(git -C "$sdk/nrf" rev-parse HEAD)" = b20f8619ba9a5530f8c34b0a130d829947cfe55d
  test "$(git -C "$sdk/zephyr" rev-parse HEAD)" = 33fa6a7aac6a4401d16a67cb9f27a3483fa02dd6
)
```

Verify bundle `8285d8ad56` (GNU 14.3 ARM/RISC-V, Zephyr SDK 1.0.1)
against the selected toolchain and build metadata. Never mix v3.3.0
historical evidence or headers into current builds. Inspect installed
source, not web snippets. From the verified SDK root:

```bash
rg -n '^(menu)?config FOO\b' nrf zephyr modules -g 'Kconfig*'
rg -in 'lte modem' nrf -g 'Kconfig*'
```

Replace the example symbol or topic. Read dependencies, defaults and help.
Inspect bindings under `{zephyr,nrf}/dts/bindings/` and module bindings,
API declarations and Doxygen under `zephyr/include/zephyr/` and `nrf/include/`,
and examples in `{nrf,zephyr}/samples/`. Report missing definitions.
For each configured image inspect `zephyr/.config`, `zephyr/zephyr.dts`
and `zephyr/include/generated/zephyr/{autoconf.h,devicetree_generated.h}`.

## Build from the repository root

```bash
export PATH="$PWD/scripts/bin:$PATH"
fw-build-54l15
fw-build-hil-source-54l15
fw-build-dongle
```

Receiver DK target with XIAO overlay builds CPUAPP and FLPR into
`build/nrf54l15/`; standalone XIAO source uses DK target and direct GRTC,
building a single CPUAPP image at `build/hil-source-nrf54l15/zephyr/zephyr.hex`.
The Linux HCI role uses XIAO target, SDC and one CPUAPP image at
`build/dongle/zephyr/zephyr.hex`. These are separate sequential roles for
the second XIAO. Rebuild pristine after configuration or overlay changes.
Never use deleted E83 or nRF5340 receiver helpers as active build gates.

## LSP (clangd) setup

clangd parses each tree through per-image `compile_commands.json` symlinks
(clangd closest-ancestor discovery) plus `--query-driver` in the launch
command. Only query trusted compiler paths from inspected databases.
OpenCode expands `{env:HOME}` in `opencode.json` for the default
`$HOME/ncs/toolchains/` layout. Check the effective launch command against
the actual driver paths, especially for custom installs. The SDK reference
assumes the default workspace; `../nix-nrf-dev` assumes a sibling checkout.
If missing or different, use the verified local SDK and the dependency
revision from `flake.lock`, not an arbitrary checkout.

- Links are created two ways: (a) `file(CREATE_LINK)` in each app
  CMakeLists at every configure (root receiver link guarded on
  `CONFIG_SOC_NRF54L15` so only nRF54L15 owns the root; `src/flpr`,
  `hil/source/app` emits `hil/source/`, `dongle/hci_uart`,
  `tests/bsim`, `tests/bsim/client`), and (b)
  `scripts/gen-lsp-links.sh` for the links CMake cannot own
  (`tests/unit` and the BSim out-of-tree builds; also repairs dangling
  links). Run `bash scripts/gen-lsp-links.sh --check` to inspect. Read the
  report: missing build outputs can produce `BROKEN` or `SKIP` even when
  the script exits successfully.
- clangd must be launched with `--query-driver` covering the Zephyr SDK
  compilers and the Nix host gcc wrapper; the repo `opencode.json` ships
  this for opencode sessions. Without it, cross-target parses pick up
  host glibc (`'gnu/stubs-32.h' file not found`) and native_sim/BSim
  files get no builtin headers.
- The root `.clangd` deliberately has NO `CompilationDatabase` pin and
  NO `Add: --target`: a root pin would override per-tree discovery, and
  a repo-wide ARM target breaks BSim/native_sim host parses. Do not
  re-add either.
- After `--pristine` rebuilds the link files are re-created at configure
  time (seconds); BSim links refresh via `scripts/gen-lsp-links.sh` or
  the next `bsim-stage1-run.sh` configure.

After checking the database for each image, set `TRUSTED_COMPILER` to
its exact driver and `SOURCE_FILE` to a matching source (e.g. `src/main.c`):

```bash
clangd --query-driver="${TRUSTED_COMPILER:?}" --check="${SOURCE_FILE:?}"
```

Expect zero real diagnostics. Inspect the complete output; `tweak:` and
`SwapBinary` check-mode artifacts are not source diagnostics.

## Warning policy

Compiler warnings and Kconfig "assigned value but got" warnings are hard errors:
fix the source or suppress with a recorded reason. Boot-time `LOG_WRN` and
openocd/flashing warnings are treated the same — don't normalize noise.

Current NCS v3.4.1 `native_sim` host-only builds emit one CMake product-support
notice from `nrf/cmake/device_support.cmake:34`: `SoC native is not supported by
this release.` This does not apply to physical SoC builds and is not a compiler
or Kconfig warning. Retain the raw notice; never make this a general warning
waiver. Native fake-entropy banners are test-only, not a reason to change
production entropy configuration. At the 2026-09-25 checkpoint, physical receiver, standalone source, and
HCI builds had no compiler or Kconfig warnings after disabling the verified
unused deprecated `NRF_PLATFORM_LUMOS` alias in each target. Historical NCS
v3.3.0 informational `__ASSERT()` and documented watchdog no-sources diagnostic
(wdt30/wdt31 disabled with SDC) remain historical, not current warning
exceptions; check `STATUS.md` "Build warning diagnostics" for older logs.
Historical nRF5340 ISO experimental symbols, SW Split low-latency-policy gap,
and dual-target watchdog tradeoff are not current receiver exceptions.
Diagnose new warnings; do not suppress them by citing an obsolete target.

NCS v3.4.1 Zephyr `CMakeLists.txt:2356-2359` intentionally emits
`__ASSERT() statements are globally ENABLED` when `!CONFIG_TEST &&
CONFIG_ASSERT && !CONFIG_FORCE_NO_ASSERT`. All three physical development/
acceptance images intentionally enable assertions for fault guards; their build
logs retain this exact CMake informational configuration diagnostic. This
current source-checked condition also occurred in old builds, but is not a
blanket reuse of a historical waiver. It is neither a compiler/Kconfig warning
nor the host-only unsupported-SoC notice. Do not disable assertions to quiet it,
filter the log, or grant a general CMake warning waiver. Inspect and resolve
any other CMake warning separately.

Receiver-only TX-notify workqueue disposition (2026-09-28): this supersedes
the clean receiver checkpoint above. The
nRF54L15 board conf deliberately selects NCS v3.4.1's experimental
`CONFIG_BT_CONN_TX_NOTIFY_WQ=y` with stack 1536 and priority 8 to isolate
the observed BT RX/sysworkq teardown dependency. Keep
`CONFIG_WARN_EXPERIMENTAL=y` so the exact
`warning: Experimental symbol BT_CONN_TX_NOTIFY_WQ is enabled.` remains
visible in receiver build logs. This is a target-specific, evidence-backed
experimental configuration choice, not a generic warning waiver; compiler,
assigned-value, runtime, and unrelated build warnings remain errors. See
`docs/development/nrf54l15-tx-notify-workqueue-results-20260928.md`.

### Simulator crypto build warning disposition (2026-10-03)

Cold hosted BSim requires the PHY's NtNcable/Magic models and the ELF32
`libCryptov1.so` peer library, not only static PHY dependencies. Shared source
and real loader/API readiness helpers enforce this before simulation. The
vendor-modified OpenSSL archive is hash-pinned and built with visible output
and `-Werror`; three exact file/hash diagnostic exceptions are recorded in
`docs/development/nrf54l15-ci-crypto-closure-results-20261003.md`. They are
separate from the original five BabbleSim component exceptions, not a general
warning waiver or production crypto qualification. SDK source/archive files
remain unpatched. RealEncryption remains enabled and strict oracles unchanged.

## Style rule: no em dashes in user-facing documentation

User-facing documentation must not contain the Unicode em dash (U+2014).
Rewrite em dashes with commas, parentheses, colons, semicolons, or separate
sentences, preserving meaning and formatting (links, tables, code spans,
numeric ranges, and warning strength).

User-facing scope: `README.md`, `docs/product/README.md`, every
`docs/product/backlog/**/*.md` task file, and the public docs listed in the
README Documentation table (`docs/user-guide.md`,
`docs/supported-sources.md`, `docs/linux-le-audio-host-setup.md`,
`docs/bluetooth-adapter-evaluation.md`, `docs/hardware-wiring.md`,
`docs/known-limitations.md`, `docs/technology/nrf5340.md`,
`docs/technology/nrf54l15.md`, `docs/flashing.md`), plus
`release/flashing/*.md`.

Internal and historical contributor docs (for example `docs/development/`,
`docs/testing/`, `STATUS.md`) are outside this style rule unless explicitly
requested.
