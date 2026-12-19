#!/usr/bin/env python3
"""Draws the animated character that lives in the middle of the AMP page.

CLEAN: long hair, headphones on, a slow, relaxed head bob.
DIRTY: no headphones, headbanging with both hands throwing the horns.

Everything is drawn here with plain shapes (original artwork, no templates).
render(amp, frame) returns one 630x276 RGBA frame; CLEAN has 6 frames, DIRTY has 8.
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 630, 276
S = 2                                    # supersampling
ZOOM = 1.25
N_FRAMES = {'clean': 6, 'dirty': 8}
FPS = {'clean': 6, 'dirty': 8}

SKIN, SKIN_D = (226, 180, 150), (188, 140, 116)
HAIR, HAIR_L = (30, 22, 25), (92, 66, 68)
SHIRT = (24, 24, 29)


def _fonts():
    for f in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',):
        if os.path.exists(f):
            return f
    return None


class Cv:
    def __init__(self, w, h, bg=(0, 0, 0, 0)):
        self.im = Image.new('RGBA', (w * S, h * S), bg); self.d = ImageDraw.Draw(self.im); self.z = 1.0

    def Z(self, x, y): return (W / 2 + (x - W / 2) * self.z, H + (y - H) * self.z)
    def pts(self, p): return [tuple(v * S for v in self.Z(x, y)) for x, y in p]
    def poly(self, p, fill): self.d.polygon(self.pts(p), fill=fill)
    def ell(self, cx, cy, rx, ry, fill, outline=None, width=1):
        x, y = self.Z(cx, cy); rx *= self.z; ry *= self.z
        self.d.ellipse(((x - rx) * S, (y - ry) * S, (x + rx) * S, (y + ry) * S), fill=fill, outline=outline, width=int(width * S))
    def line(self, p, w, fill):
        w = w * self.z; q = self.pts(p); self.d.line(q, fill=fill, width=int(w * S), joint='curve')
        for x, y in (q[0], q[-1]): self.d.ellipse((x - w * S / 2, y - w * S / 2, x + w * S / 2, y + w * S / 2), fill=fill)
    def rrect(self, x0, y0, x1, y1, r, fill, outline=None, width=1):
        a = self.Z(x0, y0); b = self.Z(x1, y1)
        self.d.rounded_rectangle((a[0] * S, a[1] * S, b[0] * S, b[1] * S), radius=r * self.z * S, fill=fill, outline=outline, width=int(width * S))
    def arc(self, box, a0, a1, w, fill):
        a = self.Z(box[0], box[1]); b = self.Z(box[2], box[3])
        self.d.arc((a[0] * S, a[1] * S, b[0] * S, b[1] * S), a0, a1, fill=fill, width=int(w * self.z * S))


def lerp(a, b, t): return a + (b - a) * t
def clamp(v, a=0.0, b=1.0): return a if v < a else (b if v > b else v)


# --------------------------------------------------------------------------- background
def background(amp, glow):
    cv = Cv(W, H)
    px = cv.im
    d = ImageDraw.Draw(px)
    if amp == 'clean':
        top, bot = (8, 20, 30), (20, 52, 62)
    else:
        top, bot = (18, 4, 7), (62, 12, 14)
    for y in range(H * S):
        t = y / (H * S)
        d.line((0, y, W * S, y), fill=tuple(int(lerp(top[i], bot[i], t)) for i in range(3)) + (255,))
    lay = Image.new('RGBA', px.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
    if amp == 'clean':
        for (x, y, r, a) in ((70, 70, 38, 38), (130, 200, 22, 30), (545, 60, 46, 34), (500, 210, 26, 30), (590, 150, 16, 34), (40, 170, 18, 30)):
            ld.ellipse(((x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S), fill=(110, 210, 215, a))
        ld.ellipse((140 * S, 10 * S, 490 * S, 300 * S), fill=(70, 170, 180, int(55 + 20 * glow)))
    else:
        for x0, x1, a in ((-20, 250, 52), (110, 330, 40), (640, 380, 52), (520, 300, 40)):       # stage light beams from the top
            ld.polygon(((x0 * S, 0), ((x0 + 60) * S, 0), (x1 * S + 80 * S, H * S), (x1 * S - 90 * S, H * S)), fill=(255, 80, 50, a))
        ld.ellipse((120 * S, -10 * S, 510 * S, 310 * S), fill=(255, 40, 25, int(60 + 55 * glow)))
    lay = lay.filter(ImageFilter.GaussianBlur(16 * S))
    px.alpha_composite(lay)
    return cv


# --------------------------------------------------------------------------- the head
def head_layer(amp, p, bob_tilt):
    """Head with hair, drawn around (0, 0); p = head pitch for headbanging (-1 back .. +1 forward)."""
    cv = Cv(360, 360); c = lambda x, y: (180 + x, 180 + y)
    arc = lambda b, *a: cv.arc((b[0] + 180, b[1] + 180, b[2] + 180, b[3] + 180), *a)
    X = lambda x, y: c(x, y)
    # long front locks, falling past the shoulders
    for sgn in (-1, 1):
        cv.poly([X(sgn * 44, -32), X(sgn * 38, 14), X(sgn * 58, 60), X(sgn * 74, 118), X(sgn * 48, 126), X(sgn * 32, 62), X(sgn * 26, -8)], HAIR)
    # ears, head
    for sgn in (-1, 1): cv.ell(*c(sgn * 40, 6), 7, 12, SKIN_D)
    cv.ell(*c(0, 4), 40, 50, SKIN)
    cv.poly([X(-30, 36), X(30, 36), X(0, 54)], SKIN)
    cv.ell(*c(0, 46), 24, 8, (206, 160, 132))                               # soft jaw shade
    cv.ell(*c(0, 4), 40, 50, None, outline=SKIN_D, width=1)
    face_open = amp == 'dirty' and p < -0.3
    ey, by = 6, -2                                                           # eye line, brow line
    if amp == 'clean':
        for sgn in (-1, 1):
            arc((sgn * 16 - 9, ey - 6, sgn * 16 + 9, ey + 6), 20, 160, 2.5, (60, 40, 40, 255))       # eyes closed, relaxed
            cv.line([c(sgn * 25, by - 2), c(sgn * 15, by - 5), c(sgn * 8, by - 3)], 2.5, (50, 34, 34, 255))
        arc((-12, 24, 12, 40), 15, 165, 2.5, (150, 70, 70, 255))          # small smile
    else:
        for sgn in (-1, 1):                                                  # eyes squeezed shut, angry brows
            cv.line([c(sgn * 25, ey - 3), c(sgn * 15, ey + 3), c(sgn * 8, ey - 1)], 3, (50, 30, 30, 255))
            cv.line([c(sgn * 27, by - 6), c(sgn * 13, by + 2), c(sgn * 5, by - 1)], 4, (40, 26, 26, 255))
        if face_open:
            cv.ell(*c(0, 34), 13, 11, (74, 20, 28)); cv.ell(*c(0, 39), 8, 5, (190, 70, 80))
            cv.rrect(180 - 10, 180 + 25, 180 + 10, 180 + 29, 1, (240, 236, 228))
        else:
            cv.rrect(180 - 13, 180 + 31, 180 + 13, 180 + 38, 3, (90, 30, 34)); cv.rrect(180 - 11, 180 + 32, 180 + 11, 180 + 35, 1, (238, 232, 224))
    cv.line([c(0, 8), c(-4, 20), c(4, 21)], 2, SKIN_D + (255,))             # nose
    # hair on top of the head with a centre parting, swept to both sides
    cv.ell(*c(0, -30), 45, 27, HAIR)
    for sgn in (-1, 1):
        cv.poly([X(sgn * 2, -57), X(sgn * 46, -30), X(sgn * 44, 0), X(sgn * 36, -12), X(sgn * 14, -22)], HAIR)
    for k, (a, b) in enumerate(((-30, -40), (-14, -48), (6, -50), (24, -42), (-40, -20), (38, -20))):
        cv.line([c(a, b), c(a * 1.12, b + 22)], 2, HAIR_L + (255,))
    for sgn in (-1, 1):
        cv.line([c(sgn * 52, 10), c(sgn * 60, 60), c(sgn * 70, 112)], 2.5, HAIR_L + (255,))
    if amp == 'clean':                                                       # headphones: band over the hair and two cups
        arc((-56, -70, 56, 44), 188, 352, 9, (26, 26, 30, 255))
        arc((-52, -66, 52, 40), 200, 340, 2.5, (180, 60, 44, 255))
        for sgn in (-1, 1):
            cv.rrect(180 + sgn * 48 - 15, 180 - 22, 180 + sgn * 48 + 15, 180 + 36, 12, (32, 32, 38), outline=(10, 10, 12), width=2)
            cv.rrect(180 + sgn * 48 - 9, 180 - 12, 180 + sgn * 48 + 9, 180 + 26, 8, (58, 58, 66))
            cv.ell(*c(sgn * 48, 7), 4, 4, (200, 70, 50))
    # hair falling over the face when the head is thrown forward
    curtain = clamp((p - 0.1) / 0.5) if amp == 'dirty' else 0.0
    if curtain > 0:
        a = int(255 * curtain)
        cv.ell(*c(0, 14), 58, 72, HAIR + (a,))
        cv.poly([X(-52, 40), X(52, 40), X(40, 126), X(18, 112), X(0, 132), X(-18, 112), X(-40, 126)], HAIR + (a,))
        for k in range(-5, 6):
            cv.line([c(k * 9, -30), c(k * 10, 40), c(k * 9 + (k % 2) * 5, 116)], 2, HAIR_L + (int(150 * curtain),))
    return cv.im.resize((360, 360), Image.LANCZOS)


# --------------------------------------------------------------------------- hands (horns)
def horns(cv, x, y, side, tilt):
    """A fist throwing the horns: index and little finger up, thumb across the folded fingers."""
    ca, sa = math.cos(tilt), math.sin(tilt)
    R = lambda dx, dy: (x + dx * ca - dy * sa, y + dx * sa + dy * ca)
    cv.ell(x, y, 19, 18, SKIN)
    cv.ell(*R(0, 4), 19, 15, SKIN_D)
    cv.ell(x, y, 19, 18, SKIN)
    for dx in (-11, 11):                                                     # the two horns
        cv.poly([R(dx - 6, -6), R(dx + 6, -6), R(dx + (3 if dx > 0 else -3), -36), R(dx - (0 if dx > 0 else 0), -38)], SKIN)
        cv.ell(*R(dx, -36), 5, 6, SKIN)
    cv.poly([R(-9, 2), R(9, 2), R(9, 8), R(-9, 8)], SKIN_D)                  # folded middle fingers
    cv.line([R(-9, 6), R(2, 10), R(12, 4)], 5, SKIN_D + (255,))              # thumb over them
    for k in (-4, 4): cv.line([R(k, 0), R(k, 9)], 1, (150, 108, 88, 255))


# --------------------------------------------------------------------------- frames
def pose(amp, frame):
    if amp == 'clean':
        ph = 2 * math.pi * frame / N_FRAMES['clean']
        return dict(p=0.0, dy=5.5 * math.sin(ph), tilt=2.2 * math.sin(ph + 1.2), arm=0.0, glow=0.5 + 0.5 * math.sin(ph))
    b = frame % 4
    p = (-0.9, 0.1, 1.0, 0.25)[b]
    return dict(p=p, dy=lerp(-6, 30, (p + 0.9) / 1.9), tilt=lerp(-9, 16, (p + 0.9) / 1.9) * (1 if frame < 4 else -1),
                arm=lerp(-12, 14, (p + 0.9) / 1.9) * (1 if frame < 4 else 0.8), glow=1.0 if b == 2 else 0.2 * b)


def render(amp, frame):
    po = pose(amp, frame)
    bgc = background(amp, po['glow']); cv = bgc; cv.z = ZOOM
    cx = W / 2
    hy = 150 + po['dy']                                                      # head centre
    p = po['p']
    # long hair behind the head and shoulders
    sway = (math.sin(2 * math.pi * frame / N_FRAMES[amp] - 0.9) * (7 if amp == 'clean' else 30))
    flare = 12 if amp == 'clean' else lerp(52, -6, clamp((p + 0.9) / 1.4))
    if not (amp == 'dirty' and p > 0.55):
        for sgn in (-1, 1):
            cv.poly([(cx - sgn * 20, hy - 56), (cx + sgn * 62, hy - 30), (cx + sgn * (78 + flare) + sway * 0.6, hy + 100),
                     (cx + sgn * (96 + flare) + sway, 286), (cx + sgn * 34, 286), (cx + sgn * 28, hy + 40)], HAIR)
    # arms (dirty): raised, throwing the horns
    if amp == 'dirty':
        for sgn in (-1, 1):
            sh = (cx + sgn * 108, 236); el = (cx + sgn * 176, 190 - po['arm'] * 0.5); wr = (cx + sgn * 196, 132 - po['arm'])
            cv.line([sh, el], 30, SHIRT + (255,)); cv.line([el, wr], 22, SKIN + (255,))
            horns(cv, wr[0], wr[1] - 8, sgn, sgn * (0.18 + 0.1 * math.sin(frame)))
    # torso and neck
    cv.poly([(cx - 20, hy + 40), (cx + 20, hy + 40), (cx + 24, 226), (cx - 24, 226)], SKIN_D)
    cv.poly([(cx - 150, 290), (cx - 146, 250), (cx - 108, 222), (cx - 44, 208), (cx + 44, 208), (cx + 108, 222), (cx + 146, 250), (cx + 150, 290)], SHIRT)
    cv.poly([(cx - 26, 208), (cx + 26, 208), (cx, 236)], SKIN_D)
    cv.line([(cx - 110, 250), (cx - 60, 224)], 3, (170, 40, 40, 255) if amp == 'dirty' else (70, 150, 160, 255))
    cv.line([(cx + 110, 250), (cx + 60, 224)], 3, (170, 40, 40, 255) if amp == 'dirty' else (70, 150, 160, 255))
    # head, rotated about the neck
    hl = head_layer(amp, p, po['tilt'])
    piv = (180, 180 + 54)
    hl = hl.rotate(-po['tilt'], resample=Image.BICUBIC, center=piv)
    zs = int(360 * S * ZOOM); big = hl.resize((zs, zs), Image.LANCZOS)
    hx, hyz = cv.Z(cx, hy)
    cv.im.alpha_composite(big, (int(hx * S - zs / 2), int(hyz * S - zs / 2)))
    # floating notes while the clean amp is on
    if amp == 'clean':
        f = ImageFont.truetype(_fonts(), 34 * S) if _fonts() else ImageFont.load_default()
        d = ImageDraw.Draw(cv.im)
        for k, (x0, y0) in enumerate(((118, 150), (488, 120))):
            t = ((frame / N_FRAMES['clean']) + k * 0.5) % 1.0
            d.text(((x0 + 14 * math.sin(t * 6.28)) * S, (y0 - 90 * t) * S), '\u266a', font=f, fill=(150, 225, 228, int(235 * (1 - t))))
    return cv.im.resize((W, H), Image.LANCZOS)


def blank():
    return Image.new('RGBA', (W, H), (0, 0, 0, 0))


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else '.'
    os.makedirs(out, exist_ok=True)
    for amp in ('clean', 'dirty'):
        for i in range(N_FRAMES[amp]):
            render(amp, i).save(os.path.join(out, f'fig_{amp}_{i}.png'))
