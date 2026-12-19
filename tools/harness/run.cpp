#include <algorithm>
// Executor do TK2000 sem janela, para testes: carrega um .ct2 com LOADT, segura teclas, tira
// capturas de tela e despeja a memória, tudo em tempo emulado.
//
// run TAPE.ct2|DISK.dsk (boot com CALL 49408; tempos contados dali) [-t SECONDS] [-s TIME:FILE.ppm]... [-k TIME:DURATION:KEY]... [-m ADDR:LEN]...
//     [-a TIME:DURATION:FILE.wav] [-w TIME:ADDR:HEXBYTES]
//   tempos em segundos emulados contados a partir do Play; KEY = left right up down space return ctrl ou uma letra;
//   -V ARQ grava um quadro RGB cru (280x192) a cada passo de MS_TO_RUN ms (31,25 quadros/s), para o ffmpeg;
//   -a grava a saída de áudio do emulador (as amostras do CAudio, como o tocador SDL as recebe)
//   -C SAIDA:ENTRADA (dois FIFOs): um controlador externo joga. A cada passo o executor escreve a página zero
//     (256 bytes) e 1 byte (1 = a fita parou) em SAIDA, e lê 3 bytes de ENTRADA: as teclas seguradas
//     (bits: 1 cima, 2 baixo, 4 esquerda, 8 direita, 16 espaço, 32 ctrl) e um poke na página zero (endereço, valor;
//     endereço 0 = nenhum)
//   -I ARQ: depois de cada quadro de -V, quantas amostras de som (-a) já foram gravadas (uint32)
#include "pch.h"
#include "Bus.h"
#ifdef SHOW_REGS
#define private public
#endif
#include "Cpu6502.h"
#ifdef SHOW_REGS
#undef private
#endif
#include "Rom.h"
#include "Ram.h"
#ifdef SHOW_REGS
#define private public
#endif
#include "Video.h"
#ifdef SHOW_REGS
#undef private
#endif
#include "Audio.h"
#include "Keyboard.h"
#include "Tape.h"
#include "Disk.h"

// O CRam mantém a memória dele privada (friend CMachine); ela é o primeiro membro depois da vtable
struct SRamLayout { void* vtable; byte ram[0x10000]; };
static_assert(sizeof(CRam) == sizeof(SRamLayout), "CRam layout changed");

CBus bus;
CCpu6502 cpu{ bus };
CRam ramDev{ bus };
byte* ram = reinterpret_cast<SRamLayout*>(&ramDev)->ram;
CRom rom{ bus, ram };
CVideo video{ bus, ram };
CAudio audio{ bus, cpu };
CKeyboard kb{ bus };
CTape tape{ bus, cpu };
CDisk disk{ bus, rom };

static double now = 0;		// segundos emulados desde o Play

// a saída de áudio entre dois tempos, gravada como WAV (mono, 16 bits)
struct SWavRec : CObserver<sAudioMsg> {
	double from = -1, to = -1;
	std::string file;
	std::vector<int16_t> samples;
	void notify(sAudioMsg& m) override {
		if (from >= 0 && now >= from && now < to) {
			samples.insert(samples.end(), m.bufferPtr, m.bufferPtr + m.count);
		}
	}
	void write(int rate) {
		FILE* f = fopen(file.c_str(), "wb");
		uint32_t data = (uint32_t)samples.size() * 2, riff = 36 + data, fmt = 16, r = rate, br = rate * 2;
		uint16_t pcm = 1, ch = 1, align = 2, bits = 16;
		fwrite("RIFF", 1, 4, f); fwrite(&riff, 4, 1, f); fwrite("WAVEfmt ", 1, 8, f);
		fwrite(&fmt, 4, 1, f); fwrite(&pcm, 2, 1, f); fwrite(&ch, 2, 1, f); fwrite(&r, 4, 1, f);
		fwrite(&br, 4, 1, f); fwrite(&align, 2, 1, f); fwrite(&bits, 2, 1, f);
		fwrite("data", 1, 4, f); fwrite(&data, 4, 1, f);
		fwrite(samples.data(), 2, samples.size(), f);
		fclose(f);
	}
} wavRec;

#ifdef SHOW_REGS
int g_break = -1;
int g_break_hi = -1;			// -b LO-HI: para no primeiro PC dentro da faixa
int g_smin = -1;			// -S VAL: para quando o ponteiro da pilha fica abaixo de VAL
double g_break_after = 0;
bool g_watch20 = false;
int g_watchq = -1;
std::vector<int> g_qok;
#endif
static std::vector<std::pair<int, int>> g_mems;		// -m: também mostradas quando para (-b, -Q, -S)
static void dumpm();
#ifdef SHOW_REGS
FILE* g_flipf = nullptr; double g_flip_from = 0;
FILE* g_pclog = nullptr; std::vector<int> g_pcs;	// -L ADDR,ADDR,...:ARQ: ciclo, PC e o endereço de volta na pilha
#endif
static void run(double secs) {
	const uint64_t chunk = (uint64_t)(CPU_CLOCK * MS_TO_RUN / 1000.0);
	const uint64_t end = cpu.getCumulativeCycles() + (uint64_t)(secs * CPU_CLOCK);
	while (cpu.getCumulativeCycles() < end) {
		const uint64_t s = cpu.getCumulativeCycles();
		while (cpu.getCumulativeCycles() - s < chunk) {
#ifdef SHOW_REGS
			{	// -b ADDR: quando o PC chega lá, mostra os últimos 64 PCs e sai
				static unsigned short hist[64]; static int hp = 0;
				extern int g_break;
				const unsigned short pc = cpu.mRegPC.value;
				extern double g_break_after;
				extern int g_break_hi, g_smin;
				if (((g_break >= 0 && pc >= g_break && pc <= g_break_hi) || (g_smin >= 0 && cpu.mRegS < g_smin)) && cpu.getCumulativeCycles() >= g_break_after * CPU_CLOCK) {
					printf("ponto de parada $%04X no ciclo %llu (A %02X X %02X Y %02X S %02X); antes:\n", pc,
					       (unsigned long long)cpu.getCumulativeCycles(), cpu.mRegA, cpu.mRegX, cpu.mRegY, cpu.mRegS);
					for (int k = 0; k < 64; k++) printf(" %04X", hist[(hp + k) & 63]);
					printf("\n");
					dumpm();
					exit(0);
				}
				extern int g_watchq; static int qlast = -1;
				if (g_watchq >= 0 && cpu.getCumulativeCycles() >= g_break_after * CPU_CLOCK) {
					const int v = bus.readByte((word)g_watchq, cpu.getCumulativeCycles());
					extern std::vector<int> g_qok;
					bool okv = g_qok.empty() ? false : std::find(g_qok.begin(), g_qok.end(), v) != g_qok.end();
					if (qlast >= 0 && v != qlast && !okv) {
						printf("$%04X: $%02X -> $%02X no ciclo %llu, PC %04X (A %02X X %02X Y %02X S %02X); antes:\n",
						       g_watchq, qlast, v, (unsigned long long)cpu.getCumulativeCycles(), pc,
						       cpu.mRegA, cpu.mRegX, cpu.mRegY, cpu.mRegS);
						for (int k = 0; k < 64; k++) printf(" %04X", hist[(hp + k) & 63]);
						printf("\n");
						dumpm();
					exit(0);
					}
					qlast = v;
				}
				extern bool g_watch20;
				if (g_watch20 && cpu.getCumulativeCycles() >= g_break_after * CPU_CLOCK) {
					const byte v = bus.readByte(0x20, cpu.getCumulativeCycles());
					if (v != 0x00 && v != 0x80) {
						printf("$20 = $%02X no ciclo %llu, PC %04X; antes:\n", v,
						       (unsigned long long)cpu.getCumulativeCycles(), pc);
						for (int k = 0; k < 64; k++) printf(" %04X", hist[(hp + k) & 63]);
						printf("\n");
						dumpm();
					exit(0);
					}
				}
				hist[hp++ & 63] = pc;
				extern FILE* g_pclog; extern std::vector<int> g_pcs;
				if (g_pclog && std::find(g_pcs.begin(), g_pcs.end(), (int)pc) != g_pcs.end()) {
					const int sp = cpu.mRegS;
					const int ret = (ram[0x100 + ((sp + 1) & 0xFF)] | ram[0x100 + ((sp + 2) & 0xFF)] << 8) + 1;
					fprintf(g_pclog, "%llu %04X %04X\n", (unsigned long long)cpu.getCumulativeCycles(), pc, ret & 0xFFFF);
				}
				// -F DE:ARQ: a cada troca da página mostrada (a página nova está completa), grava no ARQ
				// o ciclo (8 bytes), a página (1 byte) e os 8K dela; a partir de DE segundos
				extern FILE* g_flipf; extern double g_flip_from; static int flast = -1;
				if (g_flipf && (int)video.mSecondPage != flast) {
					flast = video.mSecondPage;
					if (cpu.getCumulativeCycles() >= g_flip_from * CPU_CLOCK) {
						uint64_t c = cpu.getCumulativeCycles(); byte pg = flast ? 2 : 1;
						fwrite(&c, 8, 1, g_flipf); fwrite(&pg, 1, 1, g_flipf);
						fwrite(ram + (flast ? 0xA000 : 0x2000), 1, 0x2000, g_flipf);
					}
				}
			}
#endif
			cpu.executeOpcode();
		}
		bus.updateAll(cpu.getCumulativeCycles());
	}
}

static void shot(const std::string& file) {
	SRGB* fb = video.getFrameBuffer();
	FILE* f = fopen(file.c_str(), "wb");
	fprintf(f, "P6 %d %d 255\n", VIDEOWIDTH, VIDEOHEIGHT);
	fwrite(fb, 3, VIDEOWIDTH * VIDEOHEIGHT, f);
	fclose(f);
}

static SDL_Keycode keyCode(const std::string& name) {
	if (name == "left") return SDLK_LEFT;
	if (name == "right") return SDLK_RIGHT;
	if (name == "up") return SDLK_UP;
	if (name == "down") return SDLK_DOWN;
	if (name == "space") return SDLK_SPACE;
	if (name == "return") return SDLK_RETURN;
	if (name == "fire") return SDLK_PERIOD;
	if (name == "ctrl") return SDLK_LCTRL;
	return (SDL_Keycode)tolower(name[0]);
}

static void key(SDL_Keycode code, bool down) {
	SDL_KeyboardEvent e{};
	e.keysym.sym = code;
	e.state = down ? SDL_PRESSED : SDL_RELEASED;
	kb.keyEvent(e);
}

static void dump(const std::vector<std::pair<int, int>>& mems) {
	for (auto& [addr, len] : mems) {
		printf("  [%04X]", addr);
		for (int i = 0; i < len; i++) {
			printf(" %02X", ram[(addr + i) & 0xFFFF]);
		}
		printf("\n");
	}
}

static void dumpm() { dump(g_mems); }

struct SEvent { double t; int kind; std::string arg; SDL_Keycode code; };	// kind: 0 captura, 1 tecla apertada, 2 tecla solta, 3 poke

int main(int argc, char** argv) {
	if (argc < 2) {
		fprintf(stderr, "uso: run TAPE.ct2 [-t SECONDS] [-s TIME:FILE.ppm] [-k TIME:DURATION:KEY] [-m ADDR:LEN]"
			" [-a TIME:DURATION:FILE.wav] [-w TIME:ADDR:HEXBYTES]\n");
		return 2;
	}
	double total = 30;
	bool noType = false;		// -n: não digita CALL 49408 / LOADT (um roteiro digita com -k, para um filme)
	FILE* vidf = nullptr;
	std::string ctlOut, ctlIn;
	FILE* idxf = nullptr;		// -I ARQ: a cada quadro de -V, quantas amostras de som (-a) já foram gravadas (uint32)
	std::vector<SEvent> events;
	std::vector<std::pair<int, int>>& mems = g_mems;
	for (int i = 2; i + 1 < argc; i += 2) {
		std::string opt = argv[i], val = argv[i + 1];
		if (opt == "-t") {
			total = atof(val.c_str());
		} else if (opt == "-s") {
			auto c = val.find(':');
			events.push_back({ atof(val.substr(0, c).c_str()), 0, val.substr(c + 1), 0 });
		} else if (opt == "-k") {
			auto c1 = val.find(':'), c2 = val.find(':', c1 + 1);
			double t = atof(val.substr(0, c1).c_str()), d = atof(val.substr(c1 + 1, c2 - c1 - 1).c_str());
			SDL_Keycode k = keyCode(val.substr(c2 + 1));
			events.push_back({ t, 1, "", k });
			events.push_back({ t + d, 2, "", k });
		} else if (opt == "-a") {
			auto c1 = val.find(':'), c2 = val.find(':', c1 + 1);
			wavRec.from = atof(val.substr(0, c1).c_str());
			wavRec.to = wavRec.from + atof(val.substr(c1 + 1, c2 - c1 - 1).c_str());
			wavRec.file = val.substr(c2 + 1);
			audio.attach(&wavRec);
#ifdef SHOW_REGS
		} else if (opt == "-b") {
			{
				std::string b = val;
				auto d = b.find('-');
				g_break = (int)strtol(b.substr(0, d).c_str(), nullptr, 16);
				g_break_hi = d == std::string::npos ? g_break : (int)strtol(b.substr(d + 1).c_str(), nullptr, 16);
			}
		} else if (opt == "-S") {
			g_smin = (int)strtol(val.c_str(), nullptr, 16);
		} else if (opt == "-Q") {
			g_watchq = (int)strtol(val.c_str(), nullptr, 16);
		} else if (opt == "-q") {
			for (size_t p = 0; p < val.size(); p += 3) g_qok.push_back((int)strtol(val.substr(p, 2).c_str(), nullptr, 16));
		} else if (opt == "-P") {
			g_watch20 = true;
			i--;
		} else if (opt == "-B") {
			g_break_after = atof(val.c_str());
		} else if (opt == "-L") {
			auto c = val.find(':');
			std::string l = val.substr(0, c);
			for (size_t p = 0; p < l.size(); p = l.find(',', p) == std::string::npos ? l.size() : l.find(',', p) + 1)
				g_pcs.push_back((int)strtol(l.substr(p).c_str(), nullptr, 16));
			g_pclog = fopen(val.substr(c + 1).c_str(), "w");
		} else if (opt == "-F") {
			auto c = val.find(':');
			g_flip_from = atof(val.substr(0, c).c_str());
			g_flipf = fopen(val.substr(c + 1).c_str(), "wb");
#endif
		} else if (opt == "-C") {
			auto c = val.find(':');
			ctlOut = val.substr(0, c);
			ctlIn = val.substr(c + 1);
		} else if (opt == "-n") {
			noType = true;
			i--;
		} else if (opt == "-I") {
			idxf = fopen(val.c_str(), "wb");
		} else if (opt == "-V") {
			vidf = fopen(val.c_str(), "wb");
		} else if (opt == "-w") {
			auto c = val.find(':');
			events.push_back({ atof(val.substr(0, c).c_str()), 3, val.substr(c + 1), 0 });
		} else if (opt == "-m") {
			auto c = val.find(':');
			mems.push_back({ (int)strtol(val.substr(0, c).c_str(), nullptr, 16), atoi(val.substr(c + 1).c_str()) });
		}
	}
	std::sort(events.begin(), events.end(), [](auto& a, auto& b) { return a.t < b.t; });

	bus.resetAll();
	cpu.reset();
	run(3.0);
	const std::string media = argv[1];
	const bool isDisk = media.size() > 4 && media.substr(media.size() - 4) == ".dsk";
	if (isDisk ? !disk.insert(argv[1]) : !tape.insertCt2(argv[1])) {
		fprintf(stderr, "não foi possível ler %s\n", argv[1]);
		return 1;
	}
	if (!noType) kb.typeText(isDisk ? "CALL 49408\n" : "LOADT\n");
	while (kb.isTyping()) {
		run(0.1);
	}
	if (!isDisk) {
		tape.play();
	}
	bool tapeEnded = isDisk;
	FILE* cOut = nullptr; FILE* cIn = nullptr;
	int held = 0;
	if (!ctlOut.empty()) {
		cOut = fopen(ctlOut.c_str(), "wb");
		cIn = fopen(ctlIn.c_str(), "rb");
	}
	static const SDL_Keycode ctlKeys[6] = { SDLK_UP, SDLK_DOWN, SDLK_LEFT, SDLK_RIGHT, SDLK_SPACE, SDLK_LCTRL };
	size_t next = 0;
	const double step = MS_TO_RUN / 1000.0;
	while (true) {
		while (next < events.size() && events[next].t <= now + 1e-9) {
			auto& e = events[next++];
			if (e.kind == 0) {
				shot(e.arg);
				printf("t=%.1f captura %s\n", now, e.arg.c_str());
#ifdef SHOW_REGS
				printf("  PC %04X A %02X X %02X Y %02X S %02X P %02X pag %d\n", cpu.mRegPC.value, cpu.mRegA,
				       cpu.mRegX, cpu.mRegY, cpu.mRegS, cpu.mRegFlags, video.mSecondPage ? 2 : 1);
#endif
				dump(mems);
			} else if (e.kind == 3) {			// ADDR:HEXBYTES escritos na RAM
				auto c = e.arg.find(':');
				int a = (int)strtol(e.arg.substr(0, c).c_str(), nullptr, 16);
				for (size_t k = c + 1; k + 1 < e.arg.size() + 1 && k + 2 <= e.arg.size(); k += 2) {
					ram[a++] = (byte)strtol(e.arg.substr(k, 2).c_str(), nullptr, 16);
				}
			} else {
				key(e.code, e.kind == 1);
			}
		}
		if (now >= total - 1e-9) {
			break;
		}
		run(step);
		now += step;
		if (vidf) {
			fwrite(video.getFrameBuffer(), 3, VIDEOWIDTH * VIDEOHEIGHT, vidf);
		}
		if (idxf) {
			uint32_t n = (uint32_t)wavRec.samples.size();
			fwrite(&n, 4, 1, idxf);
		}
		if (!tapeEnded && !tape.getPlayState()) {
			tapeEnded = true;
			printf("t=%.1f fita parou\n", now);
		}
		if (cOut) {
			byte st = tapeEnded ? 1 : 0;
			fwrite(ram, 1, 256, cOut);
			fwrite(&st, 1, 1, cOut);
			fflush(cOut);
			byte r[3];
			if (fread(r, 1, 3, cIn) != 3) {
				break;
			}
			for (int b = 0; b < 6; b++) {
				if ((r[0] ^ held) & (1 << b)) {
					key(ctlKeys[b], (r[0] >> b) & 1);
				}
			}
			held = r[0];
			if (r[1]) {
				ram[r[1]] = r[2];
			}
		}
	}
	if (vidf) {
		fclose(vidf);
	}
#ifdef SHOW_REGS
	if (g_pclog) fclose(g_pclog);
#endif
	printf("t=%.1f fim\n", now);
	if (wavRec.from >= 0) {
		wavRec.write(audio.getSampleRate());
		printf("áudio: %zu amostras -> %s\n", wavRec.samples.size(), wavRec.file.c_str());
	}
	dump(mems);
	return 0;
}
