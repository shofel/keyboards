// Cantor layer hint — Super+G pops a map of the SYMBOLS layer, auto-hides.
//
// The OS can't see the layer hold itself (OSL sends no USB event), so there is
// nothing to react to: this is a lookup card, not a state display. The grid
// comes from layerData.js, which tools/gen_layer_hint.py generates from
// keymap.c — the same source docs/reference.md is built from.
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import DATA from './layerData.js';

const HOTKEY = '<Super>g';
const HOTKEY_LABEL = 'Super+G';
const AUTOHIDE_MS = 3000;

const ROW_STYLE =
    'font-family: "DejaVu Sans Mono", monospace; font-size: 22px; color: #eceff4;';
const TITLE_STYLE =
    'font-size: 17px; font-weight: 700; color: #e0af68; margin-bottom: 12px;';
const FOOTER_STYLE =
    'font-size: 12px; color: #9aa4b2; margin-top: 12px;';
const PANEL_STYLE =
    'background: rgba(20, 22, 28, 0.92);' +
    'border: 1px solid rgba(140, 150, 170, 0.35);' +
    'border-radius: 16px; padding: 22px 28px;';

const padCell = (glyph, width) => glyph + ' '.repeat(Math.max(0, width - glyph.length));

// Space-pad the glyphs into aligned columns, exactly like render_grid in
// gen_layer_schemes: monospace text, halves separated by a wider gap.
function gridTexts(layer) {
    const rows = layer.rows.map(row => row.map(cell => cell.g));
    const widths = Array.from({length: 12}, (_, c) =>
        Math.max(...rows.map(row => row[c].length)));
    const half = (cells, from) =>
        cells.slice(from, from + 6).map((g, i) => padCell(g, widths[from + i])).join('  ');
    const texts = rows.map(row => `${half(row, 0)}    ${half(row, 6)}`);

    const thumbs = layer.thumbs.map(cell => cell.g);
    const thumbWidth = Math.max(...thumbs.map(g => g.length));
    const thumbHalf = cells => cells.map(g => padCell(g, thumbWidth)).join('  ');
    texts.push(`${thumbHalf(thumbs.slice(0, 3))}    ${thumbHalf(thumbs.slice(3))}`);
    return texts;
}

export default class CantorLayerHintExtension extends Extension {
    enable() {
        this._overlay = null;
        this._hideTimeoutId = 0;
        this._actionId = Meta.KeyBindingAction.NONE;
        this._accelSignalId = 0;
        this._buildOverlay();
        this._grabAccelerator();
    }

    disable() {
        this._ungrabAccelerator();
        if (this._hideTimeoutId) {
            GLib.source_remove(this._hideTimeoutId);
            this._hideTimeoutId = 0;
        }
        if (this._overlay) {
            this._overlay.hide();
            Main.layoutManager.removeChrome(this._overlay);
            this._overlay.destroy();
            this._overlay = null;
        }
    }

    _buildOverlay() {
        const layer = DATA.layers.L_SYMBOLS;
        this._overlay = new St.BoxLayout({
            vertical: true,
            visible: false,
            reactive: true, // click the card to dismiss it
            style: PANEL_STYLE,
        });
        this._overlay.connect('button-press-event', () => {
            this._hide();
            return Clutter.EVENT_STOP;
        });

        const title = new St.Label({text: layer.title, style: TITLE_STYLE});
        this._overlay.add_child(title);
        for (const text of gridTexts(layer))
            this._overlay.add_child(new St.Label({text, style: ROW_STYLE}));
        this._overlay.add_child(new St.Label({
            text: `${HOTKEY_LABEL} or click to dismiss · tap SYM one-shot · hold SYM/Enter momentary`,
            style: FOOTER_STYLE,
        }));

        // Chrome (above windows), but only the card's own rectangle blocks
        // clicks — typing elsewhere passes through, and it stays visible over
        // fullscreen windows.
        Main.layoutManager.addChrome(this._overlay, {trackFullscreen: false});
    }

    _grabAccelerator() {
        try {
            this._actionId = global.display.grab_accelerator(HOTKEY, Meta.KeyBindingFlags.NONE);
        } catch (e) {
            this._actionId = Meta.KeyBindingAction.NONE;
        }
        if (this._actionId === Meta.KeyBindingAction.NONE) {
            Main.notify('Cantor layer hint',
                `Could not grab ${HOTKEY_LABEL} — is another shortcut using it?`);
            return;
        }
        this._accelSignalId = global.display.connect('accelerator-activated',
            (display, actionId) => {
                if (actionId === this._actionId)
                    this._toggle();
            });
    }

    _ungrabAccelerator() {
        if (this._accelSignalId) {
            global.display.disconnect(this._accelSignalId);
            this._accelSignalId = 0;
        }
        if (this._actionId !== Meta.KeyBindingAction.NONE) {
            try {
                global.display.ungrab_accelerator(this._actionId);
            } catch (e) {
                // already gone — nothing to do
            }
            this._actionId = Meta.KeyBindingAction.NONE;
        }
    }

    _toggle() {
        if (this._overlay.visible)
            this._hide();
        else
            this._show();
    }

    _show() {
        this._center();
        this._overlay.show();
        if (this._hideTimeoutId)
            GLib.source_remove(this._hideTimeoutId);
        this._hideTimeoutId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, AUTOHIDE_MS, () => {
            this._hideTimeoutId = 0;
            this._hide();
            return GLib.SOURCE_REMOVE;
        });
    }

    _hide() {
        if (this._hideTimeoutId) {
            GLib.source_remove(this._hideTimeoutId);
            this._hideTimeoutId = 0;
        }
        this._overlay.hide();
    }

    _center() {
        const monitor = Main.layoutManager.primaryMonitor;
        const [, natWidth] = this._overlay.get_preferred_width(-1);
        const [, natHeight] = this._overlay.get_preferred_height(-1);
        const width = Math.min(natWidth, monitor.width - 48);
        const height = Math.min(natHeight, monitor.height - 48);
        this._overlay.set_size(width, height);
        this._overlay.set_position(
            monitor.x + Math.round((monitor.width - width) / 2),
            monitor.y + Math.round((monitor.height - height) / 2));
    }
}
