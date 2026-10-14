# Independent output words and raw I2S extraction (PB-048)

These tools prepare independent arithmetic and exact wire-content comparison.
They do not establish fresh harness identity, complete physical output, controller
correctness, analog qualification or presentation timing. PB-048 dependencies and
acceptance remain owned by the backlog.

## Independent expected arithmetic

`scripts/audio_word_oracle.py` consumes independently generated or authored stereo
S16_LE PCM and an explicit block/control history. It applies integer volume with
truncation toward zero, then uses global rational source coordinates for linear
interpolation. Nominal and signed-ppm rate increments are quantized independently
to the public Q32 contract; sample rounding uses nearest with half ties away from
zero. It never imports DUT phase/state or copies observed DUT output as expected PCM.

Input history has exactly these fields:

```json
{
  "schema_version": 1,
  "input_kind": "authored_pcm",
  "input_sha256": "SHA256_OF_INPUT_PCM",
  "input_rate": 48000,
  "output_rate": 47619,
  "blocks": [
    {"frames": 480, "ppm": 0, "volume": 255, "muted": false}
  ]
}
```

Every input frame must belong to exactly one block. Each volume/mute value must
describe the snapshot actually applied before ASRC, not requested state or later
getter readings. Each ppm value conditions arithmetic on that input; it does not
prove the controller selected the right correction. Missing/extra history, wrong
input hash, unknown fields and invalid values fail before evidence creation.

```sh
python3 scripts/audio_word_oracle.py \
  --input /absolute/external/independent.pcm \
  --history /absolute/external/history.json \
  --output /absolute/external/new-expected-directory
```

The output directory must be new. `expected.pcm` contains only rendered ASRC words.
`expected.json` records input/hash/history and exact per-block output extents.
Startup silence, repeated I2S submissions, failed writes, underrun rearming and
stop/reopen boundaries need separate sink timeline evidence; they are not invented
from this cold arithmetic job. Independently encoded LC3 reference PCM also needs
its declared permitted decoder-difference treatment before a physical word verdict.

## Real production pipeline witness

`tests/unit/audio_word_pipeline/` executes unmodified production volume, sink,
ASRC, offload manager, FLPR processor, fixed-rate converter and actuator. Real VCP
state callbacks receive test events; actual live driver-owned submitted words are
compared against authored-input/rational-output vectors. The in-process remote
endpoint is not physical FLPR or shared-memory/IPC evidence.

Cases cover distinct channels, signed division witnesses, zero/partial/unity gain,
mute/unmute, signed ppm, 480-frame remote timeout/invalid-state fallback and recovery,
360-frame CPU fallback, and stop/reopen cold continuity. The first rendered block
uses the sink's actual zero-ppm startup policy. Existing PB-045 witnesses remain
unchanged; this adds real volume-to-sink composition.

```sh
# Enter the pinned NCS development shell first. BUILD_DIR must be a new external
# directory under an existing reviewed parent, or a normal local build directory.
west build --no-sysbuild -b native_sim/native/64 \
  tests/unit/audio_word_pipeline -d "$BUILD_DIR"
"$BUILD_DIR/zephyr/zephyr.exe"
```

The repository inventory discovers this as an exec-only suite. No new production
configuration, volume behavior, frame support or frozen baseline is selected.

## Original raw capture extraction

`scripts/i2s_words.py` reads one original sigrok version-2 archive with one-byte
logic samples and a declared exact capture sample count. It rejects duplicate or
unexpected members, missing/reordered chunks, unsupported format and extent drift.
Every complete halfword must contain exactly 16 BCLK rises. Reconstruction preserves
standard I2S's one-bit delay, signed 16-bit words, channel order and raw sample indices.
Only capture-edge partial/unpaired words are excluded, with explicit counts.
WS may change at either clock edge, as permitted by NXP UM11732 section 3.2;
a sampled-high WS transition is not rejected as a format fault.

```sh
python3 scripts/i2s_words.py \
  --capture /absolute/external/original.sr --samples 1200000 \
  --bclk 0 --ws 1 --data 2 \
  --expected /absolute/external/expected.pcm \
  --output /absolute/external/new-word-directory
```

Channel indices must come from fresh declared/observed wiring, not assumed USB or
probe order. This command performs no hardware actions. Expected words are optional
for geometry-only diagnosis. With expected words, it requires one unique exact
whole-window frame alignment; no gain fitting, per-window resynchronization or
time warping. Repeated silence is ambiguous and cannot identify a unique occurrence.

This is a selected-window comparison, not proof that all intended output arrived.
Valid stale captures can still decode; fresh wire identity and declared interval
accounting are separate mandatory upper boundaries. Nominal analyzer sample rate
does not establish calibrated ppm or source-to-output presentation time.

## Public-boundary controls

```sh
python3 -m unittest discover -s scripts -p test_audio_word_oracle.py -v
python3 -m unittest discover -s scripts -p test_i2s_words.py -v
# Explicit installed-tool cross-check, not a silent skip or default CI dependency:
python3 scripts/test_i2s_words.py --sigrok-crosscheck
```

Tests use independently constructed encoded waveforms/archives, hand-derived
arithmetic, actual CLI execution and real evidence files. They cover signed
rounding, mute transition history, partition invariance, identity/extent rejection,
existing evidence preservation, interior missing/extra clocks, flat/swapped wires,
valid-geometry channel/content corruption, repetition and ambiguous alignment.
The explicit cross-check roundtrips real installed sigrok archive emission and
verifies original samples and decoded words. It does not validate a physical capture.

Current direct UDA1334-to-UCA222 wiring stays unchanged. These digital tools neither
require an attenuator nor qualify absolute analog headroom.
