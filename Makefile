.SILENT:

MAKEFLAGS += --no-print-directory

QMK_USERSPACE := $(patsubst %/,%,$(dir $(shell realpath "$(lastword $(MAKEFILE_LIST))")))
ifeq ($(QMK_USERSPACE),)
    QMK_USERSPACE := $(shell pwd)
endif

QMK_FIRMWARE_ROOT = $(shell qmk config -ro user.qmk_home 2>/dev/null | cut -d= -f2 | sed -e 's@^None$$@@g')

# Convenience targets — build and flash the Cantor keymap.
.PHONY: build flash test test-oneshot test-leader-fsm test-compose test-schemes test-schemes-unit test-leader-prefix test-typing-corpus test-keylog test-ru-layout lint-leader test-layer-hint layer-hint-install gen-docs corpus corpus-ru

build:
	qmk compile -kb cantor -km shofel

# Flash one half. The Cantor is a split: whichever half is on USB is the one
# flashed, so run this once per half, connected directly rather than over TRRS.
#
# Enter the bootloader with the boot combo — all three thumb keys of that half
# (boot_combo_left / boot_combo_right in keymap.c). A half with no firmware
# can't run the combo; hold BOOT0 while plugging in USB instead.
#
# Start this first and enter the bootloader after: it polls (FLASH_TIMEOUT)
# instead of needing the device up front, which used to mean racing the reset
# against a ~40s compile. Retries cover the STM32 occasionally enumerating with
# a broken descriptor set. A retry rewrites the whole image, so a half-written
# flash from an interrupted attempt is recovered rather than compounded.
FLASH_TIMEOUT ?= 120

flash: build
	@test -n "$(QMK_FIRMWARE_ROOT)" || { echo "qmk_firmware not configured: qmk config user.qmk_home" >&2; exit 1; }
	echo "Enter the bootloader on the half to flash — boot combo, or BOOT0 while plugging in. Waiting $(FLASH_TIMEOUT)s..."
	for i in $$(seq 1 $(FLASH_TIMEOUT)); do \
	  if dfu-util -l 2>/dev/null | grep -q 0483:df11; then \
	    sleep 1; \
	    for try in 1 2 3; do \
	      dfu-util -d 0483:df11 -a 0 -s 0x08000000:leave -D $(QMK_FIRMWARE_ROOT)/cantor_shofel.bin && exit 0; \
	      if test $$try -lt 3; then echo "dfu-util attempt $$try failed — retrying in 2s" >&2; sleep 2; fi; \
	    done; \
	    echo "dfu-util failed 3x. Unplug/replug the Cantor, then run make flash again." >&2; \
	    exit 1; \
	  fi; \
	  sleep 1; \
	done; \
	echo "No DFU device (0483:df11) after $(FLASH_TIMEOUT)s — was the Cantor reset?" >&2; \
	exit 1

# All off-target host tests (pure logic; no QMK, no hardware).
test: test-layer-retap test-oneshot test-leader-fsm test-angle test-toggle test-quote test-compose test-schemes test-schemes-unit test-leader-prefix test-typing-corpus test-keylog test-ru-layout lint-leader test-layer-hint test-trainer

.PHONY: trainer trainer-install test-trainer gen-trainer
trainer:
	python3 tools/ru_trainer.py

trainer-install:
	python3 tools/ru_trainer.py --install-desktop

gen-trainer:
	python3 tools/gen_trainer_layout.py

test-trainer:
	python3 tools/gen_trainer_layout.py --check
	python3 tools/test_ru_trainer.py
	node --test apps/ru-trainer/core.test.mjs

.PHONY: test-layer-retap
# State-based OSL retaps, exercised around the stock QMK action model.
test-layer-retap:
	gcc -std=c11 -Wall -Wextra -Werror -Imodules/shofel/oneshot -o /tmp/test_layer_retap tools/test_layer_retap.c && /tmp/test_layer_retap

# Off-target unit test for oneshot_fsm.h (the eager one-shot state machine).
test-oneshot:
	gcc -Wall -Wextra -Imodules/shofel/oneshot -o /tmp/test_oneshot_fsm tools/test_oneshot_fsm.c && /tmp/test_oneshot_fsm

# Off-target unit test for leader_fsm.h (the fire-on-unique-match matcher).
test-leader-fsm:
	gcc -Wall -Wextra -Imodules/shofel/leader -o /tmp/test_leader_fsm tools/test_leader_fsm.c && /tmp/test_leader_fsm

# Off-target unit test for angle_case.h (which glyph the angle combos emit —
# `< >` plain or `« »` shifted, independent of the active language).
test-angle:
	gcc -Wall -Wextra -Imodules/shofel/angle -o /tmp/test_angle_case tools/test_angle_case.c && /tmp/test_angle_case

# Off-target unit test for toggle_select.h (cancel-on-reselect for the leader
# toggle layers: re-selecting the active switcher turns it off).
test-toggle:
	gcc -Wall -Wextra -Imodules/shofel/toggle -o /tmp/test_toggle_select tools/test_toggle_select.c && /tmp/test_toggle_select

# Off-target unit test for smart_quote.h (the g+v quote combo: « » on Russian
# layers, ASCII " on Latin).
test-quote:
	gcc -Wall -Wextra -Imodules/shofel/quote -o /tmp/test_smart_quote tools/test_smart_quote.c && /tmp/test_smart_quote

test-compose:
	python3 tools/test_gen_compose.py

test-schemes:
	python3 tools/gen_layer_schemes.py --check

# Unit tests for the scheme/combo/leader doc generator (extract + render logic).
test-schemes-unit:
	python3 tools/test_gen_layer_schemes.py

# Off-target unit test for keylog_stats.h — the pure counters behind the typing
# instrument, including the privacy property that no key sequence is recoverable.
test-keylog:
	gcc -Wall -Wextra -Imodules/shofel/keylog -o /tmp/test_keylog_stats tools/test_keylog_stats.c && /tmp/test_keylog_stats

# Unit test for the leader prefix-collision lint (pure logic; synthetic inputs).
test-leader-prefix:
	python3 tools/test_check_leader_prefix.py

# Unit tests for the hand-typed corpus extractor. Pure logic on synthetic
# transcript records -- reads no real transcripts, so it is safe in CI.
test-typing-corpus:
	python3 tools/test_typing_corpus.py

# Unit tests for the Russian-layout optimiser (pure logic; synthetic frequencies,
# reads no corpus, so it is safe in CI).
test-ru-layout:
	python3 tools/test_opt_ru_layout.py

# Frequency report over the real transcripts (local only -- CI has none).
# Counts only; no prompt text is written anywhere. See tools/typing_corpus.py.
corpus:
	python3 tools/typing_corpus.py

# Cyrillic-only slice: the input for redesigning L_RUSSIAN off ЙЦУКЕН.
corpus-ru:
	python3 tools/typing_corpus.py --script cyrillic

# Blocking gate: the LIVE leader set must stay a prefix code (no sequence a
# prefix of another) so the timeoutless fire-on-unique-match leader can never be
# shadowed. Enforced in `make test` now that the currencies moved off bare M/..
lint-leader:
	python3 tools/check_leader_prefix.py

# Regenerate docs/reference.md, the in-LAYOUT scheme comments, the trainer
# layout and the layer-hint data module from keymap.c.
gen-docs:
	python3 tools/gen_layer_schemes.py --write
	python3 tools/gen_trainer_layout.py
	python3 tools/gen_layer_hint.py

# Drift check: the GNOME layer-hint overlay's grid must match the keymap.
test-layer-hint:
	python3 tools/gen_layer_hint.py --check

# Copy the extension into the user's GNOME Shell extension dir (no root).
layer-hint-install:
	mkdir -p $$HOME/.local/share/gnome-shell/extensions/cantor-layer-hint@shofel
	cp desktop/layer-hint/metadata.json desktop/layer-hint/extension.js desktop/layer-hint/layerData.js $$HOME/.local/share/gnome-shell/extensions/cantor-layer-hint@shofel/
	@echo "Installed. Enable with: gnome-extensions enable cantor-layer-hint@shofel"

%:
	@test -n "$(QMK_FIRMWARE_ROOT)" || { echo "qmk_firmware not configured: qmk config user.qmk_home" >&2; exit 1; }
	+$(MAKE) -C $(QMK_FIRMWARE_ROOT) $(MAKECMDGOALS) QMK_USERSPACE=$(QMK_USERSPACE)

