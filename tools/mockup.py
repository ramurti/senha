#!/usr/bin/env python3
"""Main-screen mockups (A, B, C) for the code-breaking game, as the emulator would show them.

Every picture is built as real hi-res bytes (tools/hires.py) and rendered with the TK2000 color
rules, so what you see here is what the game can show. Writes build/mock-*.png.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hires import Grid, K, W, G, B, C, R, GROUP, text_read, caps, caps_width, small_text, READ_FONT  # noqa

OUT = os.path.join(HERE, '..', 'build')

# --- geometry (pairs 0-139, rows 0-191) -----------------------------------------------------
PEG_W, PEG_H = 7, 12
COLS = 5                       # holes in a row (level 3 on: 5)
BOARD_B0 = 17                  # the board's first byte column
HOLE_B = [BOARD_B0 + 1 + 3 * k for k in range(COLS)]    # each hole owns 3 bytes
FB_B = BOARD_B0 + 1 + 3 * COLS                           # feedback bytes (4)
ROW_H = 14
SECRET_Y = 5
ROW_Y0 = 26
ROWS = 10


def hole_x(k):
    """The peg's first pair inside its 3 bytes (21 pixels): centered."""
    px0 = HOLE_B[k] * 7
    return (px0 + (21 - 2 * PEG_W) // 2 + 1) // 2


def ellipse(w, h, kx=1.0, ky=1.0):
    cx, cy = (w - 1) / 2, (h - 1) / 2
    rx, ry = w / 2 * kx, h / 2 * ky
    return [[((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0 for x in range(w)]
            for y in range(h)]


def from_text(rows):
    return [[c == '#' for c in r] for r in rows]


SHAPES = {
    'circle': ellipse(PEG_W, PEG_H),
    'square': from_text(['.......', '#######', '#######', '#######', '#######', '#######',
                         '#######', '#######', '#######', '#######', '#######', '.......']),
    'triangle': from_text(['...#...', '...#...', '..###..', '..###..', '..###..', '.#####.',
                           '.#####.', '.#####.', '#######', '#######', '#######', '.......']),
    'diamond': from_text(['...#...', '..###..', '..###..', '.#####.', '.#####.', '#######',
                          '#######', '.#####.', '.#####.', '..###..', '..###..', '...#...']),
    'star': from_text(['...#...', '...#...', '..###..', '#######', '.#####.', '..###..',
                       '..###..', '.#####.', '.##.##.', '.#...#.', '#.....#', '.......']),
    'heart': from_text(['.......', '.##.##.', '#######', '#######', '#######', '#######',
                        '.#####.', '.#####.', '..###..', '..###..', '...#...', '.......']),
    'plus': from_text(['..###..', '..###..', '..###..', '..###..', '#######', '#######',
                       '#######', '#######', '..###..', '..###..', '..###..', '..###..']),
    'ring': [[a and not b for a, b in zip(ra, rb)]
             for ra, rb in zip(ellipse(PEG_W, PEG_H), ellipse(PEG_W, PEG_H, 0.45, 0.5))],
}

DIGITS = {   # 3 x 5, drawn 1 pair x 2 rows a dot: cut out of the disc
    '1': ['.#.', '##.', '.#.', '.#.', '###'], '2': ['##.', '..#', '.#.', '#..', '###'],
    '3': ['##.', '..#', '.#.', '..#', '##.'], '4': ['#.#', '#.#', '###', '..#', '..#'],
    '5': ['###', '#..', '##.', '..#', '##.'], '6': ['.##', '#..', '##.', '#.#', '.#.'],
    '7': ['###', '..#', '.#.', '.#.', '.#.'], '8': ['.#.', '#.#', '.#.', '#.#', '.#.'],
}


def peg_art(style, i):
    """Peg i (0-7) in a style: a PEG_H x PEG_W list of colors (None = transparent)."""
    if style == 'A':      # color + shape
        shape, col = [('circle', R), ('square', G), ('triangle', B), ('diamond', C),
                      ('star', W), ('heart', R), ('plus', G), ('ring', C)][i]
        return [[col if v else None for v in row] for row in SHAPES[shape]]
    if style == 'B':      # colored disc with a number cut out
        col = [R, G, B, C, W, R, G, B][i]
        m = SHAPES['circle']
        art = [[col if v else None for v in row] for row in m]
        for r, row in enumerate(DIGITS[str(i + 1)]):
            for k, c in enumerate(row):
                if c == '#':
                    art[1 + 2 * r][2 + k] = K
                    art[2 + 2 * r][2 + k] = K
        if i >= 5:    # the second set of a color: a ring around it shows it apart
            pass
        return art
    if style == 'C':      # round pegs only; extra colors by alternating rows (a TV blends them)
        cols = [(R, R), (G, G), (B, B), (C, C), (W, W), (R, G), (R, B), (W, R)][i]
        m = SHAPES['circle']
        return [[cols[r % 2] if v else None for v in row] for r, row in enumerate(m)]
    raise ValueError(style)


PEG_NAMES = {
    'A': ['vermelho', 'verde', 'azul', 'ciano', 'branco', 'vermelho', 'verde', 'ciano'],
}


def blit(g, x, y, art):
    for r, row in enumerate(art):
        for k, c in enumerate(row):
            if c is not None:
                g.set(x + k, y + r, c)


def marker(g, x, y, kind, style):
    """A 3-pair x 5-row marker: 'exact' filled white, 'near' hollow white (red in C), else a dot."""
    if kind == 'exact':
        g.rect(x, y, 3, 5, W)
    elif kind == 'near':
        if style == 'C':
            g.rect(x, y, 3, 5, R)
        else:
            g.rect(x, y, 3, 5, W)
            g.rect(x + 1, y + 1, 1, 3, K)
    else:
        g.rect(x + 1, y + 2, 1, 1, B)


def feedback(g, row_y, exact, near, style, scored=True):
    """Up to 5 markers in 3 + 2, exact ones first."""
    x0 = FB_B * 7 // 2 + 1
    spots = [(0, 0), (4, 0), (8, 0), (2, 7), (6, 7)]
    for n, (dx, dy) in enumerate(spots[:COLS]):
        kind = 'exact' if n < exact else 'near' if n < exact + near else None
        if kind is None and scored:
            continue           # a scored row shows only its markers
        marker(g, x0 + dx, row_y + dy, kind, style)


def empty_hole(g, k, y):
    x = hole_x(k) + 2
    g.rect(x + 1, y + 5, 1, 2, B)


def secret_cover(g, k, y):
    x = hole_x(k)
    g.rect(x, y, PEG_W, PEG_H, W)
    q = ['.###.', '#...#', '..##.', '.....', '..#..']
    for r, row in enumerate(q):
        for c, ch in enumerate(row):
            if ch == '#':
                g.set(x + 1 + c, y + 1 + 2 * r, K)
                g.set(x + 1 + c, y + 2 + 2 * r, K)


# a game in progress: secret 3 0 6 1 4 (hidden); four guesses scored
SECRET = [3, 0, 6, 1, 4]
GUESSES = [[0, 1, 2, 3, 4], [5, 0, 3, 7, 1], [3, 6, 0, 1, 2], [3, 0, 1, 6, 4]]


def score(guess, secret):
    exact = sum(a == b for a, b in zip(guess, secret))
    common = sum(min(guess.count(c), secret.count(c)) for c in set(guess))
    return exact, common - exact


def screen(style, title='plain'):
    g = Grid()
    # --- the board frame (blue) -------------------------------------------------------------
    bx0 = BOARD_B0 * 7 // 2 + 1
    bx1 = (FB_B + 5) * 7 // 2
    g.rect(bx0, 1, bx1 - bx0, 1, B)
    g.rect(bx0, ROW_Y0 - 5, bx1 - bx0, 1, B)
    g.rect(bx0, ROW_Y0 + ROWS * ROW_H + 1, bx1 - bx0, 1, B)
    for y in range(1, ROW_Y0 + ROWS * ROW_H + 2):
        g.set(bx0, y, B)
        g.set(bx1 - 1, y, B)
    # the feedback column's left edge
    fx = FB_B * 7 // 2
    for y in range(ROW_Y0 - 4, ROW_Y0 + ROWS * ROW_H + 1):
        if y % 2 == 0:
            g.set(fx, y, B)
    # --- the secret ---------------------------------------------------------------------------
    for k in range(COLS):
        secret_cover(g, k, SECRET_Y)
    # --- the rows: row 0 at the bottom, like the real board ----------------------------------
    cur = len(GUESSES)
    for r in range(ROWS):
        y = ROW_Y0 + (ROWS - 1 - r) * ROW_H
        if r < len(GUESSES):
            for k, p in enumerate(GUESSES[r]):
                blit(g, hole_x(k), y, peg_art(style, p))
            e, n = score(GUESSES[r], SECRET)
            feedback(g, y, e, n, style)
        elif r == cur:
            picks = [3, 0, None, None, None]
            for k in range(COLS):
                if picks[k] is None:
                    empty_hole(g, k, y)
                else:
                    blit(g, hole_x(k), y, peg_art(style, picks[k]))
            # the cursor: a white bracket under hole 2
            x = hole_x(2)
            g.rect(x - 1, y + PEG_H, PEG_W + 2, 1, W)
            g.rect(x - 1, y - 1, PEG_W + 2, 1, W)
            blit(g, hole_x(2), y, peg_art(style, 6))      # the peg being chosen
            # the row marker
            ax = bx0 - 4
            for d in range(3):
                g.rect(ax + d, y + 3 + d, 1, 6 - 2 * d, W)
            feedback(g, y, 0, 0, style, False)
        else:
            for k in range(COLS):
                empty_hole(g, k, y)
            feedback(g, y, 0, 0, style, False)
    # --- the left panel -----------------------------------------------------------------------
    draw_title(g, title)
    caps(g, 2, 32, 'NÍVEL 4', G)
    caps(g, 2, 46, 'VEZ 5 DE 10', G)
    caps(g, 2, 64, 'CORES', W)
    for i in range(8):
        cx = 2 + (i % 4) * 12
        cy = 78 + (i // 4) * 18
        blit(g, cx, cy, peg_art(style, i))
    caps(g, 2, 122, 'PISTAS', W)
    feedback_legend(g, style)
    # --- the message line ---------------------------------------------------------------------
    caps(g, 2, 178, 'ESCOLHA AS CORES', W)
    return g


SEG7 = {'S': 'afgcd', 'E': 'afged', 'N': 'abcef', 'H': 'bcefg', 'A': 'abcefg'}


def seg7(g, x, y, segs, on, off):
    """A 7-segment letter, 9 pairs x 23 rows: horizontals 2 rows, verticals 1 pair."""
    w, h2 = 9, 11
    parts = {'a': (1, 0, w - 2, 2), 'g': (1, h2, w - 2, 2), 'd': (1, 2 * h2, w - 2, 2),
             'f': (0, 2, 1, h2 - 2), 'b': (w - 1, 2, 1, h2 - 2),
             'e': (0, h2 + 2, 1, h2 - 2), 'c': (w - 1, h2 + 2, 1, h2 - 2)}
    for k, (dx, dy, ww, hh) in parts.items():
        if k in segs:
            g.rect(x + dx, y + dy, ww, hh, on)
        elif off:                 # unlit: a faint dotted outline of the segment
            for yy in range(y + dy, y + dy + hh):
                for xx in range(x + dx, x + dx + ww):
                    if (xx + yy) % 2 == 0 and (hh > 2 or yy == y + dy) and (ww > 1 or yy % 2 == 0):
                        g.set(xx, yy, off)


def draw_title(g, title):
    if title == 'plain':
        text_read(g, 4, 2, 'SENHA', W)
    elif title == 'digital':      # a green display; the unlit segments faint blue
        for i, ch in enumerate('SENHA'):
            seg7(g, 1 + 11 * i, 2, SEG7[ch], G, B)
    elif title == 'plates':       # each letter on a peg-colored plate, like the code revealed
        cols = [R, G, B, C, W]
        for i, ch in enumerate('SENHA'):
            x = 1 + 11 * i
            g.rect(x, 2, 8, 22, cols[i])
            for r, row in enumerate(READ_FONT[ch]):
                for k, c in enumerate(row):
                    if c == '#':
                        g.set(x + 2 + k, 6 + 2 * r, K)
                        g.set(x + 2 + k, 7 + 2 * r, K)
    elif title == 'matrix':       # a red dot-matrix display: dots 1 pair x 2 rows, 2 x 3 apart
        for i, ch in enumerate('SENHA'):
            x = 1 + 11 * i
            for r, row in enumerate(READ_FONT[ch]):
                for k, c in enumerate(row):
                    if c == '#':
                        g.rect(x + 2 * k, 3 + 3 * r, 1, 2, R)


def feedback_legend(g, style):
    marker(g, 2, 137, 'exact', style)
    caps(g, 8, 137, 'LUGAR', W)
    marker(g, 2, 153, 'near', style)
    caps(g, 8, 153, 'COR', W)


def check_palettes(g):
    """Every byte must hold one palette's colors only."""
    bad = 0
    for y in range(192):
        for col in range(40):
            seen = set()
            for xp in range(140):
                if (2 * xp) // 7 == col and GROUP[g.get(xp, y)] is not None:
                    seen.add(GROUP[g.get(xp, y)])
            if len(seen) > 1:
                bad += 1
    return bad


def tv(img):
    return img.filter(ImageFilter.GaussianBlur(1.6))


def main():
    os.makedirs(OUT, exist_ok=True)
    shots = []
    for t in ('digital', 'plates', 'matrix'):
        g = screen('C', t)
        print(t, 'palette clashes:', check_palettes(g))
        img = g.page().render(3)
        img.save(os.path.join(OUT, 'mock-title-%s.png' % t))
        img.filter(ImageFilter.GaussianBlur(2.5)).save(os.path.join(OUT, 'mock-title-%s-tv.png' % t))
        shots.append(img)
    w, h = shots[0].size
    sheet = Image.new('RGB', (3 * w + 40, h + 40), (40, 40, 40))
    d = ImageDraw.Draw(sheet)
    for i, im in enumerate(shots):
        sheet.paste(im, (10 + i * (w + 10), 30))
        d.text((10 + i * (w + 10), 8), 'ABC'[i], fill=(255, 255, 255))
    sheet.save(os.path.join(OUT, 'mock-title-sheet.png'))
    # the title areas enlarged, side by side
    crops = [im.crop((0, 0, 60 * 6, 30 * 3)).resize((60 * 12, 30 * 6), Image.NEAREST) for im in shots]
    z = Image.new('RGB', (crops[0].width, 3 * crops[0].height + 40), (40, 40, 40))
    for i, c in enumerate(crops):
        z.paste(c, (0, 10 + i * (c.height + 10)))
    z.save(os.path.join(OUT, 'mock-title-zoom.png'))


if __name__ == '__main__':
    main()
