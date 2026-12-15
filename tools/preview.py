#!/usr/bin/env python3
"""Renders a mock-up of every MPC screen page from TUI.json + skin PNGs (knobs are drawn as simple placeholders).
Usage: preview.py <skin dir> <out dir>"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont
skin, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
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
            sel = (nm in ('tone rekt', 'mode poly', 'voice') or nm.startswith('top ') or nm.startswith('foot ') or
                   nm in ('amp', 'cab', 'hiz', 'gate', 'comp', 'oct', 'boost', 'rad', 'delay', 'reverb'))
            put(dd['onImage'] if sel else dd['offImage'])
        elif ty == 'knobWithFocus':
            cx, cy = x + 60, y + 54; d.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill='#2a2724', outline='#8a8078', width=3)
            d.line((cx, cy, cx + 20, cy - 26), fill='#ff4a3a', width=5)
            d.text((x + 120, y + 28), cdta['name'].upper(), font=font(26), fill='#cfc7bd')
            d.rectangle((x + 120, y + 70, x + 250, y + 78), outline='#8a8078'); d.rectangle((x + 120, y + 70, x + 190, y + 78), fill='#ff4a3a')
        elif ty == 'Label' and dd.get('type') == 'Text':
            d.text((x, y + 4), dd['text'], font=font(20), fill='#8a8078')
        elif ty == 'Label':
            d.text((x + w // 2, y + h // 2), '--' if cdta['name'] == 'note' else '0 ct', font=font(90 if cdta['name'] == 'note' else 40), fill='#efe9e1', anchor='mm')
        elif ty == 'Plotter':
            for k in range(0, 880, 40): d.rectangle((x + k, y, x + k + 20, y + h), fill='#0d3b24')
    im.convert('RGB').save(os.path.join(out, f"ui_{tab['tabName'].lower().replace('-', '_')}.png"))
print('ok')
