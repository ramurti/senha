# Senha

A code-breaking game for the Microdigital TK2000 (II Color): the TK2000 hides a row of colored pegs
behind "?" plates and you have a few tries to find it. After each try come the clues: a white
marker for each peg of the right color in the right place, a red one for each right color in the
wrong place. Six levels, three lives. The code, art, font and tunes are this project's own; the
rules are the classic code-breaking game's (known in Brazil as Senha). The screens are in
Portuguese. How to play: `INSTRUCTIONS.txt`.

## Playing it

- **The files** (in `dist/`): `senha.ct2` (tape), `senha.wav` (the tape as sound, for a real
  TK2000), `senha.dsk` (disk), `INSTRUCTIONS.txt`.
- **Tape**: `LOADT`; it starts by itself after ~72 s with the title: the five "?" plates flip one
  by one to S-E-N-H-A (a click each), then the title tune plays; between tunes the plates turn
  back and show the name again. Left and right pick the starting level (its rules are shown);
  down, the button or RETURN start.
- **Disk**: insert `dist/senha.dsk` and type `CALL 49408`; the title comes up in ~3 s.
- **Controls**: only the arrows (or a joystick): left and right pick a hole, up and down change
  its color (each color has its own note; held, they repeat), the button (SPACE) or RETURN
  checks the row. A new row starts as a copy of the last one.

| Level | Name | Holes | Colors | Repeats | Tries |
|---|---|---|---|---|---|
| 1 | APRENDIZ | 4 | 6 | no | 10 |
| 2 | CURIOSO | 4 | 6 | yes | 10 |
| 3 | DETETIVE | 5 | 6 | no | 10 |
| 4 | ESPIÃO | 5 | 8 | yes | 10 |
| 5 | AGENTE | 5 | 8 | yes | 9 |
| 6 | MESTRE | 5 | 8 | yes | 8 |

Cracked: the plates flip to show the code, and the next level. Not cracked: the code is shown,
a life (the red hearts) is lost and the level is played again with a new code. Crack level 6 to
be the champion.

## The design decisions (agreed with the owner, 2026-12-19)

- Only one mode: you crack the TK2000's code; levels, as in Quatro em Linha.
- The pegs are colors only, like the board game: red, green, blue, cyan, white, and three made of
  alternating rows of two colors (red/green, red/blue, white/red), which a TV blends into brown,
  purple and pink. The "right color, wrong place" clue is red.
- The name stays SENHA, on plates in the pegs' colors; on the title they start as "?" and flip.
- The message line uses the small capitals (big letters looked larger than the name).
- The mockups that led there: `tools/mockup.py` (`build/mock-*.png`, sharp and `-tv` blurred).

## Building

```sh
python3 -m venv .venv && .venv/bin/pip install pillow py65
make            # build/senha.ct2
make wav        # build/senha.wav
make disk       # build/senha.dsk (boots with CALL 49408: src/boot.s, tools/mkdsk.py)
make dist       # dist/: the tape, the WAV, the disk and INSTRUCTIONS.txt
make run        # build/run, the headless emulator (from ../emulador-tk2000/src) used by the tests
```

Needs `ca65`/`ld65` (cc65) and, for `make run`, SDL2.

## How it works

- `tools/mkgfx.py`: the levels (`LEVELS`) and all the graphics: the board screen
  (`build/board.lz`, kept in hi-res page 2 and copied for each round) and the title
  (`build/title.lz`); the hole tiles (3 bytes x 12 rows, one set for holes starting at an even
  byte column, one for odd; each hole owns its 3 bytes, so red/cyan and green/blue pegs never
  share a palette bit); the clue blocks (4 bytes x 12 rows, one per count of white and red
  markers, for 4 and 5 holes); the lives; the title's big plates (4 bytes x 36 rows); the flips'
  row tables (a plate squashed to a smaller height shows rows picked by `Samp12`/`Samp36`); the
  small-capitals font (3 x 5 dots, accents and cedilla) and the messages.
- `tools/hires.py`: the hi-res page, a pair-color grid encoded with one palette per byte, fonts.
- `tools/mksnd.py`: the notes, each peg's note, and the game's own tunes (title, level, win,
  loss, champion, game over, last chance); the effects (the hole's tick, the edge's knock, the
  row's chirp, the clue dings, the thud of no clues, the plates' clicks, the buzz) are made in
  `src/main.s`.
- `src/main.s`: the game. Text is drawn pair by pair (`PrintStr`, `PlotPair`), so it can go at
  any pair and in any color. `Score` counts the exact pegs, then the colors in common (the sum of
  the smaller counts per color) less the exact ones.
- `tools/mkct2.py`, `tools/lz.py`, `tools/ct2wav.py`, `tools/mkdsk.py` + `src/boot.s`: the
  tape, the packer, the tape as sound, the disk.

## The demo film (2026-12-19)

`build/Senha TK2000 - demonstracao.mp4` (2 min 28 s, 1600x1194, 7.6 MB; not in git; `make filme`):
one session with no cuts, in the monitor and on the keyboard of the emulator's TK2000 photo, the
keys going down while pressed and clicking (style B, as in the VisiCalc film). `CALL 49408` is
typed; the title plays (the plates flip, the tune), the arrows show levels 2 and 3 and come back;
then levels 1, 2 and 3 are cracked at a person's pace (pauses to think, one row checked with a hole
still empty: the warning), each row chosen from the clues on the screen. It ends with a 2 s
credits screen, "By Claude and Ramurti" at the bottom right.

- `tools/filme/roteiro.py`: the session. The player drives the game live through the harness's
  control channel (`-C`), so it can read the clues; `CALL 49408` goes as `-k` keys with `-n` (a new
  harness option: do not type it). The harness records the frames (`-V`), the sound (`-a`) and
  the sound's sample count at the end of each frame (`-I`).
- `tools/filme/compor.py` (from the VisiCalc film): each frame in the monitor, the keys, the key
  sounds, ffmpeg. The sound is rebuilt frame by frame from `-I`: the `-a` recording starts ~3 s
  before the first frame (the harness's boot), so used as is it would run 3 s ahead of the
  picture. Measured: the first clue appears at 41.50 s, its ding starts at 41.52 s.

## Tests

- `tools/flowtest.py BOT [START_LEVEL] [-- emulator options]`: the whole game in the headless
  emulator (`build/run -C`), played with the keys by a bot: `solver` (every row fits all the
  clues so far), `random` (loses: lives, game over) or `mix`. It checks every clue the game shows
  against the rules (from the secret in the zero page) and logs the rounds; the run is
  deterministic, so emulator options such as `-s TIME:FILE.ppm` (screenshots) or
  `-a TIME:SECONDS:FILE.wav` (sound) catch the same moments of a second run.
- Checked 2026-12-19: `solver` from level 1 to the champion and back to the title; `mix` from
  level 5 (a loss, a life lost, the champion); `random` from level 6 (game over). 0 wrong clues.
