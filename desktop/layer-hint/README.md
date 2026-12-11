# Cantor layer hint (GNOME Shell extension)

`Super+G` pops a small centered card with the SYMBOLS layer grid; it auto-hides
after 3 s, and `Super+G` or a click on the card hides it immediately.

The OS cannot see a layer hold itself (an OSL switch sends no USB event), so
the overlay is a lookup card, not a live state display. The grid is generated
from `keymap.c` by `tools/gen_layer_hint.py` — the same source
`docs/reference.md` is built from — so it cannot drift from the firmware
(`make test` checks it).

## Files

- `extension.js` — the extension: grabs the accelerator, shows/hides the card.
- `layerData.js` — GENERATED, do not edit; rerun `make gen-docs` after keymap
  changes.
- `metadata.json` — extension metadata.

## Install (per user, no root)

```sh
make layer-hint-install
gnome-extensions enable cantor-layer-hint@shofel
```

On NixOS with home-manager, [nix/cantor-layer-hint.nix](../../nix/cantor-layer-hint.nix)
installs the same files and enables the extension declaratively — see its
header comment for wiring.

The first install needs a GNOME Shell restart (log out/in once) before the
extension is discoverable; afterwards toggling needs no restart. To disable:
`gnome-extensions disable cantor-layer-hint@shofel` — to remove, delete
`~/.local/share/gnome-shell/extensions/cantor-layer-hint@shofel/`.
