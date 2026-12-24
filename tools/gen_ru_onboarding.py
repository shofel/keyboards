#!/usr/bin/env python3
"""Curate the onboarding word lists and generate docs/ru-onboarding.html.

The balanced-layout narrative lives in docs/ru-balanced-layout.md (+ its html
twin). That page proves the layout with aggregate metrics and a same-finger
table. This tool serves a different job: onboarding by feel. It picks words
whose typing PATH is fun to trace on the board -- rolls on one hand (the
motion the layout was built for) or, better still, words that stutter on
ЙЦУКЕН and glide on the balanced layer -- and draws each word as a numbered
path over both layouts, static SVG, no scripts (GitHub strips them).

The word choice is curated, not annealed: a pool of common words is scored
with the very same predicates the optimiser used (imported from
opt_ru_layout.py, so the two can never disagree), `--rank` prints the
standouts, and the final ten-plus-ten below is hand-picked from that output.

Usage:
    python3 tools/gen_ru_onboarding.py --rank   # score the pool, show candidates
    python3 tools/gen_ru_onboarding.py --gen    # write docs/ru-onboarding.html
"""

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import opt_ru_layout as O  # noqa: E402  (local scoring library, single source of truth)

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEYMAP = ROOT / "layouts" / "split_3x6_3" / "shofel" / "keymap.c"
OUT_MD_TWIN = ROOT / "docs" / "ru-onboarding.html"

# ---------------------------------------------------------------------------
# Parsing the two Russian layers out of keymap.c
# ---------------------------------------------------------------------------

# RU_* keycap tokens that do not spell themselves (from keymap.c / docs).
# Every RU_ letter token in keymap.c, spelled out — no guesses: RU_U must be
# Cyrillic у, not a Latin homoglyph, and a typo here would silently corrupt
# every grid assertion below.
RU_TOKENS = {
    "RU_YO": "ё", "RU_Y": "й", "RU_YERU": "ы", "RU_YA": "я", "RU_TS": "ц",
    "RU_SOFT": "ь", "RU_HARD": "ъ", "RU_EE": "э", "RU_YU": "ю",
    "RU_SHCH": "щ", "RU_ZH": "ж", "RU_DOT": ".",
    "RU_A": "а", "RU_B": "б", "RU_V": "в", "RU_G": "г", "RU_D": "д",
    "RU_E": "е", "RU_Z": "з", "RU_I": "и", "RU_K": "к", "RU_L": "л",
    "RU_M": "м", "RU_N": "н", "RU_O": "о", "RU_P": "п", "RU_R": "р",
    "RU_S": "с", "RU_T": "т", "RU_U": "у", "RU_F": "ф", "RU_H": "х",
    "RU_SH": "ш", "RU_CH": "ч",
}
EMPTY_TOKENS = {"XX", "KC_NO", "______", "__"}
TOKEN_RE = re.compile(r"\b(?:______|RU_[A-Z_]+|XX|KC_NO|__)\b")


def parse_layer(keymap_text, layer_name):
    """Return the layer as {char: (row, col)} for typed keys, None for empties.

    Rows are the 36-key matrix, row-major, left half first -- the same order
    the GENERATED scheme comment and opt_ru_layout.py assume.
    """
    match = re.search(r"\[" + re.escape(layer_name) + r"\]\s*=\s*LAYOUT_split_3x6_3\((.*?)\n\s*\),",
                      keymap_text, re.S)
    if not match:
        raise SystemExit(f"layer {layer_name} not found in {KEYMAP}")
    # The block mixes the 36-key matrix (three lines of 12 tokens) with the
    # thumb clusters (lines of 6 `__`); pick matrix lines by token count.
    rows = [TOKEN_RE.findall(line) for line in match.group(1).split("\n")]
    rows = [row for row in rows if len(row) == 12]
    if len(rows) != 3:
        raise SystemExit(f"{layer_name}: found {len(rows)} matrix rows of 12, expected 3")
    tokens = [tok for row in rows for tok in row]
    grid = {}
    filled = 0
    for i, tok in enumerate(tokens):
        r, c = divmod(i, 12)
        if tok in EMPTY_TOKENS:
            continue
        if tok in RU_TOKENS:
            ch = RU_TOKENS[tok]
        else:
            raise SystemExit(f"{layer_name}: unexpected token {tok!r} at ({r},{c})")
        if ch not in O.ALPHABET and ch != ".":
            raise SystemExit(f"{layer_name}: token {tok!r} -> {ch!r} is not a Russian letter")
        if ch in grid:
            raise SystemExit(f"{layer_name}: {ch!r} appears twice")
        grid[ch] = (r, c)
        filled += 1
    return grid, filled


def assert_layers():
    """Prove the parser reads the same layouts the scorer assumes."""
    text = KEYMAP.read_text(encoding="utf-8")
    ru, _ru_n = parse_layer(text, "L_RUSSIAN")
    # L_RUSSIAN carries the dot on (2,10) too; JCUKEN in the scorer is letters only.
    if {k: v for k, v in ru.items() if k != "."} != O.JCUKEN:
        raise SystemExit("L_RUSSIAN does not match opt_ru_layout.JCUKEN — parser drift")
    opt, opt_n = parse_layer(text, "L_RU_OPT")
    # 33 letters + the dot; ъ alone on the reclaimed outer-pinky home key.
    if opt_n != len(O.ALPHABET) + 1:
        raise SystemExit(f"L_RU_OPT: {opt_n} filled slots, expected {len(O.ALPHABET) + 1}")
    if set(opt) != set(O.ALPHABET) | {"."}:
        raise SystemExit("L_RU_OPT letters do not match the alphabet + dot")
    if opt["."] != O.DOT_SLOT:
        raise SystemExit(f"L_RU_OPT: the dot is not on {O.DOT_SLOT}")
    if opt["ъ"] != O.HARD_SLOT:
        raise SystemExit(f"L_RU_OPT: ъ is not on {O.HARD_SLOT}")
    for dead in O.DEAD_SLOTS:
        if any(slot == dead for slot in opt.values()):
            raise SystemExit(f"L_RU_OPT: {dead} should be empty (XX)")
    return ru, opt


# ---------------------------------------------------------------------------
# Word scoring -- the same predicates the optimiser routes through
# ---------------------------------------------------------------------------

def metrics(word, layout):
    """Per-word counts on one layout: SFBs, rolls, lateral stretch, scissors."""
    try:
        slots = [layout[ch] for ch in word]
    except KeyError:
        return None
    sfb = roll = lsb = scissor = repeats = 0
    for a, b in zip(slots, slots[1:]):
        if a == b:
            repeats += 1
            continue
        if O.is_sfb(a, b):
            sfb += 1
        if O.is_roll(a, b):
            roll += 1
        if O.is_lsb(a, b):
            lsb += 1
        if O.is_scissor(a, b):
            scissor += 1
    return {"sfb": sfb, "roll": roll, "lsb": lsb, "scissor": scissor, "repeats": repeats}


# Words already used as the same-finger proof in docs/ru-balanced-layout.md and
# its html twin -- this page must not duplicate them.
DOC_WORDS = {"какие", "никаких", "который", "человек", "теперь", "сегодня",
             "потому", "что", "центр"}
# Slava's throwaway examples -- fun-adjacent but his, not ours to ship.
FORBIDDEN = {"упячка", "ивент", "после", "релиза"}

MIN_LEN, MAX_LEN = 4, 9
MIN_ROLLS = 3        # a word earns "rolling" status with this many clean rolls
MIN_JC_SFB = 3       # a word earns "rescue" status stuttering this hard on ЙЦУКЕН


def roller_p(m):
    """A rolling word: pure glide on the balanced layer."""
    return (m["sfb"] == 0 and m["lsb"] == 0 and m["scissor"] == 0
            and m["roll"] >= MIN_ROLLS)


def rescue_p(jc, opt):
    """A rescue word: hurts on ЙЦУКЕН, clean on the balanced layer."""
    return (jc["sfb"] >= MIN_JC_SFB and opt["sfb"] == 0
            and opt["lsb"] == 0 and opt["scissor"] == 0)


POOL = """
арбуз апрель аппарат банан баркас барабан бегемот белка берег болото ботинок
бумага бурундук валенки вареники ватрушка велюр вермишель ветчина взгляд
вилка вкус вода воробей ворона вперёд выделение выразить выходные вишня
гвоздь герой гитара голубика гонка город горчица готово грибы гроза
дельфин дудочка дорога жасмин железный закат заморозки заправка зарядка
заседа звезда здоровье зефир зима икра иволга искра кабачок
капибара капкан карман картон картонка каша квас кенгуру кисть клубника
клякса ковёр колбаса колобок комар компот конверт конфета копейка корица
коробка котлета кофейня крокодил кровать крыжовник кукуруза куплет
лимонад лимон лепёшка леопард лестница ловкость лодка лужа
макака маки малина мандарин марка мармелад масло мёд метро
мечта молоток молоко мороженое морс муравей мука напиток
направо налево пастила паук пахлава пельмени перец перина переправа
пингвин планета погода повар покупка полдник попугай посуда
потолок поэзия привал привет прогулка пробежка проект проспект
пряник пчела пятница радуга рассвет розетка рыбак самокат светофор
сирень синица сироп скатерть снегирь сосиска солнце
соловей соседка тапир тарелка телевизор тигр тигрица тостер трактор
трамвай троллейбус тротуар тюлень ужин утро участок футбол хлеб
хомяк хинкали хурма цыплёнок чайник черешня черепаха шашлык шмель
щенок эклер электричка яблоко яичница ящерица
правильно проверка перепёлка отправка переписка сообщение открытка
поездка разминка конверт привокзальная перрон вокзал билет очередь
пакет посылка квартира подъезд компания приятель разговор письмо
пепел вепрь пенал липнул
"""


def pool_words():
    seen, words = set(), []
    for w in POOL.split():
        w = w.strip("…?").lower()
        if w in seen or not w:
            continue
        seen.add(w)
        if MIN_LEN <= len(w) <= MAX_LEN and w not in DOC_WORDS and w not in FORBIDDEN:
            words.append(w)
    return words


def rank():
    jc, opt = assert_layers()
    words = pool_words()
    rollers, rescues, losers = [], [], []
    for w in words:
        m_jc, m_opt = metrics(w, jc), metrics(w, opt)
        if not m_jc or not m_opt:
            continue
        if roller_p(m_opt):
            rollers.append((w, m_jc, m_opt))
        if rescue_p(m_jc, m_opt):
            rescues.append((w, m_jc, m_opt))
        if m_opt["sfb"] or m_opt["scissor"]:
            losers.append((w, m_jc, m_opt))
    rollers.sort(key=lambda t: (-t[2]["roll"], t[2]["sfb"], len(t[0])))
    rescues.sort(key=lambda t: (-t[1]["sfb"], -t[2]["roll"], len(t[0])))
    losers.sort(key=lambda t: (-(t[2]["sfb"] + t[2]["scissor"]),
                               t[1]["sfb"] + t[1]["scissor"], len(t[0])))

    print(f"pool: {len(words)} words; rollers: {len(rollers)}, rescues: {len(rescues)}, "
          f"opt-losers: {len(losers)}")
    print("\n== ROLLERS (balanced layer: 0 SFB/LSB/scissor, >= %d clean rolls) ==" % MIN_ROLLS)
    print(f"{'word':<12} {'len':>3}  {'ЙЦУКЕН sfb/roll':>15}  {'OPT sfb/roll/lsb/sc':>19}")
    for w, a, b in rollers[:40]:
        print(f"{w:<12} {len(w):>3}  {a['sfb']:>6}/{a['roll']:<8}  {b['sfb']:>3}/{b['roll']}/{b['lsb']}/{b['scissor']}")
    print("\n== RESCUES (ЙЦУКЕН >= %d SFB -> balanced 0 SFB, no LSB/scissor) ==" % MIN_JC_SFB)
    print(f"{'word':<12} {'len':>3}  {'ЙЦУКЕН sfb/roll':>15}  {'OPT sfb/roll/lsb/sc':>19}")
    for w, a, b in rescues[:40]:
        print(f"{w:<12} {len(w):>3}  {a['sfb']:>6}/{a['roll']:<8}  {b['sfb']:>3}/{b['roll']}/{b['lsb']}/{b['scissor']}")
    print("\n== OPT-LOSERS (balanced layer: >= 1 SFB or scissor) ==")
    print(f"{'word':<12} {'len':>3}  {'ЙЦУКЕН sfb/roll':>15}  {'OPT sfb/roll/lsb/sc':>19}")
    for w, a, b in losers[:60]:
        print(f"{w:<12} {len(w):>3}  {a['sfb']:>6}/{a['roll']:<8}  {b['sfb']:>3}/{b['roll']}/{b['lsb']}/{b['scissor']}")


# ---------------------------------------------------------------------------
# The curated onboarding lists -- chosen by hand from --rank output
# ---------------------------------------------------------------------------

ROLLERS = [  # 10 words that glide on the balanced layer
    "самокат", "бегемот", "колобок", "котлета", "молоток",
    "тарелка", "телевизор", "крокодил", "черепаха", "мармелад",
]
RESCUES = [  # 10 words that stutter on ЙЦУКЕН and come clean on the balanced layer
    "макака", "картонка", "переписка", "капкан", "трактор",
    "заморозки", "пепел", "скатерть", "напиток", "мороженое",
]
LOSES = [  # 10 words that cost the balanced layer itself an SFB and/or a scissor
    "барабан", "солнце", "попугай", "гвоздь", "вперёд",
    "кабачок", "лепёшка", "банан", "очередь", "рыбак",
]


def check_selections():
    jc, opt = assert_layers()
    sel = ROLLERS + RESCUES + LOSES
    if len(ROLLERS) != 10 or len(RESCUES) != 10 or len(LOSES) != 10:
        raise SystemExit("pick exactly 10 rollers, 10 rescues and 10 losers")
    if len(set(sel)) != len(sel):
        raise SystemExit("duplicate word in the selections")
    for w in sel:
        if w in DOC_WORDS or w in FORBIDDEN:
            raise SystemExit(f"{w}: must not duplicate the doc's proof words or Slava's examples")
        if not (MIN_LEN <= len(w) <= MAX_LEN):
            raise SystemExit(f"{w}: length out of range")
        m_jc, m_opt = metrics(w, jc), metrics(w, opt)
        if not m_jc or not m_opt:
            raise SystemExit(f"{w}: not typable on both layouts")
        if w in ROLLERS and not roller_p(m_opt):
            raise SystemExit(f"{w}: not a roller on the balanced layer: {m_opt}")
        if w in RESCUES and not rescue_p(m_jc, m_opt):
            raise SystemExit(f"{w}: not a rescue: jc={m_jc} opt={m_opt}")
        if w in LOSES and not (m_opt["sfb"] or m_opt["scissor"]):
            raise SystemExit(f"{w}: not a loser on the balanced layer: opt={m_opt}")
    return jc, opt


# ---------------------------------------------------------------------------
# SVG boards
# ---------------------------------------------------------------------------

CELL, GAP, MIDGAP, PAD = 30, 3, 12, 2
BOARD_W = 2 * PAD + 12 * CELL + 11 * GAP + MIDGAP
BOARD_H = 2 * PAD + 3 * CELL + 2 * GAP


def slot_xy(slot):
    r, c = slot
    x = PAD + c * (CELL + GAP) + (MIDGAP if c >= 6 else 0)
    y = PAD + r * (CELL + GAP)
    return x + CELL / 2, y + CELL / 2


def board_svg(word, layout, name, mark):
    """One static SVG board with the word's numbered path.

    `mark(a, b)` classifies a transition for THIS board: 'bad' (SFB), 'good'
    (roll), 'shear' (scissors -- a roll stretched across two rows) or None --
    each board paints only what it is asked to show.
    """
    letters = {slot: ch for ch, slot in layout.items()}
    slots = [layout[ch] for ch in word]
    hit = {}
    for a, b in zip(slots, slots[1:]):
        if a != b:
            kind = mark(a, b)
            if kind:
                hit.setdefault(a, kind)
                hit.setdefault(b, kind)
    out = [f'<svg class="wsvg" viewBox="0 0 {BOARD_W} {BOARD_H}" role="img" '
           f'aria-label="{name}, слово {word}">']
    for r in range(3):
        for c in range(12):
            slot = (r, c)
            ch = letters.get(slot)
            x, y = PAD + c * (CELL + GAP) + (MIDGAP if c >= 6 else 0), PAD + r * (CELL + GAP)
            if ch is None:
                out.append(f'<rect class="kempty" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="6"/>')
                continue
            cls = "kcap home" if r == 1 else "kcap"
            if slot in hit:
                cls += " hit-" + hit[slot]
            out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="6"/>')
            out.append(f'<text class="klbl" x="{x + CELL / 2}" y="{y + CELL / 2 + 4}">{ch}</text>')
    # transition lines first (under the step badges)
    for (a, b) in zip(slots, slots[1:]):
        x1, y1 = slot_xy(a)
        if a == b:
            out.append(f'<line class="seg rep" x1="{x1}" y1="{y1}" x2="{x1}" y2="{y1}"/>')
            continue
        x2, y2 = slot_xy(b)
        kind = mark(a, b)
        cls = {"bad": "bad", "good": "good", "shear": "shear"}.get(kind, "flat")
        out.append(f'<line class="seg {cls}" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}"/>')
    # step badges, repeats nudged so both numbers stay readable
    nudge = 0
    for i, slot in enumerate(slots, 1):
        x, y = slot_xy(slot)
        dx = (nudge % 2) * 13 - 6
        dy = -((nudge % 2) * 6)
        nudge += 1 if i > 1 and slots[i - 2] == slot else 0
        out.append(f'<circle class="step" cx="{x + dx}" cy="{y + dy}" r="7.5"/>')
        out.append(f'<text class="knum" x="{x + dx}" y="{y + dy + 3}">{i}</text>')
    out.append("</svg>")
    return "\n".join(out)


def rolls_word(n):
    """Русская форма: 1 перекат, 2-4 переката, 5+ перекатов."""
    if n % 10 == 1 and n % 100 != 11:
        return "перекат"
    if n % 10 in (2, 3, 4) and not 11 <= n % 100 <= 14:
        return "переката"
    return "перекатов"


def word_card(word, jc, opt, kind):
    m_jc, m_opt = metrics(word, jc), metrics(word, opt)
    jc_svg = board_svg(word, jc, "ЙЦУКЕН", lambda a, b: "bad" if O.is_sfb(a, b) else None)
    opt_svg = board_svg(word, opt, "сбалансированная", lambda a, b: "good" if O.is_roll(a, b) else None)
    if kind == "roller":
        pills = (f'<span class="pill bad">ЙЦУКЕН: {m_jc["sfb"]} SFB</span>'
                 f'<span class="arrow">→</span>'
                 f'<span class="pill good">{m_opt["roll"]} {rolls_word(m_opt["roll"])}</span>'
                 f'<span class="pill good">0 SFB</span>')
    else:
        pills = (f'<span class="pill bad">ЙЦУКЕН: {m_jc["sfb"]} SFB</span>'
                 f'<span class="arrow">→</span>'
                 f'<span class="pill good">0 SFB</span>'
                 f'<span class="pill good">{m_opt["roll"]} {rolls_word(m_opt["roll"])}</span>')
    return f"""      <div class="wordcard">
        <div class="wordhead"><span class="word">{word}</span>{pills}</div>
        <div class="boards">
          <div class="bwrap"><div class="boardcap">ЙЦУКЕН</div>{jc_svg}</div>
          <div class="bwrap"><div class="boardcap">Сбалансированная</div>{opt_svg}</div>
        </div>
      </div>"""


def loser_card(word, jc, opt):
    """Card for a word that still costs the balanced layer: SFB and/or scissors.

    Unlike sections 01/02 the marking here is the full picture on BOTH boards
    (red SFB, purple scissors, green rolls), so the two can be compared as-is.
    """
    def both(a, b):
        if O.is_sfb(a, b):
            return "bad"
        if O.is_scissor(a, b):
            return "shear"
        return "good" if O.is_roll(a, b) else None
    m_jc, m_opt = metrics(word, jc), metrics(word, opt)
    jc_svg = board_svg(word, jc, "ЙЦУКЕН", both)
    opt_svg = board_svg(word, opt, "сбалансированная", both)
    pills = (f'<span class="pill bad">Сбалансированная: {m_opt["sfb"]} SFB</span>'
             f'<span class="pill shear">ножницы: {m_opt["scissor"]}</span>'
             f'<span class="arrow">→</span>'
             f'<span class="pill bad">ЙЦУКЕН: {m_jc["sfb"]} SFB</span>'
             f'<span class="pill shear">ножницы: {m_jc["scissor"]}</span>')
    return f"""      <div class="wordcard">
        <div class="wordhead"><span class="word">{word}</span>{pills}</div>
        <div class="boards">
          <div class="bwrap"><div class="boardcap">Сбалансированная</div>{opt_svg}</div>
          <div class="bwrap"><div class="boardcap">ЙЦУКЕН</div>{jc_svg}</div>
        </div>
      </div>"""


def full_board_svg(layout, title):
    letters = {slot: ch for ch, slot in layout.items()}
    out = [f'<svg class="wsvg" viewBox="0 0 {BOARD_W} {BOARD_H}" role="img" aria-label="{title}">']
    for r in range(3):
        for c in range(12):
            ch = letters.get((r, c))
            x, y = PAD + c * (CELL + GAP) + (MIDGAP if c >= 6 else 0), PAD + r * (CELL + GAP)
            if ch is None:
                out.append(f'<rect class="kempty" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="6"/>')
            else:
                cls = "kcap home" if r == 1 else "kcap"
                out.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="6"/>')
                out.append(f'<text class="klbl" x="{x + CELL / 2}" y="{y + CELL / 2 + 4}">{ch}</text>')
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Page generation
# ---------------------------------------------------------------------------

CSS = """
  :root {
    --bg: #eef0f4; --surface: #ffffff; --surface-2: #e4e7ee; --border: #d3d8e2;
    --ink: #1a1d26; --ink-soft: #545b6b; --ink-faint: #8b92a3;
    --accent: #b07d1e; --accent-ink: #7a5410;
    --keycap-bg: #f6f7fa; --keycap-ink: #1a1d26;
    --good: #2f8f5b; --good-bg: #e5f2ea; --bad: #c0503f; --bad-bg: #f7e7e3;
    --shear: #7d5bb5; --shear-bg: #efe9f7;
    --home-ring: rgba(176,125,30,.55);
    --shadow: 0 1px 0 rgba(20,24,40,.04), 0 6px 20px -12px rgba(20,24,40,.28);
    --font-sans: system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    --font-mono: ui-monospace, "SF Mono", "JetBrains Mono", "Cascadia Code", Menlo, Consolas, monospace;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: #14161c; --surface: #1c1f27; --surface-2: #23272f; --border: #333844;
      --ink: #eceef3; --ink-soft: #a9b1c1; --ink-faint: #6c7486;
      --accent: #e0a844; --accent-ink: #f0c67e;
      --keycap-bg: #21252e; --keycap-ink: #eceef3;
      --good: #63c48c; --good-bg: #1a2a20; --bad: #e08475; --bad-bg: #2c1d1a;
      --shear: #b39adb; --shear-bg: #241f30;
      --home-ring: rgba(224,168,68,.5);
      --shadow: 0 1px 0 rgba(0,0,0,.3), 0 10px 26px -14px rgba(0,0,0,.6);
    }
  }
  :root[data-theme="dark"] {
    --bg: #14161c; --surface: #1c1f27; --surface-2: #23272f; --border: #333844;
    --ink: #eceef3; --ink-soft: #a9b1c1; --ink-faint: #6c7486;
    --accent: #e0a844; --accent-ink: #f0c67e;
    --keycap-bg: #21252e; --keycap-ink: #eceef3;
    --good: #63c48c; --good-bg: #1a2a20; --bad: #e08475; --bad-bg: #2c1d1a;
    --shear: #b39adb; --shear-bg: #241f30;
    --home-ring: rgba(224,168,68,.5);
    --shadow: 0 1px 0 rgba(0,0,0,.3), 0 10px 26px -14px rgba(0,0,0,.6);
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--ink); font-family: var(--font-sans); line-height: 1.6; -webkit-font-smoothing: antialiased; }
  .wrap { max-width: 880px; margin: 0 auto; padding: clamp(1.5rem, 4vw, 3.5rem) clamp(1rem, 4vw, 2rem) 5rem; }
  .eyebrow { font-family: var(--font-mono); font-size: .72rem; letter-spacing: .16em; text-transform: uppercase; color: var(--accent-ink); margin: 0 0 .9rem; }
  h1 { font-size: clamp(2rem, 5.5vw, 3rem); line-height: 1.04; letter-spacing: -.025em; font-weight: 820; margin: 0 0 .7rem; text-wrap: balance; }
  .lede { font-size: clamp(1.02rem, 2.2vw, 1.18rem); color: var(--ink-soft); max-width: 60ch; margin: 0; }
  .lede b { color: var(--ink); font-weight: 650; }
  section { margin-top: clamp(2.4rem, 6vw, 3.6rem); }
  h2 { font-size: 1.02rem; letter-spacing: .02em; font-weight: 720; margin: 0 0 .3rem; display: flex; align-items: baseline; gap: .6rem; }
  h2 .n { font-family: var(--font-mono); font-size: .74rem; color: var(--accent-ink); letter-spacing: .1em; }
  .sub { color: var(--ink-soft); margin: 0 0 1.2rem; font-size: .95rem; max-width: 62ch; }
  .board { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: clamp(1rem, 3.5vw, 1.8rem); box-shadow: var(--shadow); overflow-x: auto; }
  .grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 1.2rem; }
  .bwrap .wsvg { width: 100%; height: auto; display: block; }
  .boardcap { font-family: var(--font-mono); font-size: .68rem; letter-spacing: .1em; text-transform: uppercase; color: var(--ink-faint); text-align: center; margin-top: .45rem; }
  .legend { display: flex; flex-wrap: wrap; gap: .5rem 1.4rem; margin: 0; padding: 0; list-style: none; font-size: .9rem; color: var(--ink-soft); }
  .legend .sw { display: inline-block; width: 1.6rem; height: .45rem; border-radius: 3px; vertical-align: middle; margin-right: .45rem; }
  .sw.bad { background: var(--bad); } .sw.good { background: var(--good); } .sw.shear { background: var(--shear); } .sw.flat { background: var(--ink-faint); opacity: .5; }
  .wordcard { background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 1rem 1.2rem 1.2rem; box-shadow: var(--shadow); margin-top: 1rem; }
  .wordhead { display: flex; flex-wrap: wrap; align-items: center; gap: .5rem; margin-bottom: .8rem; }
  .word { font-size: 1.25rem; font-weight: 760; letter-spacing: .01em; margin-right: .4rem; }
  .pill { font-family: var(--font-mono); font-size: .72rem; padding: .18rem .6rem; border-radius: 999px; white-space: nowrap; }
  .pill.bad { background: var(--bad-bg); color: var(--bad); border: 1px solid var(--bad); }
  .pill.good { background: var(--good-bg); color: var(--good); border: 1px solid var(--good); }
  .pill.shear { background: var(--shear-bg); color: var(--shear); border: 1px solid var(--shear); }
  .arrow { color: var(--ink-faint); }
  .boards { display: flex; flex-wrap: wrap; gap: 1.2rem; }
  .boards .bwrap { flex: 1 1 300px; min-width: min(300px, 100%); }
  .kcap { fill: var(--keycap-bg); stroke: var(--border); stroke-width: 1; }
  .kcap.home { stroke: var(--home-ring); stroke-width: 1.6; }
  .kcap.hit-bad { fill: var(--bad-bg); stroke: var(--bad); stroke-width: 1.6; }
  .kcap.hit-good { fill: var(--good-bg); stroke: var(--good); stroke-width: 1.6; }
  .kcap.hit-shear { fill: var(--shear-bg); stroke: var(--shear); stroke-width: 1.6; }
  .kempty { fill: none; stroke: var(--border); stroke-dasharray: 3 4; opacity: .6; }
  .klbl { font-family: var(--font-mono); font-size: 12.5px; fill: var(--keycap-ink); text-anchor: middle; pointer-events: none; }
  .seg { stroke-linecap: round; }
  .seg.flat { stroke: var(--ink-faint); stroke-width: 1.3; opacity: .5; }
  .seg.bad { stroke: var(--bad); stroke-width: 3; }
  .seg.good { stroke: var(--good); stroke-width: 3; }
  .seg.shear { stroke: var(--shear); stroke-width: 3; }
  .seg.rep { stroke: var(--ink-faint); stroke-width: 1; stroke-dasharray: 2 3; }
  .step { fill: var(--surface); stroke: var(--ink-soft); stroke-width: 1; }
  .knum { font-family: var(--font-sans); font-size: 9px; font-weight: 700; fill: var(--ink-soft); text-anchor: middle; }
  footer { margin-top: 3rem; color: var(--ink-faint); font-size: .82rem; }
  a { color: var(--accent-ink); }
"""


def gen():
    jc, opt = check_selections()
    cards_r = "\n".join(word_card(w, jc, opt, "roller") for w in ROLLERS)
    cards_s = "\n".join(word_card(w, jc, opt, "rescue") for w in RESCUES)
    cards_l = "\n".join(loser_card(w, jc, opt) for w in LOSES)
    boards = f"""        <div>
          <div class="boardcap">ЙЦУКЕН — как на всех клавиатурах</div>
{full_board_svg(jc, 'ЙЦУКЕН')}
        </div>
        <div>
          <div class="boardcap">Сбалансированная — leader,(r+n)</div>
{full_board_svg(opt, 'сбалансированная раскладка')}
        </div>"""
    html = f"""<!DOCTYPE html>
<meta charset="utf-8">
<title>Онбординг: заедания и перекаты</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>{CSS}</style>
<div class="wrap">
  <p class="eyebrow">L_RU_OPT · онбординг</p>
  <h1>Заедания и перекаты — на тридцати словах</h1>
  <p class="lede">Каждое слово набрано на обеих раскладках; цифры — порядок нажатий.
  <b>Красное</b> — заедание (SFB): две разные клавиши одним пальцем. <b>Зелёное</b> — перекат:
  соседние пальцы одной руки, то самое движение, ради которого сделана сбалансированная
  раскладка. <b>Фиолетовое</b> — ножницы: перекат, растянутый через ряд, — соседним пальцам
  приходится тянуться в другой ряд. Откуда взялась раскладка и что стоит за цифрами —
  <a href="ru-balanced-layout.md">в основном разборе</a>; сетки клавиш —
  <a href="reference.md">в reference.md</a>.</p>

  <section>
    <h2><span class="n">00</span>Обе раскладки</h2>
    <p class="sub">Слева то, к чему привыкли все; справа — альтернатива, которая живёт в этой
    прошивке и включается аккордом leader,(r+n): клавиша leader, затем r и n.
    Домашний ряд обведён.</p>
    <div class="board"><div class="grid2">
{boards}
    </div></div>
  </section>

  <section>
    <h2><span class="n">01</span>Слова-перекаты</h2>
    <p class="sub">На сбалансированной раскладке эти слова катятся: перекаты чередуются
    со спокойными переходами между руками, а заеданий — ноль. На ЙЦУКЕН у большинства
    тех же слов — россыпь заеданий.</p>
    <ul class="legend">
      <li><span class="sw good"></span>перекат (соседние пальцы)</li>
      <li><span class="sw bad"></span>заедание (один палец)</li>
      <li><span class="sw flat"></span>нейтральный переход</li>
    </ul>
{cards_r}
  </section>

  <section>
    <h2><span class="n">02</span>Слова-спасения</h2>
    <p class="sub">Слова, на которых ЙЦУКЕН заставляет один палец топтаться по соседним
    клавишам — и на которых сбалансированная убирает заедания в ноль, а часть пути
    обращает в перекаты. Это самый честный аргумент в разговоре «а есть ли разница».</p>
{cards_s}
  </section>

  <section>
    <h2><span class="n">03</span>Неудачные слова</h2>
    <p class="sub">Честность прежде всего: и на сбалансированной раскладке есть слова,
    где без заедания или ножниц не обходится. Здесь таких — десять. В отличие от разделов
    выше, борды перевёрнуты: слева — сбалансированная, справа — ЙЦУКЕН; оба размечены
    целиком, чтобы видеть цену рядом, а не верить на слово.</p>
    <ul class="legend">
      <li><span class="sw bad"></span>заедание (один палец)</li>
      <li><span class="sw shear"></span>ножницы (соседние пальцы, через ряд)</li>
      <li><span class="sw good"></span>перекат (соседние пальцы; изредка за ним скрыто ещё
      и растяжение — его цена не показана)</li>
      <li><span class="sw flat"></span>нейтральный переход</li>
    </ul>
{cards_l}
  </section>

  <footer>Сгенерировано <code>tools/gen_ru_onboarding.py</code> (--gen); выборка слов
  курирована по выводу <code>--rank</code>. Скоринг — те же предикаты, что оптимизировали
  раскладку (<code>opt_ru_layout.py</code>). Аккорд включения — leader,(r+n), см.
  <a href="reference.md">reference.md</a>.</footer>
</div>
"""
    OUT_MD_TWIN.write_text(html, encoding="utf-8")
    print(f"wrote {OUT_MD_TWIN} ({len(html)} bytes, {html.count('<svg')} svg boards)")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--rank", action="store_true", help="score the pool, print candidates")
    g.add_argument("--gen", action="store_true", help="write docs/ru-onboarding.html")
    args = ap.parse_args(argv)
    if args.rank:
        rank()
    else:
        gen()


if __name__ == "__main__":
    main()
