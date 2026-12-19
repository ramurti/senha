"""Posições das teclas na foto do TK2000 (res/tk2000-frame.png do emulador, 1600x1195):
nome -> (x0, y0, x1, y1). As teclas de cada fileira têm o mesmo passo."""

def _row(names, x_first, pitch, y0, y1, w=50):
    out = {}
    for i, n in enumerate(names):
        cx = round(x_first + i * pitch)
        out[n] = (cx - w // 2, y0, cx + w // 2, y1)
    return out

KEYS = {}
KEYS.update(_row(list('1234567890'), 468, 55.9, 766, 796))
KEYS.update(_row(list('QWERTYUIOP') + ['up', 'down'], 489, 57.5, 801, 831, 52))
KEYS.update(_row(list('ASDFGHJKL:') + ['left', 'right'], 491, 59.7, 838, 870, 54))
KEYS.update(_row(list('ZXCVBNM') + ['<', '>', '?'], 512, 62, 876, 910, 56))
KEYS['reset'] = (372, 764, 438, 796)
KEYS['repeat'] = (1003, 764, 1102, 794)
KEYS['reset2'] = (1114, 764, 1218, 794)
KEYS['fire'] = (360, 801, 450, 831)
KEYS['return'] = (1150, 799, 1238, 829)
KEYS['ctrl'] = (346, 838, 462, 870)
KEYS['fire2'] = (1185, 836, 1252, 866)
KEYS['shift'] = (328, 876, 478, 912)
KEYS['shift2'] = (1108, 874, 1258, 908)
KEYS['space'] = (500, 925, 1088, 983)
