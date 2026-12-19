#!/usr/bin/env python3
"""Senha: monta o filme (do compor.py do VisiCalc, na skill; acrescentados o som acertado quadro a
quadro pelo -I do executor e a tela de créditos no fim). Monta o filme: cada quadro do emulador (build/filme/video.rgb, 280x192 RGB, 31,25 por segundo)
dentro do monitor da foto do TK2000 (a mesma conta do emulador com a moldura, WindowSDL.cpp), com as
teclas apertadas afundando (build/filme/teclas.json), e passa para o ffmpeg com o som do emulador e,
com --sons, o som das teclas.

    compor.py SAIDA.mp4 [--estilo luz|A|B|C] [--sons DIR] [--trecho T0 T1] [--quadro N]
      --estilo   a tecla apertada: B (o padrão, a escolhida em 03/12/2026: desce 3 px, na sombra),
                 A (2 px), C (encolhe), luz (acesa em âmbar, a do primeiro filme)
      --sons     os WAV de tools/mkkeyclick.py do emulador, misturados nos tempos das teclas
      --trecho   só esse pedaço (em segundos), para comparar
      --quadro   só um quadro em build/filme/quadro.png, para conferir
"""
import json, os, subprocess, sys
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from teclado import KEYS

FRAME = os.path.expanduser('~/code/tk2000/emulador-tk2000/res/tk2000-frame.png')
D = 'build/filme'
W, H = 280, 192
FPS = 1000 / 32.0                   # MS_TO_RUN

frame = Image.open(FRAME).convert('RGBA')
FW, FH = frame.size
alpha = frame.getchannel('A')
gx0, gy0, gx1, gy1 = alpha.point(lambda a: 255 if a < 128 else 0).getbbox()
gw, gh = gx1 - gx0, gy1 - gy0
pic = (gx0 + gw * 6 // 100, gy0 + gh * 7 // 100, gw * 88 // 100, gh * 86 // 100)
OUTH = FH - FH % 2

# fundo: o vidro escuro e a foto por cima (fora do vidro nada muda de um quadro para outro)
bg = Image.new('RGBA', (FW, FH), (0, 0, 0, 255))
ImageDraw.Draw(bg).rectangle((gx0, gy0, gx1 - 1, gy1 - 1), fill=(16, 20, 18, 255))
base = Image.alpha_composite(bg, frame).convert('RGB')
glass = (gx0, gy0, gx1, gy1)
glass_bg = bg.crop(glass)
glass_fr = frame.crop(glass)

# a tecla apertada (--estilo): "luz" acesa em âmbar; A, B, C afundada, como se uma mão invisível
# a apertasse (a tampa desce, aparece a fresta escura por cima, a tecla fica um pouco na sombra)
FRESTA = (16, 9, 5)                   # a cor entre as teclas na foto
ESTILO = sys.argv[sys.argv.index('--estilo') + 1] if '--estilo' in sys.argv else 'B'
AFUNDA = {'A': (2, 0.92, 1.0), 'B': (3, 0.84, 1.0), 'C': (1, 0.88, 0.94)}   # descida, brilho, escala


def apertada(reg):
    w, h = reg.size
    if ESTILO == 'luz':
        hi = ImageEnhance.Brightness(reg).enhance(1.9)
        return Image.blend(hi, Image.new('RGB', reg.size, (255, 176, 70)), 0.28), 6
    dy, br, sc = AFUNDA[ESTILO]
    out = ImageEnhance.Brightness(reg).enhance(0.45)       # a fresta que aparece fica na sombra
    cap = ImageEnhance.Brightness(reg).enhance(br)
    if sc != 1.0:
        cw, ch = round(w * sc), round(h * sc)
        out.paste(cap.resize((cw, ch), Image.LANCZOS), ((w - cw) // 2, (h - ch) // 2 + dy))
    else:
        out.paste(cap.crop((0, 0, w, h - dy)), (0, dy))
    return out, 4


lit = {}
for k, b in KEYS.items():
    reg = base.crop(b)
    hi, r = apertada(reg)
    mask = Image.new('L', reg.size, 0)
    if ESTILO == 'luz':
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, reg.size[0] - 1, reg.size[1] - 1), r, fill=255)
    else:                               # bordas suaves: sem emenda com a foto em volta
        ImageDraw.Draw(mask).rounded_rectangle((2, 1, reg.size[0] - 3, reg.size[1] - 2), r, fill=255)
        mask = mask.filter(ImageFilter.GaussianBlur(1.5))
    lit[k] = (hi, mask)

info = json.load(open(D + '/teclas.json'))
keys = info['keys']

# o som das teclas (--sons DIR: os WAV de tools/mkkeyclick.py do emulador) misturado ao do emulador
GRANDES = {'space', 'return', 'shift', 'shift2', 'ctrl'}


def som_com_teclas(pasta):
    import array, random, wave
    w = wave.open(som_sincronizado())
    rate = w.getframerate()
    som = array.array('h', w.readframes(w.getnframes()))
    if sys.byteorder != 'little':
        som.byteswap()
    def le(nome):
        v = wave.open('%s/%s.wav' % (pasta, nome))
        return array.array('h', v.readframes(v.getnframes()))
    rnd = random.Random(2000)
    for name, t0, t1 in keys:
        for t, k in ((t0, 'press'), (t1, 'release')):
            clip = le('big_' + k if name in GRANDES else '%s%d' % (k, rnd.randrange(4)))
            i0 = int(t * rate)
            for i, v in enumerate(clip):
                if i0 + i < len(som):
                    som[i0 + i] = max(-32768, min(32767, som[i0 + i] + v))
    out = wave.open(D + '/som-teclas-%s.wav' % os.path.basename(pasta.rstrip('/')), 'wb')
    out.setnchannels(1); out.setsampwidth(2); out.setframerate(rate)
    out.writeframes(som.tobytes())
    return D + '/som-teclas-%s.wav' % os.path.basename(pasta.rstrip('/'))


def som_sincronizado():
    """O som do emulador acertado aos quadros: o -a começa a gravar ~3 s antes do primeiro quadro (a
    partida do executor), e o -I diz quantas amostras havia ao fim de cada quadro. Cada quadro recebe
    exatamente as suas amostras, esticadas a 1411,2 (44100 / 31,25): sem atraso nem deriva."""
    import array, struct, wave
    d = open(D + '/video.idx', 'rb').read()
    idx = struct.unpack('<%dI' % (len(d) // 4), d)
    w = wave.open(D + '/som.wav')
    rate = w.getframerate()
    src = array.array('h', w.readframes(w.getnframes()))
    per = rate / FPS
    pts = [idx[0] - (idx[1] - idx[0])] + list(idx)          # o início de cada quadro, e o fim do último
    n_out = int(len(idx) * per) + int(CREDITOS * rate)       # mais o silêncio dos créditos
    out = array.array('h', bytes(2 * n_out))
    for i in range(len(idx)):
        a, b = pts[i], pts[i + 1]
        o0, o1 = int(i * per), int((i + 1) * per)
        for k in range(o0, o1):
            sp = a + (b - a) * (k - o0) // max(1, o1 - o0)
            if 0 <= sp < len(src):
                out[k] = src[sp]
    o = wave.open(D + '/som-sync.wav', 'wb')
    o.setnchannels(1); o.setsampwidth(2); o.setframerate(rate)
    o.writeframes(out.tobytes())
    return D + '/som-sync.wav'


CREDITOS = 2.0                      # segundos da tela de créditos no fim


def creditos():
    """A tela de créditos: preta, "By Claude and Ramurti" embaixo à direita."""
    from PIL import ImageFont
    img = Image.new('RGB', (FW, OUTH), (0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 54)
    txt = 'By Claude and Ramurti'
    x0, y0, x1, y1 = d.textbbox((0, 0), txt, font=f)
    d.text((FW - (x1 - x0) - 80 - x0, OUTH - (y1 - y0) - 70 - y0), txt, font=f, fill=(235, 235, 235))
    return img


def compose(raw, t):
    scr = Image.frombytes('RGB', (W, H), raw).resize((W * 2, H * 2), Image.NEAREST)
    scr = scr.resize(pic[2:], Image.BILINEAR)
    g = glass_bg.copy().convert('RGB')
    px, py = pic[0] - gx0, pic[1] - gy0
    region = g.crop((px, py, px + pic[2], py + pic[3]))
    g.paste(ImageChops.add(region, scr), (px, py))
    g = Image.alpha_composite(g.convert('RGBA'), glass_fr).convert('RGB')
    out = base.copy()
    out.paste(g, glass[:2])
    for name, t0, t1 in keys:
        if t0 <= t < t1 and name in lit:
            hi, mask = lit[name]
            out.paste(hi, KEYS[name][:2], mask)
    return out.crop((0, 0, FW, OUTH))


def main():
    out = sys.argv[1]
    f = open(D + '/video.rgb', 'rb')
    n = os.path.getsize(D + '/video.rgb') // (W * H * 3)
    if '--quadro' in sys.argv:
        i = int(sys.argv[sys.argv.index('--quadro') + 1])
        f.seek(i * W * H * 3)
        compose(f.read(W * H * 3), i / FPS).save(D + '/quadro.png')
        return
    i0, i1 = 0, n
    if '--trecho' in sys.argv:          # --trecho T0 T1: só esse pedaço (em segundos)
        k = sys.argv.index('--trecho')
        i0, i1 = int(float(sys.argv[k + 1]) * FPS), min(n, int(float(sys.argv[k + 2]) * FPS))
        f.seek(i0 * W * H * 3)
    audio = som_com_teclas(sys.argv[sys.argv.index('--sons') + 1]) if '--sons' in sys.argv else som_sincronizado()
    ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error',
                           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (FW, OUTH),
                           '-framerate', '125/4', '-i', '-', '-ss', '%.3f' % (i0 / FPS), '-i', audio,
                           '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p',
                           '-r', '30', '-c:a', 'aac', '-b:a', '96k', '-shortest', '-movflags', '+faststart',
                           out], stdin=subprocess.PIPE)
    for i in range(i0, i1):
        raw = f.read(W * H * 3)
        ff.stdin.write(compose(raw, (i + 1) / FPS).tobytes())
        if i % 1000 == 0:
            print('%d/%d' % (i, n), flush=True)
    if i1 == n:                         # os créditos
        cr = creditos().tobytes()
        for _ in range(round(CREDITOS * FPS)):
            ff.stdin.write(cr)
    ff.stdin.close()
    ff.wait()
    print('ok', out)


main()
