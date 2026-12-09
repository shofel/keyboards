#!/usr/bin/env python3
"""Generate the trainer's position model from firmware, never from a copied grid."""
import argparse
import difflib
import hashlib
import json
from pathlib import Path

import gen_layer_schemes as schemes

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "apps/ru-trainer/layout.json"


def generate():
    source = schemes.KEYMAP.read_text()
    layers = dict(schemes.extract_layers(source))
    keys = []
    for index, (base, target) in enumerate(zip(layers["L_BOO"], layers["L_RU_OPT"])):
        boo, ru = schemes.glyph(base), schemes.glyph(target)
        keys.append({"index": index, "boo": boo, "ru": ru,
                     "letter": ru in schemes.CYR.values(),
                     "simulatable": ru in schemes.CYR.values() and len(boo) == 1 and boo != "·"})
    return json.dumps({"source": "layouts/split_3x6_3/shofel/keymap.c",
                       "sha256": hashlib.sha256(source.encode()).hexdigest(),
                       "keys": keys}, ensure_ascii=False, indent=2) + "\n"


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
