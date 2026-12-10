#!/usr/bin/env python3
"""Generate the GNOME layer-hint extension's data module from keymap.c.

The overlay must never drift from the firmware, so it reuses
gen_layer_schemes' parser and glyph map instead of copying any grid --
same discipline as gen_trainer_layout.py.
"""
import argparse
import difflib
import json
from pathlib import Path

import gen_layer_schemes as schemes

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "desktop/layer-hint/layerData.js"
LAYERS = ["L_SYMBOLS"]  # v1 scope; add a layer name here to ship another map

# Visual class per cell: "key" normal, "trans" no key (XX), "held" transparent
# to lower layer (__), "layer" the layer's own activation key.
LAYER_KEYS = {"KK_SYMBO"}


def cell(token):
    if token == "XX":
        kind = "trans"
    elif token == "__":
        kind = "held"
    elif token in LAYER_KEYS:
        kind = "layer"
    else:
        kind = "key"
    return {"g": schemes.glyph(token), "k": kind}


def generate():
    source = schemes.KEYMAP.read_text()
    layers = dict(schemes.extract_layers(source))
    out = {}
    for name in LAYERS:
        tokens = layers[name]
        out[name] = {
            "title": schemes.layer_title(name),
            "rows": [[cell(t) for t in tokens[r * 12:(r + 1) * 12]] for r in range(3)],
            "thumbs": [cell(t) for t in tokens[36:42]],
        }
    body = json.dumps({"layers": out}, ensure_ascii=False, indent=2)
    return ("// GENERATED from layouts/split_3x6_3/shofel/keymap.c by tools/gen_layer_hint.py\n"
            "// — edit the keymap, then run `make gen-docs`. Do not edit by hand.\n"
            f"export default {body};\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    expected = generate()
    if args.check:
        actual = OUTPUT.read_text() if OUTPUT.exists() else ""
        if actual != expected:
            print("".join(difflib.unified_diff(actual.splitlines(True), expected.splitlines(True),
                                               fromfile=str(OUTPUT), tofile="firmware-derived")))
            return 1
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
