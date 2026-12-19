# Senha for the TK2000 (an original game)
#   make        build/senha.ct2: the tape (LOADT), starts by itself
#   make wav    build/senha.wav: the tape as sound, for a real TK2000
#   make disk   build/senha.dsk: a disk that boots by itself (CALL 49408)
#   make dist   dist/: the tape, the WAV, the disk and INSTRUCTIONS.txt (kept in git)
#   make run    build/run: the headless emulator used by the tests
#   make filme  build/Senha TK2000 - demonstracao.mp4: the demo film (tools/filme/)

PYTHON ?= .venv/bin/python3
EMU ?= ../emulador-tk2000/src
SDL_CFLAGS = $(shell sdl2-config --cflags)
SDL_LIBS = $(shell sdl2-config --libs)

all: build/senha.ct2

src/gfx.inc build/title.lz build/board.lz: tools/mkgfx.py tools/hires.py tools/lz.py
	$(PYTHON) tools/mkgfx.py

src/snd.inc: tools/mksnd.py
	$(PYTHON) tools/mksnd.py $@

build/senha.bin: src/main.s src/gfx.inc src/snd.inc build/title.lz build/board.lz cfg/game.cfg
	ca65 -g -I src -I . -o build/main.o -l build/main.lst src/main.s
	ld65 -C cfg/game.cfg -m build/senha.map -Ln build/senha.lbl -o $@ build/main.o

build/senha.ct2: build/senha.bin tools/mkct2.py
	python3 tools/mkct2.py build/senha.bin 0x4000 0x4000 SENHA $@

wav: build/senha.ct2
	python3 tools/ct2wav.py build/senha.ct2 build/senha.wav

disk: build/senha.dsk

build/senha.dsk: build/senha.bin src/boot.s cfg/raw.cfg tools/mkdsk.py
	python3 tools/mkdsk.py $@ build/senha.bin@4000 4000

dist: build/senha.ct2 build/senha.dsk INSTRUCTIONS.txt tools/ct2wav.py
	mkdir -p dist
	cp build/senha.ct2 build/senha.dsk INSTRUCTIONS.txt dist/
	python3 tools/ct2wav.py dist/senha.ct2 dist/senha.wav

run: build/run

build/run: tools/harness/run.cpp
	c++ -std=c++17 -O2 -w -I$(EMU) $(SDL_CFLAGS) -include $(EMU)/pch.h tools/harness/run.cpp \
	    $(EMU)/Bus.cpp $(EMU)/Cpu6502.cpp $(EMU)/Rom.cpp $(EMU)/Ram.cpp $(EMU)/Video.cpp \
	    $(EMU)/Audio.cpp $(EMU)/Keyboard.cpp $(EMU)/Tape.cpp $(EMU)/Disk.cpp $(SDL_LIBS) -o $@

filme: build/run dist
	mkdir -p build/filme/sons
	python3 ../emulador-tk2000/tools/mkkeyclick.py B --wav build/filme/sons
	$(PYTHON) tools/filme/roteiro.py
	$(PYTHON) tools/filme/compor.py "build/Senha TK2000 - demonstracao.mp4" --sons build/filme/sons

.PHONY: all wav disk dist run filme
