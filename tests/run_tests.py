import os, tempfile
#!/usr/bin/env python3
"""MetalGuy DSP regression tests. Drives the real VSTPluginMain entry point of
the native build (same source as the ARM binaries) through tests/host.cpp.
Run:  ./build.sh && clang++ -std=c++17 -O1 -o build/host tests/host.cpp -ldl && python3 tests/run_tests.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dsp import *
from scipy import signal

fails = []
def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('  [' + detail + ']' if detail else ''))
    if not ok: fails.append(name)

def peak_hz(y, lo, hi, n=65536, start=0):
    f, s = spec(y[start:start + n] if len(y) >= start + n else np.pad(y[start:], (0, n)), n=n)
    m = (f >= lo) & (f <= hi); return f[m][np.argmax(s[m])], s[m].max()

# ---------------------------------------------------------------- gate (one per amp, keyed from the guitar)
rng = np.random.default_rng(3)
hiss = (rng.standard_normal(SR * 4) * 10 ** (-72 / 20)).astype(np.float32)
note = pluck(110, 1.2, seed=7, amp=0.3)
x = hiss.copy(); x[SR:SR + len(note)] += note
gap = slice(int(3.0 * SR), int(3.9 * SR))
for ci, cn in enumerate(('DIRTY', 'CLEAN')):
    tn = float(ci)
    on, _ = run(x, dict(TONE=tn, GATE=1.0, GTHR=0.55))                       # -58 dB
    off, _ = run(x, dict(TONE=tn, GATE=0.0))
    red = rms_db(off[gap]) - rms_db(on[gap])
    check(f'gate {cn}: >=35 dB hiss reduction between notes', red >= 35, f'{red:.1f} dB')
    a, b = slice(SR, SR + 2000), slice(SR, SR + 2000)
    atk = rms_db(on[a]) - rms_db(off[a])
    check(f'gate {cn}: pick attack passes (look-ahead)', atk > -1.5, f'{atk:+.2f} dB first 45 ms')
    sus = rms_db(on[SR + 8000:SR + 30000]) - rms_db(off[SR + 8000:SR + 30000])
    check(f'gate {cn}: sustain untouched', abs(sus) < 0.5, f'{sus:+.2f} dB')
    env = np.abs(on[SR + 30000:SR + 52000]); w = np.convolve(env, np.ones(441) / 441, 'valid')
    check(f'gate {cn}: no chatter on decay', np.all(np.diff(w[::441]) < 0.02))
# each amp keeps its own gate threshold: raising DIRTY's must not touch CLEAN
cl_a, _ = run(x, dict(TONE=1.0, GATE=1.0, GTHR=0.55)); cl_b, _ = run(x, dict(TONE=1.0, GATE=1.0, GTHR=0.55, GTHR0=1.0))
check('gate: thresholds are per amp (DIRTY knob leaves CLEAN alone)', np.array_equal(cl_a, cl_b))
# keyed from the guitar, not from the amp output: a loud note at the threshold edge is not choked by amp gain
soft = pluck(110, 1.5, seed=4, amp=0.02); xs = np.zeros(SR * 3, np.float32); xs[SR:SR + len(soft)] = soft
g_on, _ = run(xs, dict(TONE=0.0, GATE=1.0, GTHR=0.4)); g_off, _ = run(xs, dict(TONE=0.0, GATE=0.0))
check('gate: a soft played note (-37 dB) stays open at a -50 dB threshold, however much gain the amp adds',
      abs(rms_db(g_on[SR + 4000:SR + 30000]) - rms_db(g_off[SR + 4000:SR + 30000])) < 0.5)

# ---------------------------------------------------------------- tuner
def tune(f, cents, harm=(1, .6, .4, .3), dur=3.0, sr=SR, left=False):
    ff = f * 2 ** (cents / 1200)
    xx = tone(ff, dur, amp=0.3, harm=harm, sr=sr)
    l, r, lg = run(xx, dict(TUNER=1.0), sr=sr, log=True, left_only=left)
    tail = lg[lg[:, 0] > 2.0 * sr]
    return (np.mean(tail[:, 2]) * 100 - 50), np.round(np.mean(tail[:, 1]) * 12), lg
NOTES = [('E2', 82.407, 5), ('A2', 110.0, 10), ('D3', 146.83, 3), ('G3', 196.0, 8), ('B3', 246.94, 12), ('E4', 329.63, 5)]
worst = 0.0; allok = True
for nm, f, idx in NOTES:
    for c in (-30, -10, -3, 0, 4, 12, 30):
        got, nn, _ = tune(f, c)
        err = abs(got - c); worst = max(worst, err)
        if nn != idx: allok = False; print('   wrong note', nm, c, nn)
check('tuner: correct note name on all strings/offsets', allok)
check('tuner: cents accuracy <= 1.0 ct (sines, +/-30 ct)', worst <= 1.0, f'worst {worst:.2f} ct')
got, nn, _ = tune(110.0, 7, harm=(0.35, 1.0, 0.7, 0.5))               # weak fundamental
check('tuner: weak-fundamental signal', abs(got - 7) < 2.0 and nn == 10, f'{got:+.1f} ct')
pk = pluck(110, 3.0, seed=2, amp=0.4); ps = np.interp(np.arange(0, len(pk) - 1, 2 ** (6 / 1200)), np.arange(len(pk)), pk).astype(np.float32)
l, r, lg = run(ps, dict(TUNER=1.0), log=True); tail = lg[(lg[:, 0] > 0.8 * SR) & (lg[:, 0] < 2.2 * SR)]
check('tuner: plucked string +6 ct', abs(np.mean(tail[:, 2]) * 100 - 50 - 6) < 2.5, f'{np.mean(tail[:,2])*100-50:+.1f} ct')
l, r, lg = run(np.zeros(SR * 2, np.float32), dict(TUNER=1.0), log=True)
check('tuner: silence shows no note', np.all(lg[:, 1] == 0))
got48, nn48, _ = tune(196.0, 9, sr=48000)
check('tuner: 48 kHz', abs(got48 - 9) <= 1.0 and nn48 == 8, f'{got48:+.2f} ct')
gotL, nnL, _ = tune(110.0, -8, left=True)
check('tuner: left-only (mono jack) input', abs(gotL + 8) <= 1.0, f'{gotL:+.2f} ct')
_, _, lg = run(tone(110 * 2 ** (6 / 1200), 4.0), dict(TUNER=1.0), log=True)
st = lg[lg[:, 0] > 2.0 * SR][:, 3]; d = np.diff(st); d[d < -0.5] += 1; d[d > 0.5] -= 1
_, _, lg2 = run(tone(110 * 2 ** (-6 / 1200), 4.0), dict(TUNER=1.0), log=True)
st2 = lg2[lg2[:, 0] > 2.0 * SR][:, 3]; d2 = np.diff(st2); d2[d2 < -0.5] += 1; d2[d2 > 0.5] -= 1
check('tuner: strobe drifts one way sharp, other way flat', np.sum(d) > 0 > np.sum(d2))
m, _ = run(tone(110, 1.0), dict(TUNER=1.0)); check('tuner: mutes output while on', rms_db(m[SR // 2:]) < -80)

def host_reports(x, params):
    path = os.path.join(tempfile.mkdtemp(), 'h'); os.environ['MG_HOSTLOG'] = path
    try: run(x, params)
    finally: del os.environ['MG_HOSTLOG']
    return [float(v) for v in open(path).read().split()]
h_ = host_reports(tone(110 * 2 ** (12 / 1200), 3.0), dict(TUNER=1.0))
check('tuner: tells the host the note changed', h_[0] >= 1 and round(h_[4] * 12) == 10)
check('tuner: tells the host the cents changed', h_[1] >= 1 and abs(h_[5] * 100 - 50 - 12) < 3)
check('tuner: keeps the strobe moving on screen', h_[2] > 10)
check('tuner: asks the host to redraw the text, rate limited', 1 <= h_[3] <= 35, f'{h_[3]:.0f} in 3 s')
h_ = host_reports(tone(110, 2.0), dict(TUNER=0.0))
check('tuner: silent towards the host while off', sum(h_[:4]) == 0)

def displays(x, params):
    path = os.path.join(tempfile.mkdtemp(), 'd'); os.environ['MG_DISPLAY'] = path
    try: run(x, params)
    finally: del os.environ['MG_DISPLAY']
    return {int(k): v for k, v in (l.rstrip('\n').split('|', 1) for l in open(path))}
d_ = displays(tone(110 * 2 ** (12 / 1200), 3.0), dict(TUNER=1.0))
check('tuner: Note text reads as the note name (A)', d_[P['NOTE']] == 'A', d_[P['NOTE']])
check('tuner: Cents text reads as signed cents', d_[P['CENTS']].startswith('+1') and d_[P['CENTS']].endswith('ct'), d_[P['CENTS']])
d_ = displays(np.zeros(SR * 2, np.float32), dict(TUNER=1.0))
check('tuner: silence reads "no sig" so a dead input is obvious', d_[P['CENTS']] == 'no sig' and d_[P['NOTE']] == '--', d_[P['CENTS']])
noise = (np.random.default_rng(5).standard_normal(SR * 2) * 10 ** (-40 / 20)).astype(np.float32)
d_ = displays(noise, dict(TUNER=1.0, HIZ=0.0))
check('tuner: unpitched input shows its level in dB (about -40)', d_[P['CENTS']].endswith('dB') and abs(float(d_[P['CENTS']].split()[0]) + 40) < 3, d_[P['CENTS']])
d_ = displays(tone(110, 1.0), dict(TUNER=0.0))
check('tuner: shows OFF when off', d_[P['CENTS']] == 'OFF')
check('tuner: text fits the classic 8 character VST2 limit', all(len(v) <= 8 for k, v in d_.items() if k in (P['NOTE'], P['CENTS'])))
quiet = tone(110, 3.0, amp=0.0008, harm=(1, .6, .4, .3)); l_, r_, lg_ = run(quiet, dict(TUNER=1.0), log=True)
check('tuner: still finds the note on a very quiet guitar (-62 dB)', round(np.mean(lg_[lg_[:, 0] > 2 * SR][:, 1]) * 12) == 10)

# ---------------------------------------------------------------- octaver
base = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, OCT=1.0, ODIR=0.0, OCT1=0.0, OCTUP=0.0, DRIVE=0.1, OMODE=0.0)  # near-linear
n220 = tone(220, 2.0, amp=0.05, harm=(1, 0.3, 0.1))
s220 = tone(220, 2.0, amp=0.05, harm=(1,))
y, _ = run(n220, dict(base, OCT1=0.4)); f1, _ = peak_hz(y, 40, 300, start=SR // 2)
check('octaver POLY: down (220 -> 110 Hz)', abs(f1 - 110) < 3, f'{f1:.1f} Hz')
y, _ = run(s220, dict(base, OCTUP=0.4)); fu, _ = peak_hz(y, 300, 600, start=SR // 2)
check('octaver POLY: up (220 -> 440 Hz)', abs(fu - 440) < 6, f'{fu:.1f} Hz')
chord2 = (tone(196, 2.5, .05, harm=(1, .3)) + tone(247, 2.5, .05, harm=(1, .3)))
y, _ = run(chord2, dict(base, OCT1=0.6)); f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536)
pk98 = s[(f > 95) & (f < 101)].max(); pk123 = s[(f > 120) & (f < 127)].max(); floor = np.median(s[(f > 60) & (f < 90)])
check('octaver POLY down: both chord notes (98 + 123.5 Hz)', pk98 > 8 * floor and pk123 > 8 * floor, f'{20*np.log10(pk98/floor):.0f}/{20*np.log10(pk123/floor):.0f} dB over floor')
y, _ = run(chord2, dict(base, OCTUP=0.6)); f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536)
pk392 = s[(f > 388) & (f < 396)].max(); pk494 = s[(f > 489) & (f < 499)].max(); floor = np.median(s[(f > 300) & (f < 380)])
check('octaver POLY up: both chord notes (392 + 494 Hz)', pk392 > 8 * floor and pk494 > 8 * floor, f'{20*np.log10(pk392/floor):.0f}/{20*np.log10(pk494/floor):.0f} dB over floor')
# three independent levels: Dry, Down, Up
def band(y, lo, hi):
    f, s = spec(y[SR // 2:SR // 2 + 65536], n=65536); return 20 * np.log10(s[(f > lo) & (f < hi)].max() + 1e-12)
yd, _ = run(s220, dict(base, ODIR=1.0)); yD, _ = run(s220, dict(base, OCT1=0.6)); yU, _ = run(s220, dict(base, OCTUP=0.6))
d_dry = band(yd, 210, 230) - band(yd, 100, 120); check('level Dry: only the dry note', d_dry > 30, f'{d_dry:.0f} dB')
d_dn = band(yD, 100, 120) - band(yD, 210, 230); check('level Down: only the octave below (no dry)', d_dn > 15, f'{d_dn:.0f} dB')
d_up = band(yU, 430, 450) - band(yU, 210, 230); check('level Up: only the octave above (no dry)', d_up > 15, f'{d_up:.0f} dB')
l1, _ = run(s220, dict(base, OCT1=0.3)); l2, _ = run(s220, dict(base, OCT1=0.6))
gl = band(l2, 100, 120) - band(l1, 100, 120); check('level Down knob scales output (+6 dB for 2x)', 4.5 < gl < 7.5, f'{gl:+.1f} dB')
l1, _ = run(s220, dict(base, OCTUP=0.3)); l2, _ = run(s220, dict(base, OCTUP=0.6))
gl = band(l2, 430, 450) - band(l1, 430, 450); check('level Up knob scales output (+6 dB for 2x)', 4.5 < gl < 7.5, f'{gl:+.1f} dB')
y0, _ = run(n220, dict(base, OCT=0.0, ODIR=0.0)); yd, _ = run(n220, dict(base, OCT=1.0, ODIR=1.0))
check('octaver off passes direct; Dry=1 matches', abs(rms_db(y0[SR:]) - rms_db(yd[SR:])) < 0.3)

# ---------------------------------------------------------------- compressor
cb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, DRIVE=0.1, OCT=0.0, BOOST=0.0)
loud_soft = np.concatenate([tone(196, 1.0, 0.3, harm=(1, .3)), tone(196, 1.0, 0.02, harm=(1, .3))])
c0, _ = run(loud_soft, dict(cb, COMPON=0.0)); c1, _ = run(loud_soft, dict(cb, COMPON=1.0, COMP=0.7))
r0 = rms_db(c0[int(.5*SR):SR]) - rms_db(c0[int(1.5*SR):]); r1 = rms_db(c1[int(.5*SR):SR]) - rms_db(c1[int(1.5*SR):])
check('compressor: reduces loud/soft dynamic range', r1 < r0 - 6, f'{r0:.1f} dB -> {r1:.1f} dB')
check('compressor: output level stays sane', -40 < rms_db(c1[int(.5*SR):SR]) < 0, f'{rms_db(c1[int(.5*SR):SR]):.1f} dB')
c2, _ = run(loud_soft, dict(cb, COMPON=0.0, COMP=1.0)); check('compressor off: knob has no effect (bit-exact)', np.array_equal(c0, c2))
c3, _ = run(loud_soft, dict(cb, COMPON=1.0, COMP=0.2)); r3 = rms_db(c3[int(.5*SR):SR]) - rms_db(c3[int(1.5*SR):])
check('compressor: more Comp = more squash', r1 < r3 < r0, f'{r0:.1f} / {r3:.1f} / {r1:.1f} dB')

# ---------------------------------------------------------------- Fluff Drive pedal
fb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, OCT=0.0, BOOST=1.0, FGATE=0.0, FMIDPOS=0.5, FMID=0.0, FLOWB=0.0, FVOLT=0.0)
def harm_db(y):
    f, s_ = spec(y[SR // 2:SR // 2 + 65536], n=65536); fu_ = s_[(f > 190) & (f < 202)].max()
    return 20 * np.log10(np.sqrt((s_[(f > 300) & (f < 8000)] ** 2).sum()) / fu_)
def lvl_at(hz, par, amp=0.01):
    y_, _ = run(tone(hz, 1.5, amp, harm=(1,)), dict(fb, **par)); return rms_db(y_[SR // 2:])
sx = tone(196, 2.0, amp=0.03, harm=(1,))
off_, _ = run(sx, dict(fb, BOOST=0.0)); check('Fluff: bypass is clean and unchanged', harm_db(off_) < -70)
g = lvl_at(900, dict(FDRIVE=0.0, FLEVEL=1.0)) - lvl_at(900, dict(FDRIVE=0.0, FLEVEL=0.0))
check('Fluff: Level covers 32 dB (-20 .. +12)', 30 < g < 34, f'{g:+.1f} dB')
p0, _ = run(sx, dict(fb, FDRIVE=0.0)); p1, _ = run(sx, dict(fb, FDRIVE=1.0))
check('Fluff: clean-ish at Drive 0, heavily overdriven at Drive 100', harm_db(p0) < -35 and harm_db(p1) > -25, f'{harm_db(p0):.0f} / {harm_db(p1):.0f} dB harmonics')
chd0 = (pluck(110, 2.5, seed=11) + pluck(165, 2.5, seed=12) + pluck(220, 2.5, seed=13)) / 3 * 0.3
def hf(par):
    y_, _ = run(chd0, dict(fb, FDRIVE=0.8, **par)); f, s_ = spec(y_[8000:8000 + 65536], n=65536); return 10 * np.log10((s_[f > 2500] ** 2).sum() / (s_ ** 2).sum())
check('Fluff: Tone opens the top end', hf(dict(FTONE=1.0)) > hf(dict(FTONE=0.0)) + 8, f'{hf(dict(FTONE=0.0)):.1f} -> {hf(dict(FTONE=1.0)):.1f} dB')
m_off = lvl_at(780, dict(FMID=1.0, FMIDPOS=0.5)) - lvl_at(780, dict(FMID=0.0, FMIDPOS=0.5))
m_post = lvl_at(780, dict(FMID=1.0, FMIDPOS=1.0)) - lvl_at(780, dict(FMID=0.0, FMIDPOS=1.0))
m_pre = lvl_at(780, dict(FMID=1.0, FMIDPOS=0.0)) - lvl_at(780, dict(FMID=0.0, FMIDPOS=0.0))
check('Fluff: Mid Enhance switch OFF takes the mid knob out', abs(m_off) < 0.1, f'{m_off:+.2f} dB')
check('Fluff: Mid Enhance POST adds up to ~12 dB at 780 Hz', 9 < m_post < 13.5, f'{m_post:+.1f} dB')
check('Fluff: Mid Enhance PRE boosts the mids into the clipping', m_pre > 6, f'{m_pre:+.1f} dB')
def pre_post(pos):
    y_, _ = run(sx, dict(fb, FDRIVE=0.7, FMID=1.0, FMIDPOS=pos)); return harm_db(y_)
check('Fluff: PRE and POST sound different', abs(pre_post(0.0) - pre_post(1.0)) > 1.0, f'{pre_post(0.0):.1f} vs {pre_post(1.0):.1f} dB')
lb = lvl_at(90, dict(FLOWB=1.0, FDRIVE=0.0)) - lvl_at(90, dict(FLOWB=0.0, FDRIVE=0.0))
check('Fluff: Low Boost switch adds low end (90 Hz)', 2.5 < lb < 6, f'{lb:+.1f} dB')
tight = lambda lo: (lambda y_: rms_db(y_[SR // 2:]))(run(tone(110, 1.5, 0.03, harm=(1,)), dict(fb, FDRIVE=0.8, FLOWB=lo))[0])
check('Fluff: Low Boost keeps more low end through the clipping stage', tight(1.0) > tight(0.0) + 3, f'{tight(1.0)-tight(0.0):+.1f} dB')
v9 = lvl_at(500, dict(FDRIVE=0.6, FVOLT=0.0), amp=0.05); v18 = lvl_at(500, dict(FDRIVE=0.6, FVOLT=1.0), amp=0.05)
check('Fluff: 18V gives more headroom and output than 9V', v18 > v9 + 3, f'{v18-v9:+.1f} dB')
hz_ = (np.random.default_rng(1).standard_normal(SR * 3) * 10 ** (-60 / 20)).astype(np.float32)
def gate_red(sw, nz=hz_):
    a_, _ = run(nz, dict(fb, FDRIVE=0.6, FLEVEL=0.9, FGATE=0.0)); b_, _ = run(nz, dict(fb, FDRIVE=0.6, FLEVEL=0.9, FGATE=sw)); return rms_db(a_[SR:]) - rms_db(b_[SR:])
check('Fluff gate OFF passes everything', gate_red(0.0) == 0.0)
check('Fluff gate LOW shuts off -60 dB hiss', gate_red(0.5) > 25, f'{gate_red(0.5):.0f} dB')
mid_noise = (np.random.default_rng(2).standard_normal(SR * 3) * 10 ** (-52 / 20)).astype(np.float32)
check('Fluff gate HIGH also catches louder noise (-52 dB) that LOW lets through', gate_red(1.0, mid_noise) > 25 and gate_red(0.5, mid_noise) < 3, f'{gate_red(0.5, mid_noise):.1f} / {gate_red(1.0, mid_noise):.1f} dB')
g2, _ = run(sx, dict(fb, FDRIVE=0.6, FGATE=1.0)); g3, _ = run(sx, dict(fb, FDRIVE=0.6, FGATE=0.0))
check('Fluff gate stays open while playing (keyed from the input)', abs(rms_db(g2[SR:]) - rms_db(g3[SR:])) < 0.3)
check('Super Rodent is gone (no Rodent/RAT parameters)', not any(k.startswith(('RAT', 'ROD')) for k in P))

# ---------------------------------------------------------------- Angry Orange (octaver mode)
rt = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0.0, CAB=0.0, BOOST=0.0, OCT=1.0, OCT1=0.0, OCTUP=0.0, ODIR=1.0, OMODE=1.0, ORGATE=0.0)
r0, _ = run(sx, dict(rt, OMODE=0.0))
check('octaver POLY is clean', harm_db(r0) < -60, f'{harm_db(r0):.0f} dB')
m = dict(rt)
r1, _ = run(sx, m)
check('ORANGE: heavily distorted', harm_db(r1) > -12, f'{harm_db(r1):.0f} dB')
def hfo(k):
    y_, _ = run(sx, dict(m, ORTONE=k)); f, s_ = spec(y_[SR // 2:SR // 2 + 65536], n=65536); return 10 * np.log10((s_[f > 4000] ** 2).sum() / (s_ ** 2).sum())
check('ORANGE: Tone brightens as it goes up', hfo(1.0) > hfo(0.0) + 6, f'{hfo(0.0):.1f} -> {hfo(1.0):.1f} dB')
g0, _ = run(hz_, m); g1, _ = run(hz_, dict(m, ORGATE=0.6))
check('ORANGE: its own gate shuts off hiss (main gate off)', rms_db(g0[SR:]) - rms_db(g1[SR:]) > 35, f'{rms_db(g0[SR:]) - rms_db(g1[SR:]):.0f} dB')
g2, _ = run(sx, dict(m, ORGATE=0.5))
check('ORANGE: gate stays open while playing', abs(rms_db(g2[SR:]) - rms_db(r1[SR:])) < 0.5)
lo, _ = run(sx, dict(m, ORDIST=0.1)); hi, _ = run(sx, dict(m, ORDIST=1.0))
check('ORANGE: gain knob adds distortion', harm_db(hi) > harm_db(lo) + 3, f'{harm_db(lo):.0f} -> {harm_db(hi):.0f} dB')

# ---------------------------------------------------------------- RAD chorus
cx = tone(196, 2.0, 0.1, harm=(1, .4, .2))
c_on_l, c_on_r = run(cx, dict(TONE=1.0, GATE=0, RAD=1.0, RADMIX=0.8, DRIVE=0.1))
c_of_l, c_of_r = run(cx, dict(TONE=1.0, GATE=0, RAD=0.0, DRIVE=0.1))
check('RAD off: dual mono', np.max(np.abs(c_of_l - c_of_r)) < 1e-6)
check('RAD on: true stereo (L != R)', rms_db(c_on_l[SR:] - c_on_r[SR:]) > rms_db(c_on_l[SR:]) - 22)
e = np.abs(signal.hilbert(c_on_l[SR // 2:])); e = e[::441]
check('RAD on: audible chorus movement', (e.max() - e.min()) / e.mean() > 0.04, f'{(e.max()-e.min())/e.mean():.2f}')

# ---------------------------------------------------------------- Halo delay
click = np.zeros(SR * 3, np.float32); click[1000:1000 + 300] = (np.hanning(300) * 0.3).astype(np.float32)
dl, dr = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=1.0, DTIME=0.5, DFB=0.5, HALO=0.0, DMIX=1.0))
tms = 40 * (900 / 40) ** 0.5                                    # normalised 0.5 on the log scale
env = np.abs(dl); lag = SR * tms / 1000
pk0 = np.argmax(env[:int(lag * 0.5)]); w1 = env[int(pk0 + lag - 600):int(pk0 + lag + 900)]; w2 = env[int(pk0 + 2 * lag - 600):int(pk0 + 2 * lag + 900)]
check('delay: first repeat at set time', abs((np.argmax(w1) - 600) / SR * 1000) < 6 and w1.max() > 0.01, f'{tms:.0f} ms, off by {(np.argmax(w1)-600)/SR*1000:+.1f} ms')
check('delay: feedback produces decaying 2nd repeat', 0.15 < w2.max() / w1.max() < 0.95, f'ratio {w2.max()/w1.max():.2f}')
dh, _ = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=1.0, DTIME=0.5, DFB=0.0, HALO=1.0, DMIX=1.0))
w = np.abs(dh[int(1000 + lag * 0.9):int(1000 + lag * 1.4)]); pks = signal.find_peaks(w, height=w.max() * 0.15, distance=300)[0]
check('Halo: second voice present after first', len(pks) >= 2, f'{len(pks)} peaks')
off_, _ = run(click, dict(TONE=1.0, GATE=0, HIZ=0, DRIVE=0.1, DLY=0.0, DMIX=1.0))
check('delay off: no repeats', np.max(np.abs(off_[int(1000 + lag - 600):int(1000 + lag + 900)])) < 1e-3)

# ---------------------------------------------------------------- Hi-Z compensation
rngn = np.random.default_rng(1); nz = (rngn.standard_normal(SR * 4) * 0.004).astype(np.float32)
def welch(par):
    l, _ = run(nz, dict(TONE=1.0, GATE=0, **par)); return signal.welch(l[SR:], SR, nperseg=4096)
def welch_clean(par):
    l, _ = run(nz, dict(TONE=1.0, GATE=0, AMP=0.0, BOOST=0.0, **par)); return signal.welch(l[SR:], SR, nperseg=4096)
f_, pof = welch_clean(dict(HIZ=0.0)); _, pon = welch_clean(dict(HIZ=1.0, HIZAMT=0.6))
dB_at = lambda hz: 10 * np.log10(pon[np.argmin(abs(f_ - hz))] / pof[np.argmin(abs(f_ - hz))])
check('Hi-Z: adds instrument-level gain (~9 dB at default)', 8 < dB_at(250) < 11, f'{dB_at(250):+.1f} dB')
check('Hi-Z: restores presence on top of that', dB_at(3400) - dB_at(250) > 5, f'{dB_at(3400)-dB_at(250):+.1f} dB at 3.4 kHz')

# ---------------------------------------------------------------- amp gain
tt = np.arange(SR * 2) / SR
def amp_range(i):
    o = [rms_db(run((a_ * np.sin(2 * np.pi * 440 * tt)).astype(np.float32), dict(TONE=float(i), GATE=0, BOOST=0, DRIVE=0.5))[0][SR:]) for a_ in (0.01, 0.1)]
    return o[1] - o[0]
for i, nm in enumerate(('DIRTY',)):
    v_ = amp_range(i); check(f'{nm}: saturated at guitar levels (20 dB in -> <2 dB out)', v_ < 2, f'{v_:.1f} dB')
y_, _ = run((0.063 * np.sin(2 * np.pi * 440 * tt)).astype(np.float32), dict(TONE=1.0, GATE=0, BOOST=0, DRIVE=0.5))
f, s_ = spec(y_[SR // 2:SR // 2 + 65536], n=65536); fu_ = s_[(f > 430) & (f < 450)].max()
thd_ = 100 * np.sqrt(sum(s_[(f > 440 * k - 15) & (f < 440 * k + 15)].max() ** 2 for k in range(2, 10))) / fu_
check('CLEAN: stays clean (<2% THD)', thd_ < 2, f'{thd_:.2f}%')

# every amp has its own Bass / Mid / Treble, Drive and Volume
chd = (pluck(110, 2.5, seed=11) + pluck(165, 2.5, seed=12) + pluck(220, 2.5, seed=13)) / 3 * 1.2
def band_db(l, lo, hi):
    f_, s2 = spec(l[8000:8000 + 65536], n=65536); return 10 * np.log10((s2[(f_ >= lo) & (f_ < hi)] ** 2).sum() + 1e-12)
for i, nm in enumerate(('DIRTY', 'CLEAN')):
    base_ = dict(TONE=float(i), GATE=0, BOOST=0, DRIVE=0.5)
    lo0, _ = run(chd, dict(base_, BASS=0.0)); lo1, _ = run(chd, dict(base_, BASS=1.0))
    check(f'{nm}: Bass knob moves the low end', band_db(lo1, 60, 250) - band_db(lo0, 60, 250) > 4, f'{band_db(lo1,60,250)-band_db(lo0,60,250):+.1f} dB')
    m0, _ = run(chd, dict(base_, MID=0.0)); m1, _ = run(chd, dict(base_, MID=1.0))
    check(f'{nm}: Mid knob moves the mids', band_db(m1, 500, 2500) - band_db(m0, 500, 2500) > 3, f'{band_db(m1,500,2500)-band_db(m0,500,2500):+.1f} dB')
    t0, _ = run(chd, dict(base_, TREB=0.0)); t1, _ = run(chd, dict(base_, TREB=1.0))
    check(f'{nm}: Treble knob moves the highs', band_db(t1, 2500, 9000) - band_db(t0, 2500, 9000) > 5, f'{band_db(t1,2500,9000)-band_db(t0,2500,9000):+.1f} dB')
    v0, _ = run(chd, dict(base_, VOL=0.25)); v1, _ = run(chd, dict(base_, VOL=0.75))
    check(f'{nm}: Volume knob is a 18 dB span between 25% and 75%', abs((rms_db(v1[8000:100000]) - rms_db(v0[8000:100000])) - 18) < 0.8, f'{rms_db(v1[8000:100000]) - rms_db(v0[8000:100000]):.1f} dB')
    d0, _ = run(chd, dict(base_, DRIVE=0.1)); d1, _ = run(chd, dict(base_, DRIVE=0.9))
    check(f'{nm}: Drive knob changes the gain/tone', abs(rms_db(d1[8000:100000]) - rms_db(d0[8000:100000])) > 0.5 or band_db(d1, 2500, 9000) != band_db(d0, 2500, 9000))
# the on-screen knobs (and Q-Links) edit whichever amp is selected, and every amp keeps its own values
sh_a, _ = run(chd, dict(TONE=0.0, GATE=0, **{'@DRIVE': 0.9, '@BASS': 0.2})); st_a, _ = run(chd, dict(TONE=0.0, GATE=0, DRIVE0=0.9, BASS0=0.2))
check('shared knob edits the selected amp (DIRTY) exactly like its own copy', np.array_equal(sh_a, st_a))
cl_0, _ = run(chd, dict(TONE=1.0, GATE=0)); cl_1, _ = run(chd, dict(TONE=1.0, GATE=0, BASS0=0.0, TREB0=1.0, MID0=0.0, DRIVE0=1.0, VOL0=1.0, GTHR0=1.0))
check('amp knobs are per amp (DIRTY knobs leave CLEAN untouched)', np.array_equal(cl_0, cl_1))
sh_c, _ = run(chd, dict(TONE=0.0, GATE=0, **{'@DRIVE': 0.9})); sh_d, _ = run(chd, dict(TONE=0.0, GATE=0))
check('shared knob changes the selected amp', not np.array_equal(sh_c, sh_d))
d_ = displays(np.zeros(2000, np.float32), dict(TONE=1.0))
check('knobs show the selected amp: CLEAN has its own defaults (28 %, -64 dB)', d_[P['DRIVE']] == '28 %' and d_[P['GTHR']] == '-64 dB', f"{d_[P['DRIVE']]} / {d_[P['GTHR']]}")
d_ = displays(np.zeros(2000, np.float32), dict(TONE=0.0))
check('knobs show the selected amp: DIRTY defaults (54 %, -54 dB)', d_[P['DRIVE']] == '54 %' and d_[P['GTHR']] == '-54 dB', f"{d_[P['DRIVE']]} / {d_[P['GTHR']]}")
d_ = displays(np.zeros(2000, np.float32), dict(TONE=1.0, DRIVE1=0.5))
check('editing an amp\'s own copy updates the knob while that amp is selected', d_[P['DRIVE']] == '50 %')
d_ = displays(np.zeros(2000, np.float32), dict(TONE=0.0, DRIVE1=0.5))
check('editing another amp\'s copy leaves the knob alone', d_[P['DRIVE']] == '54 %')
h_ = host_reports(np.zeros(SR, np.float32), dict(TONE=1.0))
check('selecting another amp tells the host the knobs changed (6 knobs + redraw)', h_[6] >= 6 and h_[3] >= 1, f'{h_[6]:.0f} automates, {h_[3]:.0f} redraws')
h_ = host_reports(np.zeros(SR, np.float32), dict(TONE=0.0))
check('no host notifications when nothing changed', h_[6] == 0 and h_[3] == 0)

# DIRTY is scooped and heavy; CUT (Revv style) pushes the upper mids / presence and only exists on DIRTY
def bands(l): return band_db(l, 1500, 4000) - band_db(l, 150, 800), band_db(l, 4000, 9000) - band_db(l, 150, 800)
dn, _ = run(chd, dict(TONE=0.0, GATE=0, BOOST=0, DRIVE=0.5, CUT=0.0)); dc_, _ = run(chd, dict(TONE=0.0, GATE=0, BOOST=0, DRIVE=0.5, CUT=1.0))
bn, bc = bands(dn), bands(dc_)
check('CUT: pushes the upper mids and presence', bc[0] > bn[0] + 2.5 and bc[1] > bn[1] + 1.5, f'1.5-4k {bn[0]:+.1f} -> {bc[0]:+.1f}, 4-9k {bn[1]:+.1f} -> {bc[1]:+.1f} dB re lows')
cl_c0, _ = run(chd, dict(TONE=1.0, GATE=0, CUT=0.0)); cl_c1, _ = run(chd, dict(TONE=1.0, GATE=0, CUT=1.0))
check('CUT: leaves CLEAN alone', np.array_equal(cl_c0, cl_c1))
check('CUT: level change is modest (< 5 dB)', abs(rms_db(dc_[8000:100000]) - rms_db(dn[8000:100000])) < 5, f'{rms_db(dc_[8000:100000]) - rms_db(dn[8000:100000]):+.1f} dB')
sc = lambda v: band_db(v, 500, 1000) - 0.5 * (band_db(v, 100, 250) + band_db(v, 2000, 4000))
check('DIRTY is mid-scooped (nu metal voicing)', sc(dn) < -2, f'{sc(dn):+.1f} dB')

# ---------------------------------------------------------------- toggles / routing
t_ = pluck(110, 1.0, seed=9)
cab_on, _ = run(t_, dict(TONE=0, GATE=0, CAB=1.0)); cab_off, _ = run(t_, dict(TONE=0, GATE=0, CAB=0.0)); amp_off, _ = run(t_, dict(TONE=0, GATE=0, AMP=0.0))
cen = lambda y: (lambda f, s: np.sum(f * s) / np.sum(s))(*spec(y[4000:4000 + 32768]))
check('CAB toggle changes tone (cab off = brighter)', cen(cab_off) > cen(cab_on) * 1.3)
check('AMP toggle bypasses amp (cleaner than amp on)', rms_db(amp_off) != rms_db(cab_on) and cen(amp_off) < cen(cab_off))
mono_l, _ = run(t_, dict(TONE=0.0, GATE=0), left_only=True); mono_b, _ = run(t_, dict(TONE=0.0, GATE=0))
check('left-only input is level-matched to dual-mono', abs(rms_db(mono_l[4000:]) - rms_db(mono_b[4000:])) < 1.0, f'{rms_db(mono_l[4000:])-rms_db(mono_b[4000:]):+.2f} dB')

# ---------------------------------------------------------------- Nocturne style reverb (nocturne / plate / spring)
clk = np.zeros(SR * 10, np.float32); clk[1000:1300] = (np.hanning(300) * 0.3).astype(np.float32)
rb = dict(TONE=1.0, GATE=0, HIZ=0, AMP=0, REV=1.0, RMIX=1.0, DRIVE=0.1)
def rt60(l):
    e = np.cumsum((l.astype(np.float64) ** 2)[::-1])[::-1]; db = 10 * np.log10(e / e[0] + 1e-30)
    a, b = np.argmax(db < -5), np.argmax(db < -35); return (b - a) / SR * 2 if b > 0 else float('inf')
MODES = (('NOCTURNE', 0.0), ('PLATE', 0.5), ('SPRING', 1.0))
lv_m = []
for nm, mv in MODES:
    rts = []
    for dep in (0.1, 0.5, 0.9):
        l, r = run(clk, dict(rb, RMODE=mv, RDECAY=dep)); rts.append(rt60(l))
    check(f'reverb {nm}: Decay lengthens the tail monotonically', rts[0] < rts[1] < rts[2], ' / '.join('%.2f s' % v for v in rts))
    l, r = run(clk, dict(rb, RMODE=mv, RDECAY=0.6)); lv_m.append(rms_db(l[1300:1300 + SR]))
    check(f'reverb {nm}: decorrelated stereo tail', abs(np.corrcoef(l[SR:], r[SR:])[0, 1]) < (0.3 if mv < 1 else 0.9), f'{np.corrcoef(l[SR:], r[SR:])[0, 1]:+.2f}')
    wl, _ = run(clk, dict(rb, RMODE=mv, RDECAY=0.6, RMIX=0.0))
    dk, _ = run(clk, dict(rb, RMODE=mv, RDECAY=0.6, RTONE=0.0)); br, _ = run(clk, dict(rb, RMODE=mv, RDECAY=0.6, RTONE=1.0))
    hf = lambda y: (lambda f, s_: np.sum(s_[f > 4000] ** 2) / np.sum(s_ ** 2))(*spec(y[1300:1300 + 65536], n=65536))
    check(f'reverb {nm}: Tone darkens/brightens the tail', hf(br) > 2 * hf(dk), f'{10*np.log10(hf(br)/hf(dk)):.1f} dB more HF')
    mx_l, _ = run(clk, dict(rb, RMODE=mv, RDECAY=1.0, RMOD=1.0, RPRE=1.0, RHPF=1.0, RTONE=1.0))
    check(f'reverb {nm}: extreme settings stay finite and decay', np.isfinite(mx_l).all() and rms_db(mx_l[-SR:]) < rms_db(mx_l[SR:2 * SR]) - 3)
check('reverb: the three modes are level matched within 4 dB', max(lv_m) - min(lv_m) < 4, ' / '.join('%.1f' % v for v in lv_m))
r_n, _ = run(clk, dict(rb, RMODE=0.0)); r_p, _ = run(clk, dict(rb, RMODE=0.5)); r_s, _ = run(clk, dict(rb, RMODE=1.0))
check('reverb: modes sound different', not np.allclose(r_n, r_p, atol=1e-3) and not np.allclose(r_p, r_s, atol=1e-3) and not np.allclose(r_n, r_s, atol=1e-3))
l0, _ = run(clk, dict(rb, RMODE=0.5, RPRE=0.0)); l1, _ = run(clk, dict(rb, RMODE=0.5, RPRE=0.5))
wl, _ = run(clk, dict(rb, RMODE=0.5, RMIX=0.0))
def first(y):
    d = y - 0.4 * wl; return np.argmax(np.abs(d[1000:]) > 0.01 * np.abs(d).max()) / SR * 1000
check('reverb: Pre-Delay delays the wash (0 -> 50 ms)', 35 < first(l1) - first(l0) < 65, f'{first(l0):.0f} -> {first(l1):.0f} ms')
nz = (np.random.default_rng(5).standard_normal(SR * 3) * 0.2).astype(np.float32)
h0, _ = run(nz, dict(rb, RMODE=0.5, RHPF=0.0)); h1, _ = run(nz, dict(rb, RMODE=0.5, RHPF=1.0))
lo = lambda y: (lambda f, s_: np.sum(s_[f < 150] ** 2) / np.sum(s_ ** 2))(*spec(y[SR:SR + 65536], n=65536))
check('reverb: HPF removes low end from the reverb input', lo(h1) < lo(h0) / 4, f'{10*np.log10(lo(h0)/lo(h1)):.1f} dB less lows')
m0, _ = run(nz, dict(rb, RMODE=0.0, RMOD=0.0)); m1, _ = run(nz, dict(rb, RMODE=0.0, RMOD=1.0))
check('reverb: Mod changes the nocturne tail', not np.allclose(m0, m1, atol=1e-4))
sp0, _ = run(clk, dict(rb, RMODE=1.0, RMOD=0.0)); sp1, _ = run(clk, dict(rb, RMODE=1.0, RMOD=1.0))
check('reverb: Mod changes the spring', not np.allclose(sp0, sp1, atol=1e-4))
off, _ = run(clk, dict(rb, REV=0.0)); check('reverb off: no tail', rms_db(off[SR * 2:]) < -100)

# ---------------------------------------------------------------- tones differ & are level matched
chord = (pluck(82.41, 2.5, seed=1) + pluck(123.47, 2.5, seed=2) + pluck(164.81, 2.5, seed=3)) / 3 * 1.6
lv = []
for i in range(2):
    l, _ = run(chord, dict(TONE=float(i), GATE=0, BOOST=0, DRIVE=0.5)); lv.append(rms_db(l[8000:100000]))
check('both amps level matched within 1.5 dB', max(lv) - min(lv) < 1.5, ' / '.join(f'{v:.1f}' for v in lv))

# ---------------------------------------------------------------- stability fuzz
rr = np.random.default_rng(42); bad = 0; total = 0
progs = [None, 0, 1, 2, 3]
for it in range(36):
    sr_ = (44100, 48000, 96000)[it % 3]; blk = (1, 7, 64, 128, 333, 1024)[it % 6]
    kind = it % 4
    if kind == 0: xx = (rr.uniform(-1, 1, sr_ * 2)).astype(np.float32)
    elif kind == 1: xx = np.sign(np.sin(2 * np.pi * 330 * np.arange(sr_ * 2) / sr_)).astype(np.float32)
    elif kind == 2: xx = np.full(sr_ * 2, 0.9, np.float32)
    else: xx = pluck(110, 2.0, sr=sr_, seed=it)
    par = {k: float(rr.uniform(0, 1)) for k in P if k not in ('NOTE', 'CENTS', 'STROBE')}
    for kbool in ('TUNER',): par[kbool] = float(rr.integers(0, 2))
    l, r = run(xx, par, sr=sr_, block=blk, prog=progs[it % 5]); total += 1
    if not (np.isfinite(l).all() and np.isfinite(r).all() and np.abs(l).max() <= 1.0001 and np.abs(r).max() <= 1.0001):
        bad += 1; print('   bad case', it, sr_, blk, kind)
check('fuzz: 36 random settings/rates/block sizes stay finite and <= 0 dBFS', bad == 0, f'{total - bad}/{total}')
dc, _ = run(np.full(SR * 2, 0.5, np.float32), dict(TONE=0, GATE=0)); check('no DC leakage on DC input', abs(np.mean(dc[SR:])) < 0.01)

print('\n%d failed' % len(fails) if fails else '\nALL TESTS PASSED'); sys.exit(1 if fails else 0)
