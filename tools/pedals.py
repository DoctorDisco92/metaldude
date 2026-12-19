"""Layout of the pedal-style effect pages, shared by gen_skin.py (the artwork) and gen_ui.py (the controls on top of it).
All coordinates are relative to the pedal's top left corner; the pedal itself sits at (x, PY) on the 1280 x 628 screen."""

PY, PH = 11, 606
FOOT_W, FOOT_H = 120, 132
FOOT_TOP = PH - 152
CELL_W = 110                        # knob cell: 80 px knob, value read-out below
SW3, SW2, SWH = 64, 96, 46          # small stamped switch segments

# theme: body, panel (None = black pedal), banner, title colour, label colour (on the panel), serif title
THEMES = {
    'orange': dict(panel=(226, 138, 40), banner=(40, 26, 14), title=(255, 214, 150), label=(30, 18, 8)),
    'green':  dict(panel=(70, 160, 96), banner=(16, 44, 26), title=(200, 255, 214), label=(8, 28, 14)),
    'purple': dict(panel=(142, 96, 190), banner=(36, 20, 54), title=(228, 206, 255), label=(24, 10, 40)),
    'teal':   dict(panel=(52, 158, 168), banner=(10, 42, 48), title=(190, 250, 255), label=(6, 30, 34)),
    'blue':   dict(panel=(150, 200, 236), banner=(36, 86, 200), title=(255, 255, 255), label=(10, 24, 50)),
    'black':  dict(panel=None, banner=None, title=(70, 140, 255), label=(205, 210, 222), serif=True),
}


def K(label, key, cx, ky):          # knob: caption, parameter key, centre x, top y of the 80 px knob
    return dict(label=label, key=key, cx=cx, ky=ky)


def S(label, key, opts, x, y):      # switch group: caption, parameter key, option stems, left x, top y
    return dict(label=label, key=key, opts=opts, x=x, y=y)


PEDALS = {
    'comp': dict(x=4, w=228, title='COMP', theme='orange', foot='COMPON',
                 knobs=[K('COMP', 'COMP', 114, 190)], switches=[]),
    'boost': dict(x=248, w=500, title='BOOST', theme='green', foot='BOOST',
                  knobs=[K('DRIVE', 'FDRIVE', 70, 106), K('TONE', 'FTONE', 190, 106), K('LEVEL', 'FLEVEL', 310, 106), K('MID', 'FMID', 430, 106)],
                  switches=[S('MID ENHANCE', 'FMIDPOS', ('pre', 'off', 'post'), 36, 252), S('LOW', 'FLOWB', ('classic', 'lowb'), 268, 252),
                            S('VOLTAGE', 'FVOLT', ('v9', 'v18'), 36, 336), S('GATE', 'FGATE', ('gof', 'glow', 'ghigh'), 268, 336)]),
    'oct': dict(x=764, w=512, title='OCTAVER', theme='purple', foot='OCT',
                knobs=[K('DRY', 'ODIR', 130, 168), K('DOWN', 'OCT1', 256, 168), K('UP', 'OCTUP', 382, 168),
                       K('DIST', 'ORDIST', 70, 334), K('TONE', 'ORTONE', 194, 334), K('LEVEL', 'ORLVL', 318, 334), K('GATE', 'ORGATE', 442, 334)],
                switches=[S('', 'OMODE', ('poly', 'orange'), 158, 84)], rule=(284, 'RAGE')),
    'chorus': dict(x=4, w=316, title='CHORUS', theme='teal', foot='RAD',
                   knobs=[K('RATE', 'RADRATE', 90, 112), K('DEPTH', 'RADDEPTH', 226, 112), K('MIX', 'RADMIX', 158, 282)], switches=[]),
    'time': dict(x=336, w=416, title='TIME', theme='blue', foot='DLY',
                 knobs=[K('TIME', 'DTIME', 112, 112), K('LEVEL', 'DMIX', 304, 112), K('FDBK', 'DFB', 112, 282), K('HALO', 'HALO', 304, 282)], switches=[]),
    'space': dict(x=768, w=508, title='SPACE', theme='black', foot='REV',
                  knobs=[K('TONE', 'RTONE', 90, 168), K('LEVEL', 'RMIX', 254, 168), K('DECAY', 'RDECAY', 418, 168),
                         K('MODULATION', 'RMOD', 90, 308), K('PRE-DELAY', 'RPRE', 254, 308), K('HPF', 'RHPF', 418, 308)],
                  switches=[S('', 'RMODE', ('rnoct', 'rplate', 'rspring'), 155, 92)]),
}
PAGES = {'PRE': ('comp', 'boost', 'oct'), 'TIME + SPACE': ('chorus', 'time', 'space')}

# Amp control strip on the AMP page (sits on the diamond plate under the logo)
STRIP = dict(x=296, y=428, w=688, h=180)
STRIP_TOGGLES = (('amp', 'AMP', 'AMP'), ('cab', 'CAB', 'CAB'), ('gate', 'GATE', 'GATE'), ('hiz', 'HI-Z', 'HIZ'))
STRIP_KNOBS = (('DRIVE', 'DRIVE'), ('BASS', 'BASS'), ('MID', 'MID'), ('TREBLE', 'TREB'), ('VOLUME', 'VOL'),
               ('GATE THR', 'GTHR'), ('IN GAIN', 'INGAIN'), ('HI-Z AMT', 'HIZAMT'))
SK_CELL = 85
