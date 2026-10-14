#!/usr/bin/env python3
"""Generate independent volume/ASRC words without running production code."""

from pathlib import Path
import importlib.util
import random
import sys

scripts = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location(
    "word_oracle", scripts / "audio_word_oracle.py"
)
if spec is None or spec.loader is None:
    raise RuntimeError("independent word oracle cannot be loaded")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)

lines = [
    "/* Independent authored-input and rational-output vectors. */",
    "struct word_block { unsigned frames, produced; int ppm;",
    "unsigned volume; bool muted; const int16_t *input, *expected; };",
    "#define WORD_BLOCKS 8",
]
for frames in (360, 480):
    rng = random.Random(48013)
    signal = [
        (rng.randrange(-32768, 32768), rng.randrange(-32768, 32768))
        for _ in range(frames * 8)
    ]
    # Include exact negative division and saturation-limit witnesses, not only
    # random values that may miss a sign/rounding mutation.
    for i in range(8):
        signal[i * frames : i * frames + 4] = [
            (-1, 1),
            (-255, 255),
            (-32768, 32767),
            (12345, -23456),
        ]
    gains = (255, 128, 0, 255, 195, 1, 254, 255)
    mutes = (False, False, False, True, False, False, False, False)
    corrections = (0, -2000, 2000, -1, 0, 500, -500, 2000)
    blocks = [
        {"frames": frames, "ppm": ppm, "volume": gain, "muted": mute}
        for ppm, gain, mute in zip(corrections, gains, mutes)
    ]
    expected, extents = model.predict(signal, blocks, 48000, 47619)
    rows = []
    for i, (block, extent) in enumerate(zip(blocks, extents)):
        source = signal[i * frames : (i + 1) * frames]
        start = extent["first_output_frame"]
        output = expected[start : start + extent["output_frames"]]
        for name, data in (("input", source), ("expected", output)):
            flat = [str(value) for frame in data for value in frame]
            lines.append(
                f"static const int16_t w{frames}_{i}_{name}[] = {{"
                + ",".join(flat)
                + "};"
            )
        rows.append(
            f"{{{frames},{len(output)},{block['ppm']},{block['volume']},"
            + ("true" if block["muted"] else "false")
            + f",w{frames}_{i}_input,w{frames}_{i}_expected}}"
        )
    lines.append(
        f"static const struct word_block w{frames}[] = {{" + ",".join(rows) + "};"
    )
Path(sys.argv[1]).write_text("\n".join(lines) + "\n")
