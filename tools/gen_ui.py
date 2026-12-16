#!/usr/bin/env python3
"""Writes TUI.json and Q-Links.json for the MetalGuy MPC screen skin.
Usage: gen_ui.py <output dir>     (images come from gen_skin.py)"""
import json, os, sys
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


def tone_buttons(y):
    xs = [20, 332, 644, 956]
    return [button(f"tone {n}", f"tone_{n}", (x, y, 300, 64), P['TONE'], i, 4) for i, (n, x) in enumerate(zip(('rekt', 'alt', 'slo', 'clean'), xs))]


def build():
    bg = lambda: image('bg', 'dark.png', (0, 0, 1280, 628))
    # ---- AMP (the pedal face)
    amp = [image('panel', 'panel.png', (0, 0, 1280, 628))]
    for i, n in enumerate(('rekt', 'alt', 'slo', 'clean')):
        amp.append(button(f"tone {n}", f"tone_{n}", (60, 22 + 78 * i, 300, 64), P['TONE'], i, 4))
    for i, (n, pa) in enumerate((('rad', 'RAD'), ('oct', 'OCT'), ('dly', 'DLY'), ('verb', 'REV'))):
        amp.append(button(f"top {n}", f"top_{n}", (1030, 22 + 78 * i, 200, 64), P[pa]))
    amp.append(button('foot boost', 'foot_boost', (110, 412, 170, 170), P['BOOST']))
    amp.append(button('foot rad', 'foot_rad', (1000, 412, 170, 170), P['RAD']))

    # ---- TONE
    tone = [bg(), header('hdr', 'TONE  /  AMP - CAB - HI-Z INPUT - GATE'),
            toggle('amp', 'amp', P['AMP'], 0, 0), knob('drive', P['DRIVE'], 1, 0), knob('bass', P['BASS'], 2, 0), knob('treble', P['TREB'], 3, 0),
            toggle('cab', 'cab', P['CAB'], 0, 1), knob('level', P['LEVEL'], 1, 1), knob('in gain', P['INGAIN'], 2, 1), knob('hiz amt', P['HIZAMT'], 3, 1),
            toggle('gate', 'gate', P['GATE'], 0, 2), knob('gate thr', P['GTHR'], 1, 2), knob('gate rel', P['GREL'], 2, 2),
            toggle('hiz', 'hiz', P['HIZ'], 3, 2)] + tone_buttons(518)
    # ---- PRE-FX (in signal order: compressor > octaver > boost)
    boct = [bg(), header('hdr', 'PRE-FX  /  COMPRESSOR > OCTAVER > BOOST  (BEFORE THE AMP)'),
            toggle('comp', 'comp', P['COMPON'], 0, 0), knob('comp amt', P['COMP'], 1, 0),
            toggle('oct', 'oct', P['OCT'], 0, 1), knob('dry', P['ODIR'], 1, 1), knob('down', P['OCT1'], 2, 1), knob('up', P['OCTUP'], 3, 1)]
    for i, (n, x) in enumerate((('poly', 52), ('classic', 372), ('drive', 692))):
        boct.append(button(f"mode {n}", f"mode_{n}", (x, 372, 280, 64), P['OMODE'], i, 3))
    boct += [toggle('boost', 'boost', P['BOOST'], 0, 3), knob('boost gain', P['BGAIN'], 1, 3),
             button('voice', 'voice', (COLX[2] + 29, ROWY[3] + 22, 220, 64), P['BVOICE'])]
    # ---- FX
    fx = [bg(), header('hdr', 'FX  /  RAD CHORUS - HALO DELAY - WET REVERB'),
          toggle('rad', 'rad', P['RAD'], 0, 0), knob('rad mix', P['RADMIX'], 1, 0), knob('rad rate', P['RADRATE'], 2, 0), knob('rad depth', P['RADDEPTH'], 3, 0),
          toggle('delay', 'dly', P['DLY'], 0, 1), knob('dly time', P['DTIME'], 1, 1), knob('dly fdbk', P['DFB'], 2, 1), knob('halo', P['HALO'], 3, 1),
          toggle('reverb', 'rev', P['REV'], 0, 2), knob('rev mix', P['RMIX'], 1, 2), knob('rev depth', P['RDEPTH'], 2, 2), knob('rev tone', P['RTONE'], 3, 2),
          knob('dly mix', P['DMIX'], 1, 3)]
    # ---- TUNE
    tune = [bg(), header('hdr', 'STROBE TUNER  /  OUTPUT IS MUTED WHILE THE TUNER IS ON', 960),
            image('strobe frame', 'strobe_bg.png', (190, 76, 900, 300)),
            comp('strobe', 'Plotter', {"version": 1, "backgroundColour": "ff05080a", "lineColourStart": "ff4ef08c", "lineColourEnd": "ff4ef08c",
                                        "horizLineGradient": False, "lineWidth": 3.0, "fillColourStart": "004ef08c", "fillColourEnd": "004ef08c",
                                        "horizFillGradient": False, "fillZero": 0.0, "dataHandle": "Data", "dataMin": 0.0, "dataMax": 1.0,
                                        "drawHistory": True, "historyDirection": "Left", "historyColour1": "ff1d6b41", "historyColour2": "ff08120d",
                                        "historyTime": 3.0, "historySkipFrames": 2}, (200, 86, 880, 280), remap=P['STROBE'], show='Show'),
            value_label('note', P['NOTE'], (140, 380, 900, 120), 104.0, 'Bold', 'ffefe9e1'),
            value_label('cents', P['CENTS'], (140, 500, 900, 70), 44.0, 'SemiBold', 'ff9ad9a8'),
            button('tuner', 'tog_tuner', (1030, 4, 220, 64), P['TUNER'])]

    defs = json.load(open(os.path.join(HERE, 'ui_defs.json')))
    repl = [{"key": f"Parameter {P['TONE']}", "value": ["REKT", "ALT", "SLO", "CLEAN"]},
            {"key": f"Parameter {P['BVOICE']}", "value": ["EP", "TIGHT"]},
            {"key": f"Parameter {P['OMODE']}", "value": ["POLY", "CLASSIC", "DRIVE"]},
            {"key": f"Parameter {P['NOTE']}", "value": ["--", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]}]
    tabs = [tab('AMP', 0, amp), tab('TONE', 1, tone, QCOLS), tab('PRE-FX', 2, boct, QCOLS), tab('FX', 3, fx, QCOLS), tab('TUNE', 3, tune, None, 1)]
    return {"pageData": {"version": 1, "componentDefinitions": defs, "replacementStrings": repl,
                         "info": {"version": 1, "type": "CompleteDescription"}, "tabs": tabs}}


def qlinks():
    def row(tab_i, mapping, sub=1):
        q = {f"Q-Link {i}": -1 for i in range(1, 17)}
        for i, p in enumerate(mapping, 1): q[f"Q-Link {i}"] = p
        return {"Tab": tab_i, "SubTab": sub, "Bank Direction": "Column", "Q-Links": q}
    screen = [row(1, []),
              row(2, [P['DRIVE'], P['BASS'], P['TREB'], P['LEVEL'], P['GTHR'], P['GREL'], P['INGAIN'], P['HIZAMT']]),
              row(3, [P['COMP'], P['ODIR'], P['OCT1'], P['OCTUP'], P['BGAIN']]),
              row(4, [P['RADMIX'], P['RADRATE'], P['RADDEPTH'], P['DTIME'], P['DFB'], P['HALO'], P['DMIX'], P['RMIX'], P['RDEPTH'], P['RTONE']]),
              row(4, [], 2)]
    prog = [P['DRIVE'], P['BASS'], P['TREB'], P['LEVEL'], P['RADMIX'], P['RADRATE'], P['DTIME'], P['DMIX'],
            P['RMIX'], P['RDEPTH'], P['BGAIN'], P['OCT1'], P['OCTUP'], P['ODIR'], P['COMP'], P['INGAIN']]
    return {"version": 4, "info": {"version": 1, "type": "CompleteDescription"},
            "Screen Mode Q-Links": {"version": 4, "map": screen},
            "Program Mode Q-Links": {f"Q-Link {i}": p for i, p in enumerate(prog, 1)}}


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    json.dump(build(), open(os.path.join(out, 'TUI.json'), 'w'), indent=1)
    json.dump(qlinks(), open(os.path.join(out, 'Q-Links.json'), 'w'), indent=1)
    print('TUI.json and Q-Links.json written')
