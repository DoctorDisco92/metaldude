#!/usr/bin/env python3
"""Writes TUI.json and Q-Links.json for the MetalGuy MPC screen skin.
Usage: gen_ui.py <output dir>     (images come from gen_skin.py)"""
import copy, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from params import P
import pedals as PD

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


def button(name, stem, rect, param, idx=1, n=1, on=None, off=None, hw=True):
    return comp(name, 'Button', {"version": 2, "onImage": on or f"{stem}_on.png", "offImage": off or f"{stem}_off.png",
                                  "buttonId": idx, "numButtonsInGroup": n, "handleName": "Data",
                                  "gestureBehaviour": "Instant"}, rect, remap=param, hw=hw)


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


def _knob_def(defs, key, cw, ch, knob, value, vsize):
    """knobWithFocus with the parameter name label replaced by a small value read-out under the knob (names are baked into the art)."""
    lst = defs['localComponentDefinitions']
    d = copy.deepcopy(next(e for e in lst if e['key'] == 'knobWithFocus'))
    d['key'] = key
    for c in d['value']['componentsData']:
        n = c['componentData']['name']
        c['bounds']['bounds'] = {'focus': f'0 0 {cw} {ch}', 'knob': knob, 'name': value}[n]
        if n == 'name':
            c['componentData']['data']['type'] = 'Value'
            c['componentData']['data']['textStyle']['font']['height'] = vsize
            c['componentData']['data']['textStyle']['justification'] = 'horizontallyCentred verticallyCentred'
            c['componentData']['data']['textStyle']['case'] = 'Original'
    lst.append(d)


def compact_def(defs):
    _knob_def(defs, 'knobPedal', PD.CELL_W, 112, '15 0 80 80', '0 84 110 26', 17.0)
    _knob_def(defs, 'knobAmp', PD.SK_CELL, 98, '14 0 56 56', '0 68 85 22', 15.0)
    return defs


def pedal_page(keys):
    comps = [image('bg', 'dark.png', (0, 0, 1280, 628))]
    banks = []
    for key in keys:
        sp = PD.PEDALS[key]; x0, y0 = sp['x'], PD.PY
        comps.append(image(f'pedal {key}', f'pedal_{key}.png', (x0, y0, sp['w'], PD.PH)))
        for k in sp['knobs']:
            comps.append(comp(f"{key} {k['label'].lower()}", 'knobPedal', {"version": 1, "handleName": "Data"},
                              (x0 + k['cx'] - PD.CELL_W // 2, y0 + k['ky'], PD.CELL_W, 112), remap=P[k['key']], hw=True))
        for s_ in sp['switches']:
            n = len(s_['opts']); w = PD.SW3 if n == 3 else PD.SW2
            for i, o in enumerate(s_['opts']):
                comps.append(button(f"{key} {s_['label'].lower()} {o}", f'ps_{o}', (x0 + s_['x'] + i * (w + 2), y0 + s_['y'], w, PD.SWH), P[s_['key']], i, n))
        comps.append(button(f"{key} on-off", 'pfoot', (x0 + sp['w'] // 2 - PD.FOOT_W // 2, y0 + PD.FOOT_TOP, PD.FOOT_W, PD.FOOT_H), P[sp['foot']]))
    return comps


def pedal_banks(keys):
    """One Q-Link outline per row of knobs (the first row of the octaver's two, both rows of Space, ...)."""
    out = []
    for key in keys:
        sp = PD.PEDALS[key]; rows = {}
        for k in sp['knobs']: rows.setdefault(k['ky'], []).append(k)
        if key in ('time', 'chorus'):
            ks = sp['knobs']
            rows = {0: ks}
        for ky, ks in sorted(rows.items()):
            xs = [k['cx'] for k in ks]
            kys = [k['ky'] for k in ks]
            x1, x2 = sp['x'] + min(xs) - PD.CELL_W // 2, sp['x'] + max(xs) + PD.CELL_W // 2
            y1, y2 = PD.PY + min(kys) - 30, PD.PY + max(kys) + 114
            out.append(f"{x1} {y1} {x2 - x1} {y2 - y1}")
    return out


def build():
    # ---- AMP (the pedal face, with the animated character in the middle)
    amp = [image('panel', 'panel.png', (0, 0, 1280, 628))]
    for i, n in enumerate(('dirty', 'clean')):
        amp.append(button(f"tone {n}", f"tone_{n}", (48, 22 + 78 * i, 300, 64), P['TONE'], i, 2))
    amp.append(button('cut', 'tog_cut', (88, 22 + 78 * 2, 220, 64), P['CUT']))
    amp.append(button('boost', 'tog_boost', (88, 22 + 78 * 3, 220, 64), P['BOOST']))
    for i, (n, pa) in enumerate((('chorus', 'RAD'), ('time', 'DLY'), ('space', 'REV'))):
        amp.append(button(f"top {n}", f"top_{n}", (1042, 22 + 78 * i, 200, 64), P[pa]))
    amp.append(button('foot clean', 'foot_clean', (110, 412, 170, 170), P['TONE'], 1, 2))
    amp.append(button('foot dirty', 'foot_dirty', (1000, 412, 170, 170), P['TONE'], 0, 2))
    # The window in the middle: a bezel, then the static pose of the selected amp (follows the Tone parameter, which the player
    # sets), then the animation frames on top (the plugin steps the Animation parameter, 0 = blank so only the pose shows).
    amp.append(image('screen frame', 'screen_bg.png', (370, 24, 650, 296)))
    fx, fy, fw, fh = 380, 34, 630, 276
    for i, n in enumerate(('dirty', 'clean')):
        amp.append(button(f"pose {n}", f"fig_{n}", (fx, fy, fw, fh), P['TONE'], i, 2, on=f"fig_{n}_0.png", off='anim_blank.png', hw=False))
    for amp_name, first, count in (('dirty', 1, 8), ('clean', 9, 6)):
        for k in range(count):
            amp.append(button(f"frame {amp_name[0]}{k}", '', (fx, fy, fw, fh), P['FRAME'], first + k, 15,
                              on=f"fig_{amp_name}_{k}.png", off='anim_blank.png', hw=False))
    # amp control strip on the plate under the logo
    st = PD.STRIP
    amp.append(image('amp strip', 'ampstrip.png', (st['x'], st['y'], st['w'], st['h'])))
    for i, (n, _, pa) in enumerate(PD.STRIP_TOGGLES):
        amp.append(button(f"strip {n}", f"pt_{n}", (st['x'] + 22 + i * 166, st['y'] + 8, 150, 36), P[pa]))
    x0 = st['x'] + (st['w'] - 8 * PD.SK_CELL) / 2
    for i, (lab, key) in enumerate(PD.STRIP_KNOBS):
        amp.append(comp(f"amp {lab.lower()}", 'knobAmp', {"version": 1, "handleName": "Data"},
                        (int(x0 + i * PD.SK_CELL), st['y'] + 82, PD.SK_CELL, 98), remap=P[key], hw=True))

    pre = pedal_page(PD.PAGES['PRE'])
    tse = pedal_page(PD.PAGES['TIME + SPACE'])

    defs = compact_def(json.load(open(os.path.join(HERE, 'ui_defs.json'))))
    repl = []   # every read-out (note, cents, ...) is plain parameter text from the plugin
    tabs = [tab('AMP', 0, amp), tab('PRE', 1, pre, pedal_banks(PD.PAGES['PRE'])), tab('TIME + SPACE', 2, tse, pedal_banks(PD.PAGES['TIME + SPACE']))]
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
              bank_row(2, [['COMP'], ['FDRIVE', 'FTONE', 'FLEVEL', 'FMID'], ['ODIR', 'OCT1', 'OCTUP'], ['ORDIST', 'ORTONE', 'ORLVL', 'ORGATE']]),
              bank_row(3, [['RADRATE', 'RADDEPTH', 'RADMIX'], ['DTIME', 'DMIX', 'DFB', 'HALO'], ['RTONE', 'RMIX', 'RDECAY'], ['RMOD', 'RPRE', 'RHPF']])]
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
