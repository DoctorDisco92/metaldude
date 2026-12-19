#!/usr/bin/env python3
"""Writes TUI.json and Q-Links.json for the MetalGuy MPC screen skin.
Usage: gen_ui.py <output dir>     (images come from gen_skin.py)"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from params import P

HERE = os.path.dirname(os.path.abspath(__file__))
COLX = [23, 343, 663, 983]
ROWY = [45, 196, 346, 496]


def bounds(x, y, w, h, hw=False, show='Hide', vis='Always'):
    return {"version": 1, "acceptsHWFocus": "Yes" if hw else "No", "showWhenDataModelInvalid": show,
            "whenVisible": vis, "boundsType": "Absolute", "bounds": f"{x} {y} {w} {h}"}


def comp(name, ctype, data, rect, remap=None, hw=False, show='Hide'):
    return {"version": 2, "componentData": {"version": 1, "name": name, "type": ctype, "data": data},
            "handle remapping": {"version": 1, "map": [{"key": "Data", "value": f"Parameter {remap}"}] if remap is not None else []},
            "bounds": bounds(*rect, hw=hw, show=show)}


def image(name, file, rect):
    return comp(name, 'Image', {"version": 2, "imageType": "Regular", "colour": "0", "image": file}, rect, show='Show')


def button(name, stem, rect, param, idx=1, n=1):
    return comp(name, 'Button', {"version": 2, "onImage": f"{stem}_on.png", "offImage": f"{stem}_off.png",
                                  "buttonId": idx, "numButtonsInGroup": n, "handleName": "Data",
                                  "gestureBehaviour": "Instant"}, rect, remap=param, hw=True)


def knob(name, param, col, row):
    return comp(name, 'knobWithFocus', {"version": 1, "handleName": "Data"}, (COLX[col], ROWY[row], 278, 107), remap=param, hw=True)


def header(name, text, w=900):
    return comp(name, 'Label', {"version": 1, "textStyle": {"version": 1, "font": {"version": 1, "name": "Titillium Web", "style": "SemiBold", "height": 20.0},
                                                          "colour": "ff8a8078", "justification": "left verticallyCentred", "case": "Upper Case"},
                                "type": "Text", "handleName": "Invalid", "text": text}, (40, 2, w, 28), show='Show')


def value_label(name, param, rect, size, style, colour):
    return comp(name, 'Label', {"version": 1, "textStyle": {"version": 1, "font": {"version": 1, "name": "Titillium Web", "style": style, "height": size},
                                                          "colour": colour, "justification": "horizontallyCentred verticallyCentred", "case": "Original"},
                                "type": "Value", "handleName": "Data"}, rect, remap=param, show='Show')


def toggle(name, stem, param, col, row):
    return button(name, f"tog_{stem}", (COLX[col] + 29, ROWY[row] + 22, 220, 64), param)


def page(components, bg='ff131211'):
    return {"version": 2, "actions": [],
            "backgroundData": {"version": 1, "focussed": {"version": 1, "colour": bg, "image": ""}, "unfocussed": {"version": 1, "colour": bg, "image": ""}},
            "ignoreMousePresses": False, "disableCoarseDataWheel": False, "componentsData": components}


QCOLS = ["10 35 320 557", "322 35 320 557", "634 35 320 557", "946 35 325 557"]


def tab(name, idx, comps, qb=None, sub=0):
    return {"version": 1, "tabName": name, "fnKeyIndex": idx, "fnKeySubIndex": sub,
            "componentDefinition": page(comps), "qlinkBoundsData": qb if qb is not None else []}


# Five-column grid for the two control pages. Only three tabs are used: on a
# Key 37 the fourth tab does not open, so everything has to fit in the first three.
CW, CH = 256, 118


def bank(col, row, n):
    """Q-Link outline around n knobs in one row."""
    return f"{col * CW + 2} {34 + row * CH + 2} {n * CW - 4} 105"


TONE_BANKS = [bank(1, 0, 4), bank(1, 1, 4), bank(1, 3, 4), bank(1, 4, 4)]
PEDAL_BANKS = [bank(1, 0, 4), bank(2, 2, 3), bank(1, 3, 1), bank(1, 4, 4)]


def cell(col, row):
    return col * CW, 34 + row * CH


def cknob(name, param, col, row):
    x, y = cell(col, row)
    return comp(name, 'knobCompact', {"version": 1, "handleName": "Data"}, (x, y, CW, 107), remap=param, hw=True)


def ctoggle(name, stem, param, col, row):
    x, y = cell(col, row)
    return button(name, f"tog_{stem}", (x + 18, y + 22, 220, 64), param)


def caption(name, text, col, row):
    x, y = cell(col, row)
    return comp(name, 'Label', {"version": 1, "textStyle": {"version": 1, "font": {"version": 1, "name": "Titillium Web", "style": "SemiBold", "height": 19.0},
                                                          "colour": "ff8a8078", "justification": "horizontallyCentred verticallyCentred", "case": "Upper Case"},
                                "type": "Text", "handleName": "Invalid", "text": text}, (x + 8, y + 4, CW - 16, 26), show='Show')


def switch(name, col, row, param, opts):
    """Radio group of stamped segments (a 3-way or 2-way switch) under a caption."""
    x, y = cell(col, row)
    w = 78 if len(opts) == 3 else 118; gap = 3 if len(opts) == 3 else 4
    return [button(f"{name} {o}", f"sw_{o}", (x + 9 + i * (w + gap), y + 38, w, 64), param, i, len(opts)) for i, o in enumerate(opts)]


def compact_def(defs):
    """knobWithFocus, re-laid-out to fit a 256 px column."""
    lst = defs['localComponentDefinitions']
    d = copy.deepcopy(next(e for e in lst if e['key'] == 'knobWithFocus'))
    d['key'] = 'knobCompact'
    for c in d['value']['componentsData']:
        n = c['componentData']['name']
        c['bounds']['bounds'] = {'focus': f'0 0 {CW} 107', 'knob': '8 14 80 80', 'name': '93 30 161 40'}[n]
        if n == 'name':
            c['componentData']['data']['textStyle']['font']['height'] = 21.0
    lst.append(d)
    return defs


def build():
    bg = lambda: image('bg', 'dark.png', (0, 0, 1280, 628))
    # ---- AMP (the pedal face, with the strobe tuner in the middle)
    amp = [image('panel', 'panel.png', (0, 0, 1280, 628))]
    for i, n in enumerate(('dirty', 'clean')):
        amp.append(button(f"tone {n}", f"tone_{n}", (48, 22 + 78 * i, 300, 64), P['TONE'], i, 2))
    amp.append(button('cut', 'tog_cut', (88, 22 + 78 * 2, 220, 64), P['CUT']))
    amp.append(button('fluff', 'tog_boost', (88, 22 + 78 * 3, 220, 64), P['BOOST']))
    for i, (n, pa) in enumerate((('rad', 'RAD'), ('oct', 'OCT'), ('dly', 'DLY'), ('verb', 'REV'))):
        amp.append(button(f"top {n}", f"top_{n}", (1042, 22 + 78 * i, 200, 64), P[pa]))
    amp.append(button('foot clean', 'foot_clean', (110, 412, 170, 170), P['TONE'], 1, 2))
    amp.append(button('foot dirty', 'foot_dirty', (1000, 412, 170, 170), P['TONE'], 0, 2))
    amp += [image('strobe frame', 'strobe_bg.png', (370, 24, 650, 186)),
            comp('strobe', 'Plotter', {"version": 1, "backgroundColour": "ff05080a", "lineColourStart": "ff4ef08c", "lineColourEnd": "ff4ef08c",
                                        "horizLineGradient": False, "lineWidth": 3.0, "fillColourStart": "004ef08c", "fillColourEnd": "004ef08c",
                                        "horizFillGradient": False, "fillZero": 0.0, "dataHandle": "Data", "dataMin": 0.0, "dataMax": 1.0,
                                        "drawHistory": True, "historyDirection": "Left", "historyColour1": "ff1d6b41", "historyColour2": "ff08120d",
                                        "historyTime": 3.0, "historySkipFrames": 2}, (380, 34, 630, 166), remap=P['STROBE'], show='Show'),
            value_label('note', P['NOTE'], (370, 214, 200, 110), 90.0, 'Bold', 'ffefe9e1'),
            value_label('cents', P['CENTS'], (570, 244, 210, 54), 38.0, 'SemiBold', 'ff9ad9a8'),
            button('tuner', 'tog_tuner', (792, 238, 220, 64), P['TUNER'])]

    # ---- TONE + FX.  Rows 0 and 1 edit the selected amp: the plugin keeps a separate set of values per amp and shows them here.
    tone = [bg(), header('hdr', 'TONE + FX  /  AMP KNOBS ARE FOR THE SELECTED AMP - RAD - DELAY - REVERB')]
    tone.append(ctoggle('amp', 'amp', P['AMP'], 0, 0))
    tone.append(ctoggle('cab', 'cab', P['CAB'], 0, 1))
    for lab, key, col, row in (('drive', 'DRIVE', 1, 0), ('bass', 'BASS', 2, 0), ('mid', 'MID', 3, 0), ('treble', 'TREB', 4, 0),
                               ('volume', 'VOL', 1, 1), ('gate thr', 'GTHR', 2, 1)):
        tone.append(cknob(lab, P[key], col, row))
    rows = [
        None,
        [None, None, None, ('k', 'INGAIN'), ('k', 'HIZAMT')],
        [('t', 'rad', 'RAD'), ('k', 'RADMIX'), ('k', 'RADRATE'), ('k', 'RADDEPTH'), ('t', 'gate', 'GATE')],
        [('t', 'dly', 'DLY'), ('k', 'DTIME'), ('k', 'DFB'), ('k', 'HALO'), ('k', 'DMIX')],
        [('t', 'rev', 'REV'), ('k', 'RMIX'), ('k', 'RDECAY'), ('k', 'RTONE'), ('k', 'RMOD')],
    ]
    for r, row in enumerate(rows):
        for c, it in enumerate(row or []):
            if it is None: continue
            tone.append(ctoggle(it[1], it[1], P[it[2]], c, r) if it[0] == 't' else cknob(it[1].lower(), P[it[1]], c, r))

    # ---- PEDALS
    ped = [bg(), header('hdr', 'PEDALS  /  FLUFF DRIVE - OCTAVER - COMPRESSOR - REVERB MODE, HPF, PRE-DELAY - HI-Z - ANGRY ORANGE', 1200),
           ctoggle('fluff', 'boost', P['BOOST'], 0, 0), cknob('fluff drive', P['FDRIVE'], 1, 0), cknob('fluff tone', P['FTONE'], 2, 0),
           cknob('fluff level', P['FLEVEL'], 3, 0), cknob('mid enhance', P['FMID'], 4, 0),
           caption('cap mid', 'Mid Enhance', 0, 1), caption('cap low', 'Low Boost', 1, 1), caption('cap volt', 'Voltage', 2, 1), caption('cap gate', 'Gate', 3, 1)]
    ped += switch('mid', 0, 1, P['FMIDPOS'], ('pre', 'off', 'post'))
    ped += switch('low', 1, 1, P['FLOWB'], ('classic', 'lowb'))
    ped += switch('volt', 2, 1, P['FVOLT'], ('v9', 'v18'))
    ped += switch('fgate', 3, 1, P['FGATE'], ('gof', 'glow', 'ghigh'))
    ped += switch('rmode', 2, 3, P['RMODE'], ('rnoct', 'rplate', 'rspring'))
    ped += [ctoggle('oct', 'oct', P['OCT'], 0, 2)]
    x, y = cell(1, 2)
    ped += [button('mode poly', 'mode_poly', (x + 8, y + 22, 118, 64), P['OMODE'], 0, 2), button('mode orange', 'mode_orange', (x + 130, y + 22, 118, 64), P['OMODE'], 1, 2),
            cknob('dry', P['ODIR'], 2, 2), cknob('down', P['OCT1'], 3, 2), cknob('up', P['OCTUP'], 4, 2),
            ctoggle('comp', 'comp', P['COMPON'], 0, 3), cknob('comp amt', P['COMP'], 1, 3),
            caption('cap rmode', 'Reverb Mode', 2, 3), cknob('rev hpf', P['RHPF'], 3, 3), cknob('rev pre', P['RPRE'], 4, 3),
            ctoggle('hiz', 'hiz', P['HIZ'], 0, 4),
            cknob('orange dist', P['ORDIST'], 1, 4), cknob('orange tone', P['ORTONE'], 2, 4), cknob('orange level', P['ORLVL'], 3, 4), cknob('orange gate', P['ORGATE'], 4, 4)]

    defs = compact_def(json.load(open(os.path.join(HERE, 'ui_defs.json'))))
    repl = []   # every read-out (note, cents, ...) is plain parameter text from the plugin
    tabs = [tab('AMP', 0, amp), tab('TONE + FX', 1, tone, TONE_BANKS), tab('PEDALS', 2, ped, PEDAL_BANKS)]
    return {"pageData": {"version": 1, "componentDefinitions": defs, "replacementStrings": repl,
                         "info": {"version": 1, "type": "CompleteDescription"}, "tabs": tabs}}


def qlinks():
    def row(tab_i, names):
        q = {f"Q-Link {i}": -1 for i in range(1, 17)}
        for i, n in enumerate(names, 1): q[f"Q-Link {i}"] = P[n]
        return {"Tab": tab_i, "SubTab": 1, "Bank Direction": "Column", "Q-Links": q}
    def bank_row(tab_i, banks):
        r = row(tab_i, [])
        for b, names in enumerate(banks):
            for i, n in enumerate(names): r["Q-Links"][f"Q-Link {b * 4 + i + 1}"] = P[n]
        return r
    screen = [row(1, []),
              bank_row(2, [['DRIVE', 'BASS', 'MID', 'TREB'], ['VOL', 'GTHR', 'INGAIN', 'HIZAMT'], ['DTIME', 'DFB', 'HALO', 'DMIX'],
                           ['RMIX', 'RDECAY', 'RTONE', 'RMOD']]),
              bank_row(3, [['FDRIVE', 'FTONE', 'FLEVEL', 'FMID'], ['ODIR', 'OCT1', 'OCTUP'], ['COMP'], ['ORDIST', 'ORTONE', 'ORLVL', 'ORGATE']])]
    prog = ['DRIVE', 'BASS', 'TREB', 'VOL', 'RADMIX', 'RADRATE', 'DTIME', 'DMIX',
            'RMIX', 'RDECAY', 'FLEVEL', 'OCT1', 'OCTUP', 'ODIR', 'COMP', 'INGAIN']
    return {"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
            "Screen Mode Q-Links": {"version": 4, "map": screen},
            "Program Mode Q-Links": {f"Q-Link {i}": P[n] for i, n in enumerate(prog, 1)}}


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    json.dump(build(), open(os.path.join(out, 'TUI.json'), 'w'), indent=1)
    json.dump(qlinks(), open(os.path.join(out, 'Q-Links.json'), 'w'), indent=1)
    print('TUI.json and Q-Links.json written')
