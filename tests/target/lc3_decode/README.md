# CPUAPP independent decoder diagnostic (PB-044)

This single-image diagnostic links the real production decoder and installed
liblc3. It embeds six complete sealed streams: guarded impulse, full-level 1 kHz
and 16-LSB 1 kHz, each at both corpus profiles. No Bluetooth, I2S, volume, ASRC or
FLPR application runs. It does not drive the DAC.

Build from the pinned NCS shell with a fresh build directory and nonce:

```sh
west build --no-sysbuild -b xiao_nrf54l15/nrf54l15/cpuapp \
  tests/target/lc3_decode -d /absolute/new-build -- \
  -DLC3_DIAG_NONCE=FRESH_32_LOWERCASE_HEX_DIGITS
```

`scripts/lc3_decode_embed.py` verifies the sealed corpus and emits only frozen raw
frames into build output. It never encodes or regenerates expected PCM. The
diagnostic exports every mono S16 word with frame ordinal and CRC32, checks mono
duplication on target, and publishes exact decoded/PLC/error counts. Comparison
against full-block reference PCM happens on the host without fitted shift/gain.

**The following owner replaces CPUAPP firmware and resets the selected board.**
Use only an authorized Nordic lab board, fresh `nix-nrf probes` discovery and the
reviewed nix-nrf-dev flash helper. Do not use board auto-recovery or infer an
existing receiver/source role from probe family.

```sh
python3 scripts/lc3_target_run.py --execute \
  --probe EXPLICIT_SERIAL_FROM_LIVE_DISCOVERY \
  --build /absolute/new-build \
  --flash-helper /configured/nix-nrf-dev/tcl/nrf54l_flash.tcl \
  --output-root /existing/external/root --run-id UNIQUE_RUN_ID
```

The owner resolves matching live USB/UART identity, retains six raw DP/AP/FICR
and USB checkpoints, opens UART before flash, byte-verifies the image, validates
fresh nonce/frame order/checksums/counts, closes owned resources and seals flat
evidence. Numerical failure is retained separately from successful capture.
The diagnostic image remains installed; later streaming requires fresh identity
and role provisioning. Do not infer HCI or receiver capability from old sessions.

`scripts/lc3_target_results.py` can analyze a retained transcript. Parser success
does not establish physical execution provenance; that belongs to the run owner.
Tests in `scripts/test_lc3_target_results.py` challenge nonce, replay, truncation,
event order, checksum/word extent and fault counts with actual encoded bytes.

These selected CPUAPP results do not close the complete custom corpus, full LC3
conformance, RF, I2S/analog, presentation or release acceptance.

Opt-in private SQAM generation, native scoring and the finite 18-image physical
matrix are described in `docs/testing/private-sqam-decoder.md`. Private selection
does not replace the default six-case frozen diagnostic or its reference corpus.
