#!/usr/bin/env python3
"""The whole game in the headless emulator (build/run -C), played with the keys by a bot: the
tape loads, the title, the rounds one after another, the ends (cracked, not cracked, game over,
the champion) and back to the title. Logs every row and its clues; checks the game's clues
against the rules (computed here from the secret in the zero page).

Bots: 'solver' (each row a code that fits every clue so far: wins almost always), 'random'
(random rows: loses, for the lives and game over), 'mix' (solver, but random on even rounds).

Usage: .venv/bin/python3 tools/flowtest.py BOT [START_LEVEL] [-- emulator options]
       (e.g. -- -s 80:build/shots/a.ppm; the run is deterministic, so a second run with
       screenshots shows the same game)
"""
import itertools
import os
import random
import subprocess
import sys


ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
STEP = 0.032
UP, DOWN, LEFT, RIGHT, SPACE = 1, 2, 4, 8, 16
Z = dict(level=0x05, lives=0x06, cursor=0x07, phase=0x09, tri=0x0A, holes=0x0B, ncolors=0x0C,
         tries=0x0D, repeat=0x0E, start=0x0F, secret=0x18, guess=0x20, exactR=0x28, nearR=0x32)
EMPTY = 0xFF


def score(g, s):
    e = sum(a == b for a, b in zip(g, s))
    c = sum(min(g.count(x), s.count(x)) for x in set(g))
    return e, c - e


class Bot:
    def __init__(self, kind, rng):
        self.kind = kind
        self.rng = rng
        self.rounds = 0
        self.hist = {}          # try -> guess
        self.target = None
        self.target_try = None
        self.toggle = 0

    def choose(self, zp, t):
        holes, nc = zp[Z['holes']], zp[Z['ncolors']]
        rep = zp[Z['repeat']]
        clues = [(self.hist[i], (zp[Z['exactR'] + i], zp[Z['nearR'] + i])) for i in range(t)]
        if self.kind == 'random' or (self.kind == 'mix' and self.rounds % 2 == 0):
            return [self.rng.randrange(nc) for _ in range(holes)]
        if rep:
            pool = list(itertools.product(range(nc), repeat=holes))
        else:
            pool = list(itertools.permutations(range(nc), holes))
        ok = [c for c in pool if all(score(list(g), list(c)) == fb for g, fb in clues)]
        return list(self.rng.choice(ok))

    def keys(self, zp):
        t = zp[Z['tri']]
        if t == 0 and self.target_try != 0:
            self.hist = {}
        if self.target_try != t:
            self.target = self.choose(zp, t)
            self.target_try = t
        self.toggle ^= 1
        if not self.toggle:
            return 0
        cur = zp[Z['cursor']]
        g = list(zp[Z['guess']:Z['guess'] + zp[Z['holes']]])
        nc = zp[Z['ncolors']]
        for k, want in enumerate(self.target):
            if g[k] != want:
                if cur < k:
                    return RIGHT
                if cur > k:
                    return LEFT
                if g[k] == EMPTY:
                    upsteps, downsteps = want + 1, nc - want
                else:
                    upsteps, downsteps = (want - g[k]) % nc, (g[k] - want) % nc
                return UP if upsteps <= downsteps else DOWN
        self.hist[t] = list(self.target)
        return SPACE


def main():
    args = sys.argv[1:]
    emu_opts = []
    if '--' in args:
        k = args.index('--')
        emu_opts = args[k + 1:]
        args = args[:k]
    kind = args[0]
    start_level = int(args[1]) if len(args) > 1 else 1
    rng = random.Random(7)
    out = os.path.join(ROOT, 'build', 'flow')
    os.makedirs(out, exist_ok=True)
    fo, fi = os.path.join(out, 'to-bot'), os.path.join(out, 'from-bot')
    for f in (fo, fi):
        if os.path.exists(f):
            os.remove(f)
        os.mkfifo(f)
    log = open(os.path.join(out, 'emu.txt'), 'w')
    emu = subprocess.Popen([os.path.join(ROOT, 'build', 'run'), os.path.join(ROOT, 'build', 'senha.ct2'),
                            '-t', '30000', '-C', fo + ':' + fi] + emu_opts, stdout=log)
    rd = open(fo, 'rb')
    wr = open(fi, 'wb')
    bot = Bot(kind, rng)
    n = 0
    titles = 0
    last_phase = None
    wait_n = 0
    title_n = 0
    errors = 0
    results = []
    while True:
        buf = rd.read(257)
        if len(buf) < 257:
            break
        zp = buf[:256]
        ph = zp[Z['phase']] if buf[256] else 0       # (while the tape loads, the ROM uses it)
        keys = 0
        poke = (0, 0)
        t = n * STEP
        lv = zp[Z['level']] + 1
        if ph != last_phase:
            if ph == 4:
                titles += 1
                title_n = 0
                print('%7.1f s  title (%d)' % (t, titles), flush=True)
                if titles == 2:
                    break
            if last_phase == 1 and ph == 2:
                tr = bot.seen_try           # (a row with no clues can end within one step)
                g = list(zp[Z['guess']:Z['guess'] + zp[Z['holes']]])
                sec = list(zp[Z['secret']:Z['secret'] + zp[Z['holes']]])
                bot.hist[tr] = g
                bot.pending = (tr, g, sec)
            if ph in (1, 3) and getattr(bot, 'pending', None):
                tr, g, sec = bot.pending
                fb = (zp[Z['exactR'] + tr], zp[Z['nearR'] + tr])
                ok = fb == score(g, sec)
                errors += not ok
                print('%7.1f s  level %d try %d: %s -> %d exact %d near%s'
                      % (t, lv, tr + 1, g, fb[0], fb[1], '' if ok else '  WRONG, should be %s' % (score(g, sec),)),
                      flush=True)
                bot.pending = None
            if ph == 3:
                tr = zp[Z['tri']]
                won = zp[Z['exactR'] + min(tr, 9)] == zp[Z['holes']]
                print('%7.1f s  level %d lives %d: %s; secret %s' % (
                    t, lv, zp[Z['lives']], 'cracked' if won else 'not cracked',
                    list(zp[Z['secret']:Z['secret'] + zp[Z['holes']]])), flush=True)
                results.append((lv, won))
                wait_n = 0
            if ph == 1 and last_phase != 1 and zp[Z['tri']] == 0:
                bot.rounds += 1
            last_phase = ph
        if ph == 4:
            title_n += 1
            if start_level > 1:
                poke = (Z['start'], start_level - 1)
            if title_n > 150:                   # watch the title a while first
                keys = DOWN if (n // 10) % 2 == 0 else 0
        elif ph == 3:
            wait_n += 1
            keys = DOWN if 60 <= wait_n < 64 else 0
        elif ph == 1:
            bot.seen_try = zp[Z['tri']]
            keys = bot.keys(zp)
        wr.write(bytes([keys, poke[0], poke[1]]))
        wr.flush()
        n += 1
    wr.close()
    rd.close()
    try:                    # (let it finish its files: a -a recording is written at the end)
        emu.wait(timeout=20)
    except subprocess.TimeoutExpired:
        emu.kill()
    print('rounds: %s' % results)
    print('clue errors: %d' % errors)


if __name__ == '__main__':
    main()
