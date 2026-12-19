#!/usr/bin/env python3
"""Renders a mock-up of every MPC screen page from TUI.json + skin PNGs (knobs are drawn as simple placeholders).
Usage: preview.py <skin dir> <out dir>"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
skin, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
AMP = sys.argv[3] if len(sys.argv) > 3 else 'dirty'      # which amp is selected in the mock-up
FRAME = int(sys.argv[4]) if len(sys.argv) > 4 else 0       # animation frame of that amp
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
            nm = cdta['name']
            sel = (nm in ('mode poly', 'voice') or nm.startswith('top ') or nm in ('tone ' + AMP, 'foot ' + AMP, 'frame %s%d' % (AMP[0], FRAME))
                   or nm in ('amp', 'cab', 'hiz', 'gate', 'comp', 'oct', 'boost', 'rad', 'delay', 'reverb') or (nm == 'cut' and AMP == 'dirty'))
            if nm.startswith('pose'): sel = False
            put(dd['onImage'] if sel else dd['offImage'])
        elif ty in ('knobWithFocus', 'knobCompact'):
            cx, cy = x + 48, y + 54; d.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill='#2a2724', outline='#8a8078', width=3)
            d.line((cx, cy, cx + 20, cy - 26), fill='#ff4a3a', width=5)
            d.text((x + 93, y + 38), cdta['name'].upper(), font=font(18), fill='#cfc7bd')
            pass
        elif ty == 'Label' and dd.get('type') == 'Text':
            d.text((x, y + 4), dd['text'], font=font(20), fill='#8a8078')
    if ONLY_AMP and tab['tabName'] != 'AMP': continue
    im.convert('RGB').save(os.path.join(out, f"ui_{tab['tabName'].lower().replace('-', '_')}.png"))
print('ok')
