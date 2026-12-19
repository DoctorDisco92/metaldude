#!/usr/bin/env python3
"""Generates every PNG used by the MetalGuy MPC screen skin (nothing is hand drawn
or copied: leather, diamond plate, stamped labels, logo and footswitches are
all procedural).  Usage: gen_skin.py <output dir>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops
from scipy import ndimage
from scipy.spatial import cKDTree

W, H = 1280, 628
PLATE_Y = 330
FONTS = {
    'label': '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    'logo': '/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf',
}


def font(kind, size):
    try:
        return ImageFont.truetype(FONTS[kind], size)
    except OSError:
        return ImageFont.load_default()


# --------------------------------------------------------------------------- textures
def leather(w, h, scale=13, seed=1, base=46, contrast=1.0):
    r = np.random.default_rng(seed)
    n = int(w * h / (scale * scale) * 1.2)
    pts = r.uniform([0, 0], [w, h], size=(n, 2))
    yy, xx = np.mgrid[0:h, 0:w]
    q = np.stack([xx.ravel(), yy.ravel()], 1)
    d, _ = cKDTree(pts).query(q, k=2)
    edge = (d[:, 1] - d[:, 0]).reshape(h, w)
    height = np.clip(edge / (scale * 0.55), 0, 1) ** 0.7
    height += ndimage.gaussian_filter(r.standard_normal((h, w)), 1.1) * 0.10
    height = ndimage.gaussian_filter(height, 0.8)
    gy, gx = np.gradient(height)
    v = base + (height - 0.5) * 30 * contrast + (-gx - gy) * 70 * contrast
    large = ndimage.gaussian_filter(r.standard_normal((h, w)), 70)
    v += large / (np.abs(large).max() + 1e-6) * 7
    v = np.clip(v, 4, 120)
    rgb = np.stack([v * 0.97, v * 0.96, v * 1.07], -1)
    return rgb


def diamond_plate(w, h, T=84, seed=3):
    r = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:T, 0:T].astype(np.float32)
    height = np.zeros((T, T), np.float32)
    L, Wd = T * 0.29, T * 0.07
    for cx, cy, ang in ((.25, .25, 45), (.75, .75, 45), (.75, .25, -45), (.25, .75, -45)):
        a_ = np.deg2rad(ang); ca, sa = np.cos(a_), np.sin(a_)
        dx = (xx - cx * T + T / 2) % T - T / 2
        dy = (yy - cy * T + T / 2) % T - T / 2
        a = dx * ca + dy * sa; b = -dx * sa + dy * ca
        hw = Wd * np.clip(1 - (a / L) ** 2, 0, 1) ** 0.8
        height = np.maximum(height, np.clip(1 - np.abs(b) / (hw + 1e-3), 0, 1) * (np.abs(a) < L))
    height = ndimage.gaussian_filter(height, 0.7)
    tiles = np.tile(height, (h // T + 2, w // T + 2))[:h, :w]
    gy, gx = np.gradient(tiles)
    shade = 122 + (-gx - gy) * 330 + tiles * 22
    shade += ndimage.gaussian_filter(r.standard_normal((h, w)), 0.6) * 5
    big = ndimage.gaussian_filter(r.standard_normal((h, w)), 55)
    shade += big / (np.abs(big).max() + 1e-6) * 12
    shade = np.clip(shade, 40, 238)
    return np.stack([shade * 0.97, shade * 0.99, shade * 1.03], -1)


def to_img(a, mode='RGB'):
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), mode)


# --------------------------------------------------------------------------- text helpers
def spaced_mask(text, fnt, spacing, size):
    m = Image.new('L', size, 0)
    d = ImageDraw.Draw(m)
    widths = [d.textlength(c, font=fnt) for c in text]
    total = sum(widths) + spacing * (len(text) - 1)
    return m, widths, total


def stamped(text, size, fs=42, spacing=7, on=False, led=True, align='center'):
    """Embossed vinyl-label lettering, like a Dymo strip on leather."""
    w, h = size
    fnt = font('label', fs)
    m, widths, total = spaced_mask(text, fnt, spacing, (w, h))
    d = ImageDraw.Draw(m)
    x = ((34 if led else 0) + (w - (34 if led else 0) - total) / 2) if align == 'center' else 40
    asc, desc = fnt.getmetrics()
    y = (h - (asc + desc)) / 2 - 1
    for c, cw in zip(text, widths):
        d.text((x, y), c, font=fnt, fill=255)
        x += cw + spacing
    out = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    if on:
        glow = m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(7))
        g = Image.new('RGBA', (w, h), (255, 30, 45, 0)); g.putalpha(glow.point(lambda v: int(v * 0.95)))
        out = Image.alpha_composite(out, g)
    sh = m.filter(ImageFilter.GaussianBlur(2.2)); sh = ImageChops.offset(sh, 3, 4)
    s = Image.new('RGBA', (w, h), (0, 0, 0, 0)); s.putalpha(sh.point(lambda v: int(v * 0.75)))
    out = Image.alpha_composite(out, s)
    outline = m.filter(ImageFilter.MaxFilter(7))
    o = Image.new('RGBA', (w, h), (6, 6, 8, 0)); o.putalpha(outline.point(lambda v: int(v * 0.97)))
    out = Image.alpha_composite(out, o)
    grad = np.linspace(255, 196, h)[:, None] * np.ones((1, w))
    if on:
        col = np.stack([grad, grad * 0.93, grad * 0.9], -1)
    else:
        col = np.stack([grad * 0.80, grad * 0.80, grad * 0.82], -1)
    f = to_img(col).convert('RGBA'); f.putalpha(m)
    out = Image.alpha_composite(out, f)
    hi = ImageChops.offset(m, -1, -1)
    hi = ImageChops.subtract(hi, m)
    h_ = Image.new('RGBA', (w, h), (255, 255, 255, 0)); h_.putalpha(hi.point(lambda v: int(v * 0.5)))
    out = Image.alpha_composite(out, h_)
    if led:
        dl = ImageDraw.Draw(out)
        cx, cy, rr = 16, h // 2, 7
        if on:
            gl = Image.new('RGBA', (w, h), (0, 0, 0, 0)); ImageDraw.Draw(gl).ellipse((cx - 13, cy - 13, cx + 13, cy + 13), fill=(255, 40, 50, 150))
            out = Image.alpha_composite(out, gl.filter(ImageFilter.GaussianBlur(5)))
            dl = ImageDraw.Draw(out); dl.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(255, 70, 80, 255), outline=(40, 0, 0, 255))
            dl.ellipse((cx - 3, cy - 4, cx, cy - 1), fill=(255, 220, 220, 255))
        else:
            dl.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=(58, 16, 20, 255), outline=(8, 8, 8, 255))
    return out


def footswitch(on, size=170):
    S = size * 2  # supersample
    img = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S // 2
    ring = (255, 40, 52, 255) if on else (74, 18, 22, 255)
    if on:
        gl = Image.new('RGBA', (S, S), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse((c - 150, c - 150, c + 150, c + 150), outline=(255, 40, 50, 220), width=18)
        img = Image.alpha_composite(img, gl.filter(ImageFilter.GaussianBlur(14)))
        d = ImageDraw.Draw(img)
    d.ellipse((c - 150, c - 150, c + 150, c + 150), fill=(14, 14, 16, 255))
    d.ellipse((c - 142, c - 142, c + 142, c + 142), outline=ring, width=9)
    # hex nut
    import math
    pts = [(c + 120 * math.cos(math.radians(a)), c + 120 * math.sin(math.radians(a))) for a in range(30, 390, 60)]
    yy, xx = np.mgrid[0:S, 0:S]
    nut = np.clip(150 + (xx - c) * -0.35 + (yy - c) * -0.35, 70, 235)
    nutimg = to_img(np.stack([nut, nut, nut * 1.02], -1)).convert('RGBA')
    mk = Image.new('L', (S, S), 0); ImageDraw.Draw(mk).polygon(pts, fill=255)
    img.paste(nutimg, (0, 0), mk)
    ImageDraw.Draw(img).polygon(pts, outline=(40, 40, 44, 255))
    # chrome cap with radial shading
    rr = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    cap = 175 - rr * 0.9 + (-(xx - c) - (yy - c)) * 0.28
    cap = np.clip(cap + 14 * np.sin(rr / 5.0), 50, 250)
    capimg = to_img(np.stack([cap, cap, cap * 1.03], -1)).convert('RGBA')
    mk = Image.new('L', (S, S), 0); ImageDraw.Draw(mk).ellipse((c - 88, c - 88, c + 88, c + 88), fill=255)
    img.paste(capimg, (0, 0), mk)
    dd = ImageDraw.Draw(img)
    dd.ellipse((c - 88, c - 88, c + 88, c + 88), outline=(30, 30, 34, 255), width=5)
    dd.ellipse((c - 62, c - 62, c + 62, c + 62), outline=(120, 120, 126, 255), width=3)
    dd.ellipse((c - 52, c - 70, c - 18, c - 46), fill=(255, 255, 255, 120))
    return img.resize((size, size), Image.LANCZOS)


def logo(text='METALGUY', width=700, seed=5):
    r = np.random.default_rng(seed)
    fs = 200
    fnt = font('logo', fs)
    tmp = Image.new('L', (3000, 400), 0); d = ImageDraw.Draw(tmp)
    sp = 6
    widths = [d.textlength(c, font=fnt) for c in text]
    total = sum(widths) + sp * (len(text) - 1)
    fs = int(fs * width / total); fnt = font('logo', fs)
    d = ImageDraw.Draw(tmp)
    widths = [d.textlength(c, font=fnt) for c in text]
    total = sum(widths) + sp * (len(text) - 1)
    pad = 60
    cw, ch = int(total) + pad * 2, int(fs * 1.3) + pad * 2
    m = Image.new('L', (cw, ch), 0); dm = ImageDraw.Draw(m)
    x = pad
    for c, w_ in zip(text, widths):
        dm.text((x, pad - 10), c, font=fnt, fill=255); x += w_ + sp
    out = Image.new('RGBA', (cw, ch), (0, 0, 0, 0))
    # red glitch layer: horizontal slices shifted
    red = np.array(m, np.float32)
    shifted = np.zeros_like(red)
    y0 = 0
    while y0 < ch:
        hh = int(r.integers(6, 26)); dx = int(r.integers(-9, 12))
        shifted[y0:y0 + hh] = np.roll(red[y0:y0 + hh], dx + 7, axis=1)
        y0 += hh
    shifted = np.roll(shifted, 5, axis=0)
    rl = Image.new('RGBA', (cw, ch), (232, 22, 34, 0)); rl.putalpha(Image.fromarray(shifted.astype(np.uint8)))
    out = Image.alpha_composite(out, rl)
    # splatter + drips
    ys, xs = np.nonzero(np.array(m) > 128)
    spl = Image.new('RGBA', (cw, ch), (0, 0, 0, 0)); ds = ImageDraw.Draw(spl)
    for _ in range(190):
        i = int(r.integers(0, len(xs)))
        px = xs[i] + r.normal(0, 26); py = ys[i] + r.normal(0, 22)
        rad = float(np.clip(r.pareto(2.2) * 1.6 + 0.8, 0.8, 9))
        ds.ellipse((px - rad, py - rad, px + rad, py + rad), fill=(225, 18, 30, int(r.integers(150, 255))))
    for _ in range(9):
        i = int(r.integers(0, len(xs)))
        if ys[i] < ch * 0.55: continue
        px, py, ln = xs[i], ys[i], int(r.integers(18, 58))
        ds.rectangle((px - 1, py, px + 2, py + ln), fill=(225, 18, 30, 235))
        ds.ellipse((px - 3, py + ln - 3, px + 4, py + ln + 5), fill=(225, 18, 30, 240))
    out = Image.alpha_composite(out, spl)
    # black body with bevel
    sh = m.filter(ImageFilter.GaussianBlur(5)); sh = ImageChops.offset(sh, 5, 8)
    s = Image.new('RGBA', (cw, ch), (0, 0, 0, 0)); s.putalpha(sh.point(lambda v: int(v * 0.55)))
    out = Image.alpha_composite(Image.alpha_composite(Image.new('RGBA', (cw, ch), (0, 0, 0, 0)), s), out)
    body = Image.new('RGBA', (cw, ch), (8, 8, 9, 0)); body.putalpha(m)
    out = Image.alpha_composite(out, body)
    hi = ImageChops.subtract(ImageChops.offset(m, -2, -2), m)
    hl = Image.new('RGBA', (cw, ch), (150, 150, 160, 0)); hl.putalpha(hi.point(lambda v: int(v * 0.5)))
    out = Image.alpha_composite(out, hl)
    specks = Image.new('RGBA', (cw, ch), (0, 0, 0, 0)); dk = ImageDraw.Draw(specks)
    for _ in range(70):
        px = r.uniform(pad, cw - pad); py = r.uniform(pad * 0.5, ch - pad * 0.5); rad = r.uniform(0.7, 2.6)
        dk.ellipse((px - rad, py - rad, px + rad, py + rad), fill=(8, 8, 9, 220))
    return Image.alpha_composite(out, specks)


def small_label(text, fs=30, spacing=6):
    fnt = font('label', fs)
    d = ImageDraw.Draw(Image.new('L', (10, 10)))
    widths = [d.textlength(c, font=fnt) for c in text]
    w = int(sum(widths) + spacing * (len(text) - 1)) + 30; h = fs + 30
    return stamped(text, (w, h), fs=fs, spacing=spacing, on=False, led=False)


# --------------------------------------------------------------------------- assets
def rounded_frame(img, inset=12, radius=46, width=9):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((inset, inset, W - inset, H - inset), radius=radius, outline=(4, 4, 5), width=width)
    # darken the very corners outside the frame so it reads as a pedal housing
    mask = Image.new('L', img.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((inset - 6, inset - 6, W - inset + 6, H - inset + 6), radius=radius + 6, fill=255)
    black = Image.new('RGB', img.size, (3, 3, 4))
    return Image.composite(img, black, mask)


def make_panel():
    top = to_img(leather(W, PLATE_Y + 8, seed=11, base=50))
    plate = to_img(diamond_plate(W, H - PLATE_Y, seed=4))
    img = Image.new('RGB', (W, H))
    img.paste(top, (0, 0)); img.paste(plate, (0, PLATE_Y))
    # seam shadow where leather meets the plate
    sh = np.linspace(110, 0, 26)[:, None] * np.ones((1, W))
    seam = Image.new('RGBA', (W, 26), (0, 0, 0, 0)); seam.putalpha(to_img(sh, 'L'))
    img.paste(seam, (0, PLATE_Y), seam)
    img = img.convert('RGBA')
    lg = logo(width=300)
    img.alpha_composite(lg, ((W - lg.width) // 2, PLATE_Y - 62))
    for txt, cx in (('CLEAN', 195), ('DIRTY', 1085)):
        lab = small_label(txt, fs=30)
        img.alpha_composite(lab, (cx - lab.width // 2, 360))
    return rounded_frame(img.convert('RGB'))


def make_dark():
    base = leather(W, H, seed=21, base=17, contrast=0.8)
    yy, xx = np.mgrid[0:H, 0:W]
    vig = 1 - 0.45 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2
    base = base * vig[..., None]
    return to_img(base)


def make_screen():
    """Metal bezel with a dark opening: the window the animated character lives in (opening is 630 x 276 at +10,+10)."""
    w, h = 650, 296
    img = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    yy, xx = np.mgrid[0:h, 0:w]
    metal = np.clip(120 + (-(xx / w) - (yy / h)) * 60 + 14 * np.sin(xx / 7.0), 50, 220)
    m = to_img(np.stack([metal, metal, metal * 1.04], -1)).convert('RGBA')
    mk = Image.new('L', (w, h), 0); ImageDraw.Draw(mk).rounded_rectangle((0, 0, w - 1, h - 1), radius=26, fill=255)
    img.paste(m, (0, 0), mk)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=26, outline=(10, 10, 12, 255), width=4)
    d.rounded_rectangle((8, 8, w - 9, h - 9), radius=20, outline=(24, 24, 28, 255), width=3)
    d.rounded_rectangle((10, 10, w - 11, h - 11), radius=16, fill=(5, 8, 10, 255))
    return img


# --------------------------------------------------------------------------- pedal pages
import pedals as PD


def pfont(size, serif=False):
    f = '/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf' if serif else FONTS['label']
    try:
        return ImageFont.truetype(f, size)
    except OSError:
        return ImageFont.load_default()


def ctext(d, cx, y, text, fnt, fill, spacing=1.5):
    widths = [d.textlength(c, font=fnt) for c in text]
    total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for c, w in zip(text, widths):
        d.text((x, y), c, font=fnt, fill=fill); x += w + spacing
    return total


def metal_edge(img, box, radius, width=5):
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, radius=radius, outline=(120, 122, 130, 255), width=width)
    d.rounded_rectangle((box[0] + width, box[1] + width, box[2] - width, box[3] - width), radius=radius - width, outline=(18, 18, 20, 255), width=2)


def well(d, cx, cy):
    d.ellipse((cx - 47, cy - 47, cx + 47, cy + 47), fill=(18, 18, 21, 255), outline=(88, 90, 98, 255), width=3)


def value_plate(d, cx, y):
    d.rounded_rectangle((cx - 44, y, cx + 44, y + 25), radius=8, fill=(12, 12, 15, 235), outline=(70, 72, 80, 255))


def pedal_art(key):
    sp = PD.PEDALS[key]; th = PD.THEMES[sp['theme']]; w, h = sp['w'], PD.PH
    SS = 2
    img = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    # body: black with a brushed gradient
    body = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0))
    g = np.linspace(30, 12, h * SS)[:, None] * np.ones((1, w * SS))
    bimg = to_img(np.stack([g, g, g * 1.05], -1)).convert('RGBA')
    mk = Image.new('L', (w * SS, h * SS), 0); ImageDraw.Draw(mk).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius=34 * SS, fill=255)
    img.paste(bimg, (0, 0), mk)
    metal_edge(img, (0, 0, w * SS - 1, h * SS - 1), 34 * SS, 5 * SS)
    d = ImageDraw.Draw(img)
    top, bot = 16 * SS, (PD.FOOT_TOP - 8) * SS
    if th['panel']:
        pc = th['panel']
        pg = np.linspace(1.08, 0.86, bot - top)[:, None, None] * np.array(pc, np.float32)[None, None, :] * np.ones((1, w * SS - 32 * SS, 3))
        pimg = to_img(pg).convert('RGBA')
        pm = Image.new('L', pimg.size, 0); ImageDraw.Draw(pm).rounded_rectangle((0, 0, pimg.width - 1, pimg.height - 1), radius=22 * SS, fill=255)
        img.paste(pimg, (16 * SS, top), pm)
        d.rounded_rectangle((16 * SS, top, w * SS - 16 * SS, bot), radius=22 * SS, outline=(10, 10, 12, 255), width=3 * SS)
    else:
        d.rounded_rectangle((16 * SS, top, w * SS - 16 * SS, bot), radius=22 * SS, outline=(40, 42, 50, 255), width=2 * SS)
    # title
    if th.get('serif'):
        f = pfont(46 * SS, True); tw = ctext(d, w * SS / 2, 22 * SS, sp['title'], f, th['title'], 6 * SS)
        d.line((w * SS / 2 - tw / 2, 74 * SS, w * SS / 2 + tw / 2, 74 * SS), fill=th['title'], width=3 * SS)
    else:
        d.rounded_rectangle((34 * SS, 26 * SS, w * SS - 34 * SS, 70 * SS), radius=10 * SS, fill=th['banner'], outline=(10, 10, 12, 255), width=2 * SS)
        ctext(d, w * SS / 2, 31 * SS, sp['title'], pfont(31 * SS), th['title'], 5 * SS)
    lab = th['label']; sm = pfont(15 * SS)
    for k in sp['knobs']:
        cx, ky = k['cx'] * SS, k['ky'] * SS
        ctext(d, cx, ky - 28 * SS, k['label'], sm, lab, 1.2 * SS)
        d.ellipse((cx - 47 * SS, ky + (40 - 47) * SS, cx + 47 * SS, ky + (40 + 47) * SS), fill=(18, 18, 21, 255), outline=(88, 90, 98, 255), width=3 * SS)
        d.rounded_rectangle((cx - 44 * SS, ky + 86 * SS, cx + 44 * SS, ky + 111 * SS), radius=8 * SS, fill=(12, 12, 15, 235), outline=(70, 72, 80, 255), width=SS)
    for s_ in sp['switches']:
        n = len(s_['opts']); sw = (PD.SW3 if n == 3 else PD.SW2) * n + 2 * (n - 1)
        if s_['label']: ctext(d, (s_['x'] + sw / 2) * SS, (s_['y'] - 25) * SS, s_['label'], sm, lab, 1.2 * SS)
        d.rounded_rectangle(((s_['x'] - 5) * SS, (s_['y'] - 5) * SS, (s_['x'] + sw + 5) * SS, (s_['y'] + PD.SWH + 5) * SS), radius=9 * SS, fill=(14, 14, 17, 255), outline=(70, 72, 80, 255), width=SS)
    if 'rule' in sp:
        ry, txt = sp['rule']
        d.line((30 * SS, ry * SS + 9 * SS, w * SS - 30 * SS, ry * SS + 9 * SS), fill=lab, width=2 * SS)
        f = pfont(13 * SS); tw = d.textlength(txt, font=f) + 24 * SS
        d.rectangle((w * SS / 2 - tw / 2, ry * SS, w * SS / 2 + tw / 2, ry * SS + 18 * SS), fill=th['panel'] or (14, 14, 17))
        ctext(d, w * SS / 2, ry * SS + SS, txt, f, lab, 2 * SS)
    ctext(d, w * SS / 2, (h - 19) * SS, "ON / OFF", pfont(14 * SS), (200, 202, 210), 2.5 * SS)
    return img.resize((w, h), Image.LANCZOS)


def pedal_foot(on):
    """LED above a chrome footswitch (button image, 120 x 150)."""
    W_, H_ = PD.FOOT_W, PD.FOOT_H
    out = Image.new('RGBA', (W_, H_), (0, 0, 0, 0))
    d = ImageDraw.Draw(out)
    cx = W_ // 2
    if on:
        gl = Image.new('RGBA', (W_, H_), (0, 0, 0, 0)); ImageDraw.Draw(gl).ellipse((cx - 18, 2, cx + 18, 38), fill=(255, 40, 50, 170))
        out = Image.alpha_composite(out, gl.filter(ImageFilter.GaussianBlur(6))); d = ImageDraw.Draw(out)
        d.ellipse((cx - 9, 11, cx + 9, 29), fill=(255, 70, 80, 255), outline=(60, 0, 0, 255)); d.ellipse((cx - 4, 14, cx, 18), fill=(255, 220, 220, 255))
    else:
        d.ellipse((cx - 9, 11, cx + 9, 29), fill=(60, 16, 20, 255), outline=(8, 8, 8, 255))
    fs = footswitch(on, 92)
    out.alpha_composite(fs, ((W_ - 92) // 2, 36))
    return out


def amp_strip():
    st = PD.STRIP; w, h = st['w'], st['h']; SS = 2
    img = Image.new('RGBA', (w * SS, h * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    g = np.linspace(28, 10, h * SS)[:, None] * np.ones((1, w * SS))
    bimg = to_img(np.stack([g, g, g * 1.05], -1)).convert('RGBA')
    mk = Image.new('L', (w * SS, h * SS), 0); ImageDraw.Draw(mk).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius=22 * SS, fill=255)
    img.paste(bimg, (0, 0), mk)
    metal_edge(img, (0, 0, w * SS - 1, h * SS - 1), 22 * SS, 4 * SS)
    d = ImageDraw.Draw(img)
    x0 = (w - 8 * PD.SK_CELL) / 2
    for i, (lab, _) in enumerate(PD.STRIP_KNOBS):
        cx = (x0 + (i + .5) * PD.SK_CELL) * SS
        ctext(d, cx, 54 * SS, lab, pfont(13 * SS), (205, 210, 222), 1 * SS)
        d.ellipse((cx - 34 * SS, 76 * SS, cx + 34 * SS, 144 * SS), fill=(8, 8, 10, 255), outline=(88, 90, 98, 255), width=2 * SS)
        d.rounded_rectangle((cx - 37 * SS, 150 * SS, cx + 37 * SS, 172 * SS), radius=7 * SS, fill=(12, 12, 15, 235), outline=(70, 72, 80, 255), width=SS)
    return img.resize((w, h), Image.LANCZOS)


LABELS = {
    # AMP page, tone group (300x64)
    'tone_dirty': 'DIRTY', 'tone_clean': 'CLEAN',
}


def save(img, outdir, name):
    img.save(os.path.join(outdir, name), optimize=True)


def build(outdir):
    os.makedirs(outdir, exist_ok=True)
    save(make_panel(), outdir, 'panel.png')
    save(make_dark(), outdir, 'dark.png')
    save(make_screen(), outdir, 'screen_bg.png')
    import gen_figure
    save(gen_figure.blank(), outdir, 'anim_blank.png')
    for amp, n in gen_figure.N_FRAMES.items():
        for i in range(n):
            save(gen_figure.render(amp, i), outdir, f'fig_{amp}_{i}.png')
    for key, txt in LABELS.items():
        for on in (False, True):
            save(stamped(txt, (300, 64), fs=44, spacing=8, on=on), outdir, f'{key}_{"on" if on else "off"}.png')
    for key, txt, fs in (('top_chorus', 'CHORUS', 30), ('top_time', 'TIME', 40), ('top_space', 'SPACE', 40)):
        for on in (False, True):
            save(stamped(txt, (200, 64), fs=fs, spacing=5, on=on), outdir, f'{key}_{"on" if on else "off"}.png')
    for on in (False, True):
        save(stamped('CUT', (220, 64), fs=40, spacing=6, on=on), outdir, f'tog_cut_{"on" if on else "off"}.png')
        save(stamped('BOOST', (220, 64), fs=34, spacing=5, on=on), outdir, f'tog_boost_{"on" if on else "off"}.png')
    # small stamped switch segments for the pedal faces (3-way 64 px, 2-way 96 px, 46 px high)
    for key, txt, w, fs, sp in (('pre', 'PRE', 64, 20, 2), ('off', 'OFF', 64, 20, 2), ('post', 'POST', 64, 17, 1),
                                ('classic', 'CLASSIC', 96, 16, 1), ('lowb', 'LOW BOOST', 96, 12, 0),
                                ('v9', '9V', 96, 26, 3), ('v18', '18V', 96, 26, 3),
                                ('gof', 'OFF', 64, 20, 2), ('glow', 'LOW', 64, 20, 2), ('ghigh', 'HIGH', 64, 17, 1),
                                ('rnoct', 'NOCT', 64, 14, 1), ('rplate', 'PLATE', 64, 13, 0), ('rspring', 'SPRING', 64, 11, 0),
                                ('poly', 'POLY', 96, 20, 2), ('orange', 'RAGE', 96, 20, 2)):
        for on in (False, True):
            save(stamped(txt, (w, PD.SWH), fs=fs, spacing=sp, on=on, led=False), outdir, f'ps_{key}_{"on" if on else "off"}.png')
    for key, txt, _ in PD.STRIP_TOGGLES:
        for on in (False, True):
            save(stamped(txt, (150, 36), fs=20, spacing=3, on=on), outdir, f'pt_{key}_{"on" if on else "off"}.png')
    for on in (False, True):
        save(pedal_foot(on), outdir, f'pfoot_{"on" if on else "off"}.png')
    for key in PD.PEDALS:
        save(pedal_art(key), outdir, f'pedal_{key}.png')
    save(amp_strip(), outdir, 'ampstrip.png')
    for key in ('clean', 'dirty'):
        for on in (False, True):
            save(footswitch(on), outdir, f'foot_{key}_{"on" if on else "off"}.png')


if __name__ == '__main__':
    build(sys.argv[1] if len(sys.argv) > 1 else 'skin_out')
    print('skin images written')
