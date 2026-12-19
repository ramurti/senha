#!/usr/bin/env python3
"""The demo film's session: Senha from the disk, played at a person's pace, no cuts.

CALL 49408 is typed on the keyboard (-k events, harness -n), then a player drives the game live
through the harness's control channel (-C): it watches the title (the plates flip, the tune), shows
the levels with the arrows, and cracks levels 1, 2 and 3 from the clues the game shows (each row
fits every clue so far), with pauses to think, one row checked too early (the warning), and a
moment after each win. The emulator records every frame (-V), the sound (-a) and the sound's
position at each frame (-I). Writes build/filme/teclas.json (the keys pressed, for compor.py).

    .venv/bin/python3 tools/filme/roteiro.py
"""
import itertools
import json
import os
import random
import subprocess
import sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
OUT = os.path.join(ROOT, 'build', 'filme')
STEP = 0.032
UP, DOWN, LEFT, RIGHT, SPACE = 1, 2, 4, 8, 16
NAME = {UP: 'up', DOWN: 'down', LEFT: 'left', RIGHT: 'right', SPACE: 'space'}
Z = dict(level=0x05, cursor=0x07, phase=0x09, tri=0x0A, holes=0x0B, ncolors=0x0C, repeat=0x0E,
         guess=0x20, exactR=0x28, nearR=0x32)
EMPTY = 0xFF
LAST_LEVEL = 3          # the film ends after this level is cracked
rnd = random.Random(1984)


def j(base, spread=0.25):
    return max(0.05, rnd.gauss(base, base * spread))


def score(g, s):
    e = sum(a == b for a, b in zip(g, s))
    c = sum(min(g.count(x), s.count(x)) for x in set(g))
    return e, c - e


class Player:
    def __init__(self):
        self.plan = []          # (step from, step to, key bit)
        self.vis = []           # (name, t0, t1)
        self.busy_until = 0
        self.hist = {}
        self.planned = None     # what the current plan is for
        self.early = False      # the row checked too early once (level 1)

    def press(self, n0, bit, hold=None):
        n1 = n0 + max(2, round((hold or j(0.10, 0.2)) / STEP))
        self.plan.append((n0, n1, bit))
        self.vis.append((NAME[bit], n0 * STEP, n1 * STEP))
        return n1

    def keys(self, n):
        k = 0
        for a, b, bit in self.plan:
            if a <= n < b:
                k |= bit
        return k

    def idle(self, n):
        return n >= self.busy_until

    def choose(self, zp, t):
        holes, nc, rep = zp[Z['holes']], zp[Z['ncolors']], zp[Z['repeat']]
        clues = [(self.hist[i], (zp[Z['exactR'] + i], zp[Z['nearR'] + i])) for i in range(t)]
        if t == 0:                              # a first row of different colors
            return rnd.sample(range(nc), holes)
        pool = itertools.product(range(nc), repeat=holes) if rep else itertools.permutations(range(nc), holes)
        ok = [list(c) for c in pool if all(score(g, list(c)) == fb for g, fb in clues)]
        return rnd.choice(ok)

    def plan_row(self, zp, n):
        """The taps that turn the shown row into the chosen one, then the button."""
        t = zp[Z['tri']]
        if t == 0:
            self.hist = {}
        target = self.choose(zp, t)
        self.hist[t] = target
        holes, nc = zp[Z['holes']], zp[Z['ncolors']]
        g = list(zp[Z['guess']:Z['guess'] + holes])
        cur = zp[Z['cursor']]
        at = n + round(j(1.4 if t else 0.9) / STEP)      # a look at the board first
        early_at = holes - 1 if (zp[Z['level']] == 0 and t == 0 and not self.early) else None
        for k in range(holes):
            if early_at == k:                   # the button before the last hole: the warning
                at += round(j(0.5) / STEP)
                at = self.press(at, SPACE, 0.12) + round(j(1.9, 0.1) / STEP)
                self.early = True
            if g[k] == target[k]:
                continue
            while cur != k:
                bit = RIGHT if cur < k else LEFT
                at = self.press(at + round(j(0.22) / STEP), bit)
                cur += 1 if bit == RIGHT else -1
            if g[k] == EMPTY:
                up, down = target[k] + 1, nc - target[k]
            else:
                up, down = (target[k] - g[k]) % nc, (g[k] - target[k]) % nc
            bit, cnt = (UP, up) if up <= down else (DOWN, down)
            for _ in range(cnt):
                at = self.press(at + round(j(0.24) / STEP), bit)
        at += round(j(0.8) / STEP)              # a last look, then check it
        at = self.press(at, SPACE, 0.12)
        self.busy_until = at + 4


def main():
    os.makedirs(OUT, exist_ok=True)
    fo, fi = os.path.join(OUT, 'to-bot'), os.path.join(OUT, 'from-bot')
    for f in (fo, fi):
        if os.path.exists(f):
            os.remove(f)
        os.mkfifo(f)
    # CALL 49408, typed
    p = Player()
    args, t = [], 1.5
    for c in 'CALL 49408\n':
        name, vis = {' ': ('space', 'space'), '\n': ('return', 'return')}.get(c, (c.lower(), c))
        t += j(0.21)
        hold = j(0.10, 0.2)
        args += ['-k', '%.3f:%.3f:%s' % (t, hold, name)]
        p.vis.append((vis, t, t + hold))
        t += hold
    typed = t
    disk = os.path.join(OUT, 'senha.dsk')
    subprocess.run(['cp', os.path.join(ROOT, 'dist', 'senha.dsk'), disk], check=True)
    emu = subprocess.Popen([os.path.join(ROOT, 'build', 'run'), disk, '-n', '-t', '3000', '-C', fo + ':' + fi,
                            '-V', os.path.join(OUT, 'video.rgb'), '-I', os.path.join(OUT, 'video.idx'),
                            '-a', '0:3000:' + os.path.join(OUT, 'som.wav')] + args,
                           stdout=open(os.path.join(OUT, 'emu.txt'), 'w'))
    rd, wr = open(fo, 'rb'), open(fi, 'wb')
    n = 0
    state = 'boot'
    title_n = None
    last_phase = None
    marks = []
    end_n = None
    while True:
        buf = rd.read(257)
        if len(buf) < 257:
            break
        zp = buf[:256]
        ph = zp[Z['phase']] if n * STEP > typed + 1.0 else 0
        if ph != last_phase:
            marks.append((round(n * STEP, 2), 'phase %d level %d try %d' % (ph, zp[Z['level']] + 1, zp[Z['tri']] + 1)))
        if state == 'boot' and ph == 4:
            state, title_n = 'title', n
        if state == 'title' and p.idle(n) and n - title_n > round(14.5 / STEP):
            at = n                              # the levels: right, right, left, left, then go
            for bit, pause in ((RIGHT, 1.8), (RIGHT, 1.8), (LEFT, 1.0), (LEFT, 1.4)):
                at = p.press(at, bit) + round(j(pause, 0.1) / STEP)
            at = p.press(at, DOWN, 0.12)
            p.busy_until = at + 4
            state = 'game'
        elif state == 'game' and p.idle(n):
            if ph == 1 and p.planned != ('row', zp[Z['level']], zp[Z['tri']]):
                p.planned = ('row', zp[Z['level']], zp[Z['tri']])
                p.plan_row(zp, n)
            elif ph == 3 and last_phase != 3:
                if zp[Z['level']] + 1 >= LAST_LEVEL and zp[Z['exactR'] + zp[Z['tri']]] == zp[Z['holes']]:
                    end_n = n + round(3.0 / STEP)
                    state = 'end'
                else:
                    at = n + round(j(2.4, 0.1) / STEP)
                    p.busy_until = p.press(at, SPACE, 0.12) + 4
        if state == 'end' and n >= end_n:
            break
        last_phase = ph
        wr.write(bytes([p.keys(n), 0, 0]))
        wr.flush()
        n += 1
    wr.close()
    rd.close()
    emu.wait(timeout=60)
    total = n * STEP
    json.dump({'total': total, 'keys': p.vis, 'marks': marks}, open(os.path.join(OUT, 'teclas.json'), 'w'))
    print('length %.1f s (%d:%02d), %d keys' % (total, total // 60, total % 60, len(p.vis)))
    for m in marks:
        print('  %7.2f  %s' % m)


if __name__ == '__main__':
    main()
