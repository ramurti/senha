#!/usr/bin/env python3
"""Senha: all the graphics and the screen texts (an original game; the art is this file's own).

The TK2000 hi-res screen: 280 x 192 pixels, 7 per byte (bit 0 leftmost), bit 7 the byte's
palette. Colors come from pixel pairs at even x: left pixel only = green (palette 0) or cyan (1),
right only = blue (0) or red (1), both = white. Everything is drawn in pairs ("pair x" 0-139).

The pegs are colors only: red, green, blue, cyan, white, and three made of alternating rows of two
colors (red/green, red/blue, white/red), which a TV blends into brown, purple and pink. Each hole
owns 3 bytes, so pegs of different palettes never share a byte.

Outputs:
  build/board.lz     the game screen: the board's frame, the left panel
  build/title.lz     the title screen ("?" plates; src/main.s flips them to S E N H A)
  src/gfx.inc        tables, tiles, the small-capitals font and the messages
  build/*.png        previews (as the emulator shows them, 3x; -tv: blurred like a TV)
"""
import os
import sys

from PIL import ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE)
import lz  # noqa: E402
from hires import Grid, K, W, G, B, C, R, GROUP, READ_FONT, SMALL, small_text, small_width, row_addr  # noqa

# --- the levels ------------------------------------------------------------------------------
#          name         holes colors repeats tries
LEVELS = [('APRENDIZ', 4, 6, False, 10),
          ('CURIOSO', 4, 6, True, 10),
          ('DETETIVE', 5, 6, False, 10),
          ('ESPIÃO', 5, 8, True, 10),
          ('AGENTE', 5, 8, True, 9),
          ('MESTRE', 5, 8, True, 8)]

# --- the game screen's geometry (src/main.s uses the same numbers) -----------------------------
PEG_W, PEG_H = 7, 12
BOARD_B0 = 17                                   # the frame's left byte column
HOLES5 = [18, 21, 24, 27, 30]                   # each hole owns 3 bytes
HOLES4 = [20, 23, 26, 29]
FB_B = 33                                       # the clues: bytes 33-36, 12 rows
ROW_H, ROW_Y0, ROWS = 14, 26, 10
SECRET_Y = 5
ARROW_B = 16
MSG_Y = 178                                     # the message line (small capitals)
LEVEL_Y, TRY_Y = 32, 47                         # the panel's lines
LIFE_B, LIFE_W, LIFE_Y, LIFE_H = 9, 7, 31, 9
LEGEND_Y = (78, 96)

PEG_COLORS = [(R, R), (G, G), (B, B), (C, C), (W, W), (R, G), (R, B), (W, R)]


def row_y(r):
    """Guess r's top row (guess 0 at the bottom, like the real board)."""
    return ROW_Y0 + (ROWS - 1 - r) * ROW_H


def peg_x(b):
    """The peg's first pair in the hole whose 3 bytes start at byte column b."""
    return (7 * b + 4) // 2


def ellipse(w, h, kx=1.0, ky=1.0):
    cx, cy = (w - 1) / 2, (h - 1) / 2
    rx, ry = w / 2 * kx, h / 2 * ky
    return [[((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0 for x in range(w)]
            for y in range(h)]


DISC = ellipse(PEG_W, PEG_H)


def peg_art(i):
    a, b = PEG_COLORS[i]
    return [[(a if r % 2 == 0 else b) if v else None for v in row] for r, row in enumerate(DISC)]


def blit(g, x, y, art):
    for r, row in enumerate(art):
        for k, c in enumerate(row):
            if c is not None:
                g.set(x + k, y + r, c)


def bytes_of(g, col, y, w, h):
    return g.page().rect_bytes(col, y, w, h)


def check_palettes(g, what):
    for y in range(192):
        for col in range(40):
            seen = set()
            for xp in range(140):
                if (2 * xp) // 7 == col and GROUP[g.get(xp, y)] is not None:
                    seen.add(GROUP[g.get(xp, y)])
            assert len(seen) < 2, '%s: palette clash at byte %d row %d' % (what, col, y)


# --- the hole tiles: 3 bytes x 12 rows, for an even and an odd first byte -----------------------
QMARK = ['.###.', '#...#', '..##.', '.....', '..#..']


def hole_tile(parity, kind):
    b = 2 + parity
    g = Grid()
    x = peg_x(b)
    if isinstance(kind, int):
        blit(g, x, 0, peg_art(kind))
    elif kind == 'empty':
        g.rect(x + 3, 5, 1, 2, B)
    elif kind == 'plate':
        g.rect(x, 0, PEG_W, PEG_H, W)
        for r, row in enumerate(QMARK):
            for c, ch in enumerate(row):
                if ch == '#':
                    g.set(x + 1 + c, 1 + 2 * r, K)
                    g.set(x + 1 + c, 2 + 2 * r, K)
    elif kind == 'bracket':
        g.rect(x - 1, 0, PEG_W + 2, 1, W)
        return bytes_of(g, b, 0, 3, 1)
    return bytes_of(g, b, 0, 3, PEG_H)


HOLE_KINDS = list(range(8)) + ['empty', 'blank', 'plate']
T_EMPTY, T_BLANK, T_PLATE = 8, 9, 10


# --- the clues: 4 bytes x 12 rows -----------------------------------------------------------------
SPOTS = {5: [(0, 0), (4, 0), (8, 0), (2, 7), (6, 7)], 4: [(2, 0), (6, 0), (2, 7), (6, 7)]}


def marker(g, x, y, kind):
    if kind == 'exact':
        g.rect(x, y, 3, 5, W)
    elif kind == 'near':
        g.rect(x, y, 3, 5, R)
    elif kind == 'dot':
        g.rect(x + 1, y + 2, 1, 1, B)


def clue_tile(holes, e, n):
    """e, n = None: an unscored row (blue dots)."""
    g = Grid()
    x0 = FB_B * 7 // 2 + 1
    for k, (dx, dy) in enumerate(SPOTS[holes]):
        if e is None:
            kind = 'dot'
        else:
            kind = 'exact' if k < e else 'near' if k < e + n else None
        marker(g, x0 + dx, dy, kind)
    check_palettes(g, 'clue')
    return bytes_of(g, FB_B, 0, 4, 12)


# --- the small capitals (3 x 5 dots, each dot 1 pair x 2 rows; accents above, cedilla below) ---
CAPS = {
    'A': ['.#.', '#.#', '###', '#.#', '#.#'], 'B': ['##.', '#.#', '##.', '#.#', '##.'],
    'C': ['.##', '#..', '#..', '#..', '.##'], 'D': ['##.', '#.#', '#.#', '#.#', '##.'],
    'E': ['###', '#..', '##.', '#..', '###'], 'F': ['###', '#..', '##.', '#..', '#..'],
    'G': ['.##', '#..', '#.#', '#.#', '.##'], 'H': ['#.#', '#.#', '###', '#.#', '#.#'],
    'I': ['###', '.#.', '.#.', '.#.', '###'], 'J': ['..#', '..#', '..#', '#.#', '.#.'],
    'K': ['#.#', '#.#', '##.', '#.#', '#.#'], 'L': ['#..', '#..', '#..', '#..', '###'],
    'M': ['#.#', '###', '###', '#.#', '#.#'], 'N': ['##.', '#.#', '#.#', '#.#', '#.#'],
    'O': ['.#.', '#.#', '#.#', '#.#', '.#.'], 'P': ['##.', '#.#', '##.', '#..', '#..'],
    'Q': ['.#.', '#.#', '#.#', '##.', '.##'], 'R': ['##.', '#.#', '##.', '#.#', '#.#'],
    'S': ['.##', '#..', '.#.', '..#', '##.'], 'T': ['###', '.#.', '.#.', '.#.', '.#.'],
    'U': ['#.#', '#.#', '#.#', '#.#', '###'], 'V': ['#.#', '#.#', '#.#', '#.#', '.#.'],
    'W': ['#.#', '#.#', '###', '###', '#.#'], 'X': ['#.#', '#.#', '.#.', '#.#', '#.#'],
    'Y': ['#.#', '#.#', '.#.', '.#.', '.#.'], 'Z': ['###', '..#', '.#.', '#..', '###'],
    '0': ['###', '#.#', '#.#', '#.#', '###'], '1': ['.#.', '##.', '.#.', '.#.', '###'],
    '2': ['##.', '..#', '.#.', '#..', '###'], '3': ['##.', '..#', '.#.', '..#', '##.'],
    '4': ['#.#', '#.#', '###', '..#', '..#'], '5': ['###', '#..', '##.', '..#', '##.'],
    '6': ['.##', '#..', '###', '#.#', '###'], '7': ['###', '..#', '.#.', '.#.', '.#.'],
    '8': ['###', '#.#', '###', '#.#', '###'], '9': ['###', '#.#', '###', '..#', '##.'],
    ' ': ['...'] * 5, '!': ['.#.', '.#.', '.#.', '...', '.#.'], '.': ['...'] * 4 + ['.#.'],
    ',': ['...', '...', '...', '.#.', '#..'], ':': ['...', '.#.', '...', '.#.', '...'],
    '?': ['##.', '..#', '.#.', '...', '.#.'], '-': ['...', '...', '###', '...', '...'],
    '<': ['..#', '.#.', '#..', '.#.', '..#'], '>': ['#..', '.#.', '..#', '.#.', '#..'],
    '/': ['..#', '..#', '.#.', '#..', '#..'],
}
CAPS_ACC = {'Á': ('A', 'acute'), 'É': ('E', 'acute'), 'Í': ('I', 'acute'), 'Ó': ('O', 'acute'),
            'Ú': ('U', 'acute'), 'Ã': ('A', 'tilde'), 'Õ': ('O', 'tilde'), 'Ê': ('E', 'circ'),
            'Ô': ('O', 'circ'), 'Ç': ('C', 'cedilla')}
ACC_ROWS = {'acute': ['..#', '.#.'], 'tilde': ['.##', '##.'], 'circ': ['.#.', '#.#']}
CAPS_CHARS = ''.join(CAPS) + ''.join(CAPS_ACC)
CODE = {ch: i for i, ch in enumerate(CAPS_CHARS)}


def bits(row):
    return sum(4 >> k for k, c in enumerate(row) if c == '#')


def caps_glyph(ch):
    """8 bytes: 2 accent rows (drawn 1 row each at y-3, y-2), 5 dot rows, the cedilla (y+10)."""
    base, mark = CAPS_ACC.get(ch, (ch, None))
    acc = ACC_ROWS.get(mark, ['...', '...'])
    ced = '.#.' if mark == 'cedilla' else '...'
    return [bits(acc[0]), bits(acc[1])] + [bits(r) for r in CAPS[base]] + [bits(ced)]


def caps_draw(g, xp, y, s, col):
    """The same as PrintCaps in src/main.s (for the pictures made here)."""
    for ch in s:
        gl = caps_glyph(ch)
        for k in range(3):
            m = 4 >> k
            if gl[0] & m:
                g.set(xp + k, y - 3, col)
            if gl[1] & m:
                g.set(xp + k, y - 2, col)
            for r in range(5):
                if gl[2 + r] & m:
                    g.set(xp + k, y + 2 * r, col)
                    g.set(xp + k, y + 2 * r + 1, col)
            if gl[7] & m:
                g.set(xp + k, y + 10, col)
                g.set(xp + k, y + 11, col)
        xp += 4


def caps_width(s):
    return 4 * len(s) - 1


COLOR_CODE = {W: 0, G: 1, B: 2, C: 3, R: 4}


# --- the messages ---------------------------------------------------------------------------------
def rules(lv):
    _, holes, colors, rep, tries = lv
    return 'SENHA DE %d, %d CORES, %s' % (holes, colors, 'PODE REPETIR' if rep else 'SEM REPETIR')


MESSAGES = [
    ('MSG_TURN', 'SETAS: CORES    BOTÃO: CONFERIR', W),
    ('MSG_FILL', 'FALTA COR NA FILEIRA!', R),
    ('MSG_LAST', 'ÚLTIMA CHANCE!', R),
    ('MSG_WIN', 'VOCÊ QUEBROU A SENHA!', W),
    ('MSG_LOSE', 'NÃO FOI DESTA VEZ... ERA ESTA', R),
    ('MSG_OVER', 'FIM DE JOGO', R),
    ('MSG_CHAMP', 'VOCÊ É O MESTRE DAS SENHAS!', W),
    ('MSG_NEXT', 'APERTE O BOTÃO', G),
] + [('MSG_LEVEL%d' % (i + 1), 'NÍVEL %d: %s' % (i + 1, lv[0]), G) for i, lv in enumerate(LEVELS)] \
  + [('MSG_RULE%d' % (i + 1), rules(lv), W) for i, lv in enumerate(LEVELS)] \
  + [('MSG_TLEVEL%d' % (i + 1), '<  NÍVEL %d: %s  >' % (i + 1, lv[0]), G) for i, lv in enumerate(LEVELS)]


# --- the screens ----------------------------------------------------------------------------------
def panel_plates(g):
    """The panel's name: each letter on a plate in a peg color."""
    cols = [R, G, B, C, W]
    for i, ch in enumerate('SENHA'):
        x = 1 + 11 * i
        g.rect(x, 2, 8, 22, cols[i])
        for r, row in enumerate(READ_FONT[ch]):
            for k, c in enumerate(row):
                if c == '#':
                    g.set(x + 2 + k, 6 + 2 * r, K)
                    g.set(x + 2 + k, 7 + 2 * r, K)


def legend_x(i):
    return 2 + (i % 4) * 12


def board_screen():
    g = Grid()
    bx0 = BOARD_B0 * 7 // 2 + 1
    bx1 = (FB_B + 5) * 7 // 2
    bottom = ROW_Y0 + ROWS * ROW_H + 1
    g.rect(bx0, 1, bx1 - bx0, 1, B)
    g.rect(bx0, ROW_Y0 - 5, bx1 - bx0, 1, B)
    g.rect(bx0, bottom, bx1 - bx0, 1, B)
    for y in range(1, bottom + 1):
        g.set(bx0, y, B)
        g.set(bx1 - 1, y, B)
    fx = FB_B * 7 // 2
    for y in range(ROW_Y0 - 4, bottom):
        if y % 2 == 0:
            g.set(fx, y, B)
    panel_plates(g)
    caps_draw(g, 2, 64, 'CORES', W)
    for i in range(8):
        blit(g, legend_x(i), LEGEND_Y[i // 4], peg_art(i))
    caps_draw(g, 2, 122, 'PISTAS', W)
    marker(g, 2, 137, 'exact')
    caps_draw(g, 8, 137, 'LUGAR CERTO', W)
    marker(g, 2, 153, 'near')
    caps_draw(g, 8, 153, 'SÓ A COR', W)
    check_palettes(g, 'board')
    return g


TPLATE_B = [5, 11, 17, 23, 29]          # the title's plates: 4 bytes x 36 rows each
TPLATE_Y, TPLATE_H = 18, 36
TLEVEL_Y, TRULE_Y = 112, 128
TPEG_Y = 82


def title_plate(kind):
    """'?' (a white plate) or a letter index 0-4 (S E N H A on its peg color)."""
    g = Grid()
    x = (TPLATE_B[0] * 7 + 1) // 2      # the plate: 13 pairs inside its 4 bytes
    if kind == '?':
        col, glyph = W, ['.###.', '#...#', '....#', '..##.', '..#..', '.....', '..#..']
    else:
        col, glyph = [R, G, B, C, W][kind], READ_FONT['SENHA'[kind]]
    g.rect(x, 0, 13, TPLATE_H, col)
    for r, row in enumerate(glyph):
        for k, c in enumerate(row):
            if c == '#':
                g.rect(x + 2 + 2 * k, 4 + 4 * r, 2, 4, K)
    return bytes_of(g, TPLATE_B[0], 0, 4, TPLATE_H)


def title_screen(revealed=False):
    g = Grid()
    for i, b in enumerate(TPLATE_B):
        x = (b * 7 + 1) // 2
        if revealed:
            col, glyph = [R, G, B, C, W][i], READ_FONT['SENHA'[i]]
        else:
            col, glyph = W, ['.###.', '#...#', '....#', '..##.', '..#..', '.....', '..#..']
        g.rect(x, TPLATE_Y, 13, TPLATE_H, col)
        for r, row in enumerate(glyph):
            for k, c in enumerate(row):
                if c == '#':
                    g.rect(x + 2 + 2 * k, TPLATE_Y + 4 + 4 * r, 2, 4, K)
    s = 'QUEBRE O CÓDIGO SECRETO DO TK2000'
    caps_draw(g, (140 - caps_width(s)) // 2, 64, s, W)
    for i in range(8):
        blit(g, 25 + 12 * i, TPEG_Y, peg_art(i))
    s = 'SETAS: NÍVEL     BOTÃO: JOGAR'
    caps_draw(g, (140 - caps_width(s)) // 2, 152, s, W)
    s = 'by Claude & Ramurti'
    small_text(g, (140 - small_width(s)) // 2, 178, s, B)
    check_palettes(g, 'title')
    return g


# --- the flips: which source row each of the H rows shows at a smaller height (FF: black) --------
def samples(H, heights):
    out = []
    for h in heights:
        top = (H - h) // 2
        out += [((j - top) * H // h) if top <= j < top + h else 0xFF for j in range(H)]
    return out


FLIP12 = [12, 8, 4, 2]
FLIP36 = [36, 24, 12, 4]


def main():
    os.makedirs(os.path.join(ROOT, 'build'), exist_ok=True)
    bg = board_screen()
    bp = bg.page()
    open(os.path.join(ROOT, 'build', 'board.lz'), 'wb').write(lz.compress(bytes(bp.b)))
    tg = title_screen()
    tp = tg.page()
    open(os.path.join(ROOT, 'build', 'title.lz'), 'wb').write(lz.compress(bytes(tp.b)))

    L = ['; generated by tools/mkgfx.py']
    w = L.append

    def table(name, vals):
        w('%s:' % name)
        for i in range(0, len(vals), 16):
            w('        .byte   ' + ', '.join('$%02X' % (v & 0xFF) for v in vals[i:i + 16]))

    def ptrs(name, labels):
        w('%sLo:' % name)
        for i in range(0, len(labels), 8):
            w('        .byte   ' + ', '.join('<(%s)' % s for s in labels[i:i + 8]))
        w('%sHi:' % name)
        for i in range(0, len(labels), 8):
            w('        .byte   ' + ', '.join('>(%s)' % s for s in labels[i:i + 8]))

    consts = dict(PEG_H=PEG_H, FB_B=FB_B, ARROW_B=ARROW_B, MSG_Y=MSG_Y, SECRET_Y=SECRET_Y,
                  LEVEL_Y=LEVEL_Y, TRY_Y=TRY_Y, LIFE_B=LIFE_B, LIFE_W=LIFE_W, LIFE_Y=LIFE_Y,
                  LIFE_H=LIFE_H, NUM_LEVELS=len(LEVELS), T_EMPTY=T_EMPTY, T_BLANK=T_BLANK,
                  T_PLATE=T_PLATE, TPLATE_Y=TPLATE_Y, TPLATE_H=TPLATE_H, TLEVEL_Y=TLEVEL_Y,
                  TRULE_Y=TRULE_Y, LEGEND_Y2=LEGEND_Y[1], NUM_FLIP=len(FLIP12))
    for k, v in consts.items():
        w('%s = %d' % (k, v))
    table('LineLo', [(0x2000 + row_addr(y)) & 0xFF for y in range(192)])
    table('LineHi', [(0x2000 + row_addr(y)) >> 8 for y in range(192)])
    # pair plotting: the byte and bit of each pair's left and right pixels
    table('PairBL', [(2 * x) // 7 for x in range(140)])
    table('PairML', [1 << ((2 * x) % 7) for x in range(140)])
    table('PairBR', [(2 * x + 1) // 7 for x in range(140)])
    table('PairMR', [1 << ((2 * x + 1) % 7) for x in range(140)])
    # the levels
    table('LvHoles', [lv[1] for lv in LEVELS])
    table('LvColors', [lv[2] for lv in LEVELS])
    table('LvRepeat', [int(lv[3]) for lv in LEVELS])
    table('LvTries', [lv[4] for lv in LEVELS])
    # the board
    table('RowY', [row_y(r) for r in range(ROWS)])
    table('HoleCol', HOLES4 + [0] + HOLES5)          # holes 4: index 0-3, holes 5: index 5-9
    labels = []
    for par in (0, 1):
        for i, kind in enumerate(HOLE_KINDS):
            nm = 'Hole%d_%d' % (par, i)
            labels.append(nm)
            table(nm, hole_tile(par, kind))
    ptrs('HoleT', labels)                              # index parity * 11 + kind
    table('Bracket', hole_tile(0, 'bracket') + hole_tile(1, 'bracket'))
    g = Grid()
    ax = BOARD_B0 * 7 // 2 + 1 - 4
    for d in range(3):
        g.rect(ax + d, 3 + d, 1, 6 - 2 * d, W)
    table('ArrowT', bytes_of(g, ARROW_B, 3, 1, 6))
    # the clues: index (holes == 5) * 37 + e * 6 + n; 36 the unscored row
    seen, labels, names = {}, [], []
    for holes in (4, 5):
        for idx in range(37):
            e, n = divmod(idx, 6)
            if idx == 36 or e + n > holes:
                key = (holes, None, None)
            else:
                key = (holes, e, n)
            if key not in seen:
                nm = 'Clue%d_%d' % (holes, len(seen))
                seen[key] = nm
                table(nm, clue_tile(holes, key[1], key[2]))
            labels.append(seen[key])
    ptrs('ClueT', labels)
    # the lives: all three at once, for 0..3 left (red hearts)
    heart = ['.##.##.', '#######', '#######', '.#####.', '..###..', '...#...']
    lv_tiles = []
    for n in range(4):
        g = Grid()
        for i in range(n):
            x = (LIFE_B * 7 + 1) // 2 + 8 * i
            for r, row in enumerate(heart):
                for k, c in enumerate(row):
                    if c == '#':
                        g.set(x + k, LIFE_Y + 1 + r + (r > 0) * 0, R)
        check_palettes(g, 'lives')
        lv_tiles += bytes_of(g, LIFE_B, LIFE_Y, LIFE_W, LIFE_H)
    table('LivesT', lv_tiles)
    # the legend's pegs 6 and 7 (cleared when a level has 6 colors): bytes 7-12
    w('LEG_B = 7')
    w('LEG_W = 6')
    # the title's plates
    for k in ['?'] + list(range(5)):
        table('TPlate%s' % ('Q' if k == '?' else k), title_plate(k))
    ptrs('TPlate', ['TPlate0', 'TPlate1', 'TPlate2', 'TPlate3', 'TPlate4', 'TPlateQ'])
    table('TPlateB', TPLATE_B)
    # the flips
    table('Samp12', samples(12, FLIP12))
    table('Samp36', samples(36, FLIP36))
    # the font: 8 bytes a character
    w('NUM_CAPS = %d' % len(CAPS_CHARS))
    table('CapsFont', [b for ch in CAPS_CHARS for b in caps_glyph(ch)])
    for ch, nm in (('0', 'CH_0'), (' ', 'CH_SP'), ('D', 'CH_D'), ('E', 'CH_E'), ('V', 'CH_V'),
                   ('Z', 'CH_Z'), ('N', 'CH_N'), ('Í', 'CH_II'), ('L', 'CH_L')):
        w('%s = %d' % (nm, CODE[ch]))
    # the messages: x (pair), color code, the codes, $FF
    for i, (name, s, col) in enumerate(MESSAGES):
        w('%s = %d' % (name, i))
    for name, s, col in MESSAGES:
        assert caps_width(s) <= 138, s
        table('Str_' + name, [(140 - caps_width(s)) // 2, COLOR_CODE[col]]
              + [CODE[ch] for ch in s] + [0xFF])
    ptrs('Msg', ['Str_' + n for n, _, _ in MESSAGES])
    open(os.path.join(ROOT, 'src', 'gfx.inc'), 'w').write('\n'.join(L) + '\n')

    for name, g in (('board', bg), ('title', title_screen(True))):
        img = g.page().render()
        img.save(os.path.join(ROOT, 'build', name + '.png'))
        img.filter(ImageFilter.GaussianBlur(2.5)).save(os.path.join(ROOT, 'build', name + '-tv.png'))
    print('gfx: board %d bytes packed, title %d, %d characters, %d messages'
          % (len(lz.compress(bytes(bp.b))), len(lz.compress(bytes(tp.b))), len(CAPS_CHARS),
             len(MESSAGES)))


if __name__ == '__main__':
    main()
