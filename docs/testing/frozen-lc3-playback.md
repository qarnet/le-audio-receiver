# Frozen LC3 source playback (PB-047)

This is the finite-source and receive-accounting contract. Real socket regression
and encoded endpoint-profile tests are not physical RF acceptance. Initial fresh
physical content witnesses and a maintained run owner exist. The receiver
summary checks still need a fresh hardware run. Measuring the effect of tracing
on the receiver remains open (PB-047).

## Offline selection

No Windows, native encoder, D-Bus or hardware is needed to verify a selection:

```sh
python3 scripts/bap_central.py --mono \
  --corpus-source syn.impulse_480samples_at \
  --corpus-profile 7p5ms --corpus-verify-only
python3 scripts/bap_central.py --stereo \
  --corpus-route distinct_lr --corpus-profile 10ms --corpus-verify-only
```

The source and reference inventories are verified before device actions.
Mono requires one indexed `--corpus-source`; Mode A/B require an indexed
`--corpus-route`. No mode flag selects Mode A, `--mono` selects mono, and
`--stereo` selects Mode B. Profiles are 10 ms/120 octets and 7.5 ms/90 octets
per channel. Source data remains read-only.

## Submission contract

Actual playback additionally requires a new absolute external
`--corpus-evidence` directory and the existing session-bound lab HCI attachment
and process-containment workflow. Never select a host adapter, tty or probe by
cached index. A board holding a CPUAPP diagnostic image must be deliberately
reprovisioned under fresh identity before acting as HCI central.

- Validate actual codec/configuration/QoS, channel allocation and acquired MTU.
  Re-read current public transport properties before first write.
- Configure the endpoint for the selected profile, including its real interval
  and per-mode SDU size. Existing sine defaults remain unchanged.
- Send each complete SDU atomically; short write or per-stream failure rejects
  the event. Mode A records partial submission truthfully and stops both streams.
- EOF occurs at the indexed frame count. `--duration` does not truncate, extend
  or loop the corpus. No release-tail frames or encoder fallback are generated.
- Own duplicate socket descriptors, leave caller blocking flags unchanged, and
  stop/join before release or endpoint clear. Cancellation is not completion.
- The one-second per-write and whole-run bounds are resource-ownership budgets,
  not product deadline, RF delivery or presentation bounds.

`intent.json` records the complete intended sequence, source/profile hashes,
transport properties and nonce. `submission.jsonl` records actual per-stream
write outcomes and Linux monotonic timestamps. `result.json` records completed
events, per-stream submissions and failures. Missing terminal evidence or failed
publication cannot be accepted as complete submission.

**Source submission is not peer delivery.** Physical acceptance must independently
observe received bytes, sequence and fresh session identity, account for missing
first/last events and preserve frozen RF gates. It must not infer a healthy
decoder, I2S/analog output or presentation latency from this ledger.

## Regression

```sh
python3 -m unittest discover -s scripts -p test_bap_central_corpus.py -v
python3 -m unittest discover -s tests/unit/bap_central_endpoint -p 'test_*.py'
python3 -m unittest discover -s tests/unit/bap_central_session -p 'test_*.py'
python3 -m unittest discover -s scripts -p test_lc3_delivery.py -v
python3 -m unittest discover -s scripts -p test_lc3_rtt.py -v
```

Real local datagrams verify both profiles and all modes, frame order, finite EOF,
caller socket survival, partial Mode A failure, cancellation, backpressure and
existing evidence preservation. Resource-failure controls verify failed thread
start and cleanup continuation. Encoded endpoint tests verify profile/QoS
responses and admission; they do not replace a live BlueZ or physical peer run.

## Receive observation and content accounting

Acceptance-only receiver builds enable `CONFIG_HIL_LC3_SDU_TRACE`. Ordinary builds
leave it disabled. The physical observer copies admitted raw SDUs without adding
headers to LC3 data. A bounded nonce-owned episode emits whole nonblocking RTT
records with CRC-protected metadata and payload; dropped, oversize and expired
episodes cannot become accepted exports. UART supplies episode begin/end totals.
The current trace build has little RAM headroom; this is not authority to reduce
production buffers, stacks or supported geometry.

Build the diagnostic images in a new directory from the pinned development shell.
This command only builds the images.

```sh
west build -b nrf54l15dk/nrf54l15/cpuapp -d /absolute/new-trace-build -- \
  -DCONFIG_USE_SEGGER_RTT=y -DCONFIG_HIL_LC3_SDU_TRACE=y
```

Check the receiver's resolved `.config` for both options. The CPUAPP ELF must
export `_SEGGER_RTT` and `__wrap_audio_stream_session_recv`. At `7f2777d`
the linker reported 163,572 of 163,840 RAM bytes in use. The 268-byte margin
only describes static allocation. Measure stack use and tracing overhead on
the bound hardware before drawing runtime conclusions.

`--corpus-barrier` keeps the finite source waiting after transport acquisition.
The run owner must finish HCI attachment identity checks before taking the
receiver probe for RTT, arm the receiver with the fresh source nonce, then publish
the matching barrier acknowledgement. RTT and identity scanning cannot own one
CMSIS-DAP probe concurrently. Release RTT before post-run identity checks.

`scripts/lc3_rtt.py` owns a bounded OpenOCD process and loopback-only RTT socket.
GDB/telnet and network Tcl command servers remain disabled. A parent-owned stdin
Tcl pipe accepts only the owner's fixed shutdown packet, letting OpenOCD leave its
event loop without interrupting USB transactions with a signal. Capture does not
halt or reset the target. Output and logs are exclusive, existing evidence is not overwritten,
startup failure closes owned resources, and deadline/EOF/overflow are failures.
Overflow retains the bounded received prefix rather than silently dropping all
bytes in the final chunk. Each owner is single-use.

`scripts/lc3_delivery.py` validates the complete intended and submitted sequence
against actual received payloads. Linux HCI TX packet sequence and receiver ISOAL
SDU sequence are not equal numbering domains. Unique complete payload occurrences
identify logical source indices; the observed receiver sequence/index relation is
then checked. Missing first, interior and last events keep the original intended
denominator. Repeated identical payloads are explicitly ambiguous, not uniquely
identified by hashing or guessed sequence offsets. `noise_vs_envelope` selects
existing sealed noise/envelope cases for this transport witness without changing
the corpus inventory.

Short fresh content witnesses covered mono, Mode A and Mode B at both profiles.
One 10 ms Mode A run retained two right-stream omissions; no lossless claim or
frozen transport waiver follows. Detailed progress and external evidence paths
remain in PB-047. These observations prove neither decoded PCM nor physical I2S,
analog output, presentation timing, full codec conformance or release readiness.

## Maintained physical content owner

`scripts/lc3_radio_run.py` accepts an immutable session manifest, its exact fixture
and binding, an already-provisioned trace receiver sysbuild, and the HCI source
build. It revalidates both boards, opens receiver UART before reset, byte-verifies
CPUAPP/FLPR/HCI images, resets their declared roles, resolves `_SEGGER_RTT` from
the exact receiver ELF, and performs the arm/capture/submission handshake. It
retains six fresh dual-probe/USB checkpoints and closes RTT before post-run checks.
It does not flash, erase or choose board roles.

The command below resets both declared boards and starts RF transmission. Run only
with reviewed bindings, supported lab boards and the declared safe audio path:

```sh
python3 scripts/lc3_radio_run.py --execute \
  --session-manifest /absolute/external/session/devices.json \
  --binding tests/hil/fixture-xiao-source.local.example.json \
  --receiver-build /absolute/external/trace-receiver-build \
  --source-build build/dongle \
  --output-root /existing/external/output --run-id UNIQUE_RUN_ID \
  --profile 10ms --mode stereo_a
```

System-manager containment runs the session-bound HCI helper as the ordinary user
with bounded lifetime and control-group cleanup. Cancellation preserves incomplete
evidence, closes the console/probe and stops the owned service. Prior output roots
are not reused. A recursive `evidence-seal.json` hashes stopped raw data, child
attachment evidence and source ledgers, rejects symlinks/non-regular files, and is
reloaded and verified. The existing flat child HIL manifests remain intact.

`delivery.json` separates `content_mapping_passed` from `complete_delivery`.
The checker verifies source IDs, per-channel payload hashes, frame duration,
event counts and the nonce against the selected corpus and writer journal.
Each write must have a JSON boolean success value and no error. Missing
events stay in the ledger even when delivery meets the transport floor.
The writer checks the negotiated LC3 channel allocation, profile, QoS interval,
SDU size and write MTU before sending. Mode A requires two distinct sockets:
duplicating a descriptor cannot supply the second channel. When the receiver
arm barrier is active, the central reads the transport properties again after
the wait.

Replay checks the recorded transport configuration and the Linux monotonic
write times. Both Mode A writes share one scheduled target. Each write must
start at or after its target and the previous return, and finish at or after
its start. These checks do not set a jitter limit or measure controller time.

For each missing source index, `losses` reports `invalid`, `empty` or
`no_callback` using the stream's observed sequence offset. `no_callback`
means no corresponding record in the capture; it does not identify where
the loss occurred. `outside_extent_faults` lists invalid or empty callbacks
before or after the mapped source range. They cannot fill a missing index.

Duplicate JSON keys invalidate the intent, submission journal or terminal
report. The runner requires one UART begin marker followed by one end
marker on another line. It rejects mixed UART and RTT data records rather
than discarding the UART records when combining the two captures.

After saving the mapping, the runner records `receiver_transport` in
`result.json`. It checks the raw UART log for warnings and requires a matching
arm before the dump and before each slot's teardown summary. The existing HIL checks apply
the valid-delivery floor, PLC ceiling and error counters. The runner also
compares each slot's valid count with the number of mapped payloads. Audio
counters reset after the first disable, so the second Mode A summary can
legitimately report zero decoded frames.

A failed receiver check returns nonzero and preserves the completed capture
and its violations. Zero exit allows some missing events within the frozen
limits. Check `complete_delivery` for lossless delivery in this run.
`accepted` stays false pending separate tracing and runtime qualification.

Optional `--logic-driver fx2lafw:conn=BUS.ADDRESS` adds a bounded passive window on
the freshly resolved known analyzer. The owner requires one matching `0925:3881`
USB device, records stable USB path before/after, captures D0-D3 at nominal 12 MS/s,
and retains the original archive plus decoded word positions. `--logic-samples`
allows 1,200,000 to 6,000,000 samples (100 to 500 ms), an ownership/resource bound,
not a whole-stream acceptance window. No pins are driven or wiring changed.

See [independent I2S extraction](independent-i2s-words.md). Geometry/content
extraction is not expected-output equality or a fresh wire nonce. These separate
results remain false/unproved in the run report even when RF content mapping passes.
