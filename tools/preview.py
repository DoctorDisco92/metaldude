#!/usr/bin/env python3
"""Renders a mock-up of every MPC screen page from TUI.json + skin PNGs (knobs are drawn as simple placeholders).
Usage: preview.py <skin dir> <out dir>"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
skin, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
AMP = sys.argv[3] if len(sys.argv) > 3 else 'dirty'      # which amp is selected in the mock-up
FRAME = int(sys.argv[4]) if len(sys.argv) > 4 else 0       # animation frame of that amp
OFF_PEDALS = ('time',)    # pedals drawn with the footswitch off in the mock-up
ONLY_AMP = len(sys.argv) > 5 and sys.argv[5] == 'amp'
t = json.load(open(os.path.join(skin, 'TUI.json')))['pageData']
defs_names = {}
try:
    pn = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui_defs.json')))
except Exception: pn = None
def font(sz):
    for f in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',):
        if os.path.exists(f): return ImageFont.truetype(f, sz)
    return ImageFont.load_default()
for tab in t['tabs']:
    cd = tab['componentDefinition']; bg = cd['backgroundData']['focussed']['colour']
    im = Image.new('RGBA', (1280, 628), '#' + bg[2:]); d = ImageDraw.Draw(im)
    on_state = {}
    for c in cd['componentsData']:
        x, y, w, h = map(int, c['bounds']['bounds'].split()); cdta = c['componentData']; ty = cdta['type']; dd = cdta['data']
        def put(f):
            p = os.path.join(skin, f)
            if os.path.exists(p): im.alpha_composite(Image.open(p).convert('RGBA'), (x, y))
        if ty == 'Image': put(dd['image'])
        elif ty == 'Button':
            nm = cdta['name']; gid, gn = dd.get('buttonId', 1), dd.get('numButtonsInGroup', 1)
            sel = (nm in ('mode poly', 'voice') or nm.startswith('top ') or nm.startswith('strip ') or nm.endswith(' on-off')
                   or nm in ('tone ' + AMP, 'foot ' + AMP, 'frame %s%d' % (AMP[0], FRAME))
                   or nm in ('amp', 'cab', 'hiz', 'gate', 'comp', 'oct', 'boost', 'rad', 'delay', 'reverb') or (nm == 'cut' and AMP == 'dirty'))
            if nm.endswith(' on-off') and nm.split()[0] in OFF_PEDALS: sel = False
            if gn > 1 and not nm.startswith(('tone', 'foot', 'frame', 'pose')): sel = gid == (1 if 'mode' in nm and 'space' in nm else 0)
            if nm.startswith('pose'): sel = False
            put(dd['onImage'] if sel else dd['offImage'])
        elif ty in ('knobWithFocus', 'knobCompact', 'knobPedal', 'knobAmp'):
            if ty == 'knobPedal': cx, cy, r, tx, ty_, vy = x + 55, y + 40, 36, x + 55, y + 84, 15
            elif ty == 'knobAmp': cx, cy, r, tx, ty_, vy = x + 42, y + 28, 24, x + 42, y + 68, 13
            else: cx, cy, r, tx, ty_, vy = x + 48, y + 54, 38, None, None, 0
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill='#3a3733', outline='#c9c2b8', width=3)
            d.line((cx, cy, cx + r * .5, cy - r * .7), fill='#ff4a3a', width=5)
            if tx is None: d.text((x + 93, y + 38), cdta['name'].upper(), font=font(18), fill='#cfc7bd')
            else: d.text((tx, ty_ + 11), '50%', font=font(vy), fill='#ffffff', anchor='mm')
        elif ty == 'Label' and dd.get('type') == 'Text':
            d.text((x, y + 4), dd['text'], font=font(20), fill='#8a8078')
    if ONLY_AMP and tab['tabName'] != 'AMP': continue
    im.convert('RGB').save(os.path.join(out, f"ui_{tab['tabName'].lower().replace('-', '_')}.png"))
print('ok')
