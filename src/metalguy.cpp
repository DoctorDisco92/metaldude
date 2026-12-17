// MetalGuy - Rockman-style amp, boost, octaver, gate, chorus, delay and
// strobe tuner as a native VST2 insert effect for Akai MPC standalone.
//
// The file is self-contained and freestanding: it needs no libc, libm or
// libstdc++, so the same source builds for ARM (32 and 64 bit) with a plain
// clang + lld cross toolchain and loads on any MPC OS regardless of glibc.
//
// Signal path (mono core, stereo from the chorus onwards):
//   in -> input gain -> Hi-Z comp -> [tuner tap] -> gate (1.5 ms look-ahead)
//      -> compressor -> octaver -> boost -> amp (2x oversampled gain stages,
//      tone stack, power amp) -> speaker cab -> RAD chorus -> Halo delay
//      -> WET reverb -> level
//
// SPDX-License-Identifier: MIT

#include "vst2.h"

typedef __SIZE_TYPE__ usize;

#ifdef MD_HOSTED
#include <string.h>
#else
extern "C" {
__attribute__((optnone)) void* memset(void* d, int c, usize n)
{ unsigned char* p = (unsigned char*)d; while (n--) *p++ = (unsigned char)c; return d; }
__attribute__((optnone)) void* memcpy(void* d, const void* s, usize n)
{ unsigned char* a = (unsigned char*)d; const unsigned char* b = (const unsigned char*)s; while (n--) *a++ = *b++; return d; }
__attribute__((optnone)) void* memmove(void* d, const void* s, usize n)
{
    unsigned char* a = (unsigned char*)d; const unsigned char* b = (const unsigned char*)s;
    if (a < b) { while (n--) *a++ = *b++; } else { a += n; b += n; while (n--) *--a = *--b; }
    return d;
}
}
#endif

#define MD_EXPORT extern "C" __attribute__((visibility("default")))

namespace {

// ===========================================================================
// Math (no libm)
// ===========================================================================
union FI { float f; i32 i; };

inline float fabs_(float x) { return __builtin_fabsf(x); }
inline float sqrt_(float x) { return __builtin_sqrtf(x); }
inline float clampf(float x, float lo, float hi) { return x < lo ? lo : (x > hi ? hi : x); }

inline float exp2_(float x)
{
    if (x < -120.f) return 0.f;
    if (x > 100.f) x = 100.f;
    float fl = (float)(int)x;
    if (fl > x) fl -= 1.f;
    const float f = x - fl;
    const float p = 1.f + f * (0.69314718f + f * (0.24022651f + f * (0.05550411f + f * (0.00961813f + f * 0.00133336f))));
    FI u; u.i = ((int)fl + 127) << 23;
    return p * u.f;
}
inline float dB2g(float db) { return exp2_(db * 0.16609640f); }

inline float log2_(float x)
{
    if (x <= 1e-30f) return -100.f;
    FI u; u.f = x;
    int e = ((u.i >> 23) & 255) - 127;
    u.i = (u.i & 0x7fffff) | 0x3f800000;
    float m = u.f;
    if (m > 1.41421356f) { m *= 0.5f; e += 1; }
    const float s = (m - 1.f) / (m + 1.f), s2 = s * s;
    const float ln = 2.f * s * (1.f + s2 * (0.33333333f + s2 * (0.2f + s2 * 0.14285714f)));
    return (float)e + ln * 1.44269504f;
}

// sin(pi*u), u in [-1,1]
inline float sinPi(float u)
{
    const float y = 4.f * u * (1.f - fabs_(u));
    return y * (0.775f + 0.225f * fabs_(y));
}
inline float sin2pi(float p) { return -sinPi(2.f * p - 1.f); }          // p in [0,1)
inline float cos2pi(float p) { p += 0.25f; if (p >= 1.f) p -= 1.f; return sin2pi(p); }

inline float ftanh(float x)
{
    if (x > 3.f) return 1.f;
    if (x < -3.f) return -1.f;
    const float x2 = x * x;
    return x * (27.f + x2) / (27.f + 9.f * x2);
}

const float kPi2 = 6.2831853f;
const float kDen = 1e-20f;                       // anti-denormal bias

// ===========================================================================
// Filters
// ===========================================================================
struct BQC { float b0, b1, b2, a1, a2; };

inline BQC bqNorm(float b0, float b1, float b2, float a0, float a1, float a2)
{ const float r = 1.f / a0; BQC c = { b0 * r, b1 * r, b2 * r, a1 * r, a2 * r }; return c; }

inline BQC bqIdentity() { BQC c = { 1.f, 0.f, 0.f, 0.f, 0.f }; return c; }

inline BQC bqLP(float f, float q, float sr)
{
    f = clampf(f, 10.f, sr * 0.45f);
    const float cs = cos2pi(f / sr), al = sin2pi(f / sr) / (2.f * q);
    return bqNorm((1.f - cs) * .5f, 1.f - cs, (1.f - cs) * .5f, 1.f + al, -2.f * cs, 1.f - al);
}
inline BQC bqHP(float f, float q, float sr)
{
    f = clampf(f, 10.f, sr * 0.45f);
    const float cs = cos2pi(f / sr), al = sin2pi(f / sr) / (2.f * q);
    return bqNorm((1.f + cs) * .5f, -(1.f + cs), (1.f + cs) * .5f, 1.f + al, -2.f * cs, 1.f - al);
}
inline BQC bqPeak(float f, float q, float db, float sr)
{
    f = clampf(f, 10.f, sr * 0.45f);
    const float A = exp2_(db * 0.0830482f);
    const float cs = cos2pi(f / sr), al = sin2pi(f / sr) / (2.f * q);
    return bqNorm(1.f + al * A, -2.f * cs, 1.f - al * A, 1.f + al / A, -2.f * cs, 1.f - al / A);
}
inline BQC bqLowShelf(float f, float db, float sr)
{
    f = clampf(f, 10.f, sr * 0.45f);
    const float A = exp2_(db * 0.0830482f), sA = sqrt_(A);
    const float cs = cos2pi(f / sr), al = sin2pi(f / sr) / (2.f * 0.7071f);
    return bqNorm(A * ((A + 1.f) - (A - 1.f) * cs + 2.f * sA * al),
                  2.f * A * ((A - 1.f) - (A + 1.f) * cs),
                  A * ((A + 1.f) - (A - 1.f) * cs - 2.f * sA * al),
                  (A + 1.f) + (A - 1.f) * cs + 2.f * sA * al,
                  -2.f * ((A - 1.f) + (A + 1.f) * cs),
                  (A + 1.f) + (A - 1.f) * cs - 2.f * sA * al);
}
inline BQC bqHighShelf(float f, float db, float sr)
{
    f = clampf(f, 10.f, sr * 0.45f);
    const float A = exp2_(db * 0.0830482f), sA = sqrt_(A);
    const float cs = cos2pi(f / sr), al = sin2pi(f / sr) / (2.f * 0.7071f);
    return bqNorm(A * ((A + 1.f) + (A - 1.f) * cs + 2.f * sA * al),
                  -2.f * A * ((A - 1.f) + (A + 1.f) * cs),
                  A * ((A + 1.f) + (A - 1.f) * cs - 2.f * sA * al),
                  (A + 1.f) - (A - 1.f) * cs + 2.f * sA * al,
                  2.f * ((A - 1.f) - (A + 1.f) * cs),
                  (A + 1.f) - (A - 1.f) * cs - 2.f * sA * al);
}

struct BQ
{
    BQC c; float z1, z2;
    void init() { c = bqIdentity(); z1 = z2 = 0.f; }
    void clear() { z1 = z2 = 0.f; }
    inline float run(float x)
    {
        const float y = c.b0 * x + z1 + kDen;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
};

struct OP   // one pole low-pass
{
    float a, y;
    void set(float fc, float sr) { const float w = kPi2 * fc / sr; a = w / (1.f + w); }
    inline float run(float x) { y += a * (x - y) + kDen; return y; }
};
inline float opCoef(float ms, float sr) { return 1.f - exp2_(-1.442695f / (0.001f * ms * sr)); }

struct Smooth
{
    float v, t, a;
    void init(float x, float ms, float sr) { v = t = x; a = opCoef(ms, sr); }
    inline float tick() { v += a * (t - v); return v; }
};

template <int N> struct DL   // power-of-two delay line, linear interpolation
{
    float b[N]; int w;
    void clear() { for (int i = 0; i < N; ++i) b[i] = 0.f; w = 0; }
    inline void push(float x) { b[w] = x; w = (w + 1) & (N - 1); }
    inline float tap(float d) const   // d >= 1 sample after a push
    {
        const int di = (int)d; const float fr = d - (float)di;
        const float a = b[(w - di) & (N - 1)], c = b[(w - di - 1) & (N - 1)];
        return a + (c - a) * fr;
    }
};

// ===========================================================================
// Noise gate: side-chain high-pass, peak detector, hysteresis, hold,
// 1.5 ms look-ahead so the pick attack is never clipped.
// ===========================================================================
struct Gate
{
    DL<256> look; BQ sc;
    float env, gain, aA, aR, aOpen, aClose;
    int hold, holdMax, lookN; bool open;

    void prepare(float sr)
    {
        look.clear(); sc.init(); sc.c = bqHP(130.f, 0.7f, sr);
        env = 0.f; gain = 0.f; hold = 0; open = false;
        aA = opCoef(0.15f, sr); aR = opCoef(18.f, sr); aOpen = opCoef(0.35f, sr);
        aClose = opCoef(120.f, sr);
        holdMax = (int)(0.035f * sr);
        lookN = (int)(0.0015f * sr); if (lookN > 200) lookN = 200; if (lookN < 8) lookN = 8;
    }
    void setRelease(float ms, float sr) { aClose = opCoef(ms, sr); }
    inline float run(float x, bool on, float thr)
    {
        const float s = fabs_(sc.run(x));
        env += (s > env ? aA : aR) * (s - env);
        if (env > thr) { open = true; hold = holdMax; }
        else if (open)
        {
            if (hold > 0) --hold;
            else if (env < thr * 0.5f) open = false;
        }
        const float target = (open || !on) ? 1.f : 0.f;
        gain += (target > gain ? aOpen : aClose) * (target - gain);
        look.push(x);
        return look.tap((float)lookN) * gain;
    }
};

// ===========================================================================
// 4x oversampling (8th order Butterworth up and down) shared by the clippers.
// High gain at 2x folds a lot of harmonics back down as fizz.
// ===========================================================================
struct OS4
{
    BQ up[4], dn[4];
    void init(float sr)
    {
        const float q[4] = { 0.5098f, 0.6013f, 0.9000f, 2.5629f };
        for (int i = 0; i < 4; ++i) { up[i].init(); dn[i].init(); up[i].c = bqLP(sr * 0.43f, q[i], sr * 4.f); dn[i].c = up[i].c; }
    }
    template <class F> inline float run(float x, F f)
    {
        float y = 0.f;
        for (int k = 0; k < 4; ++k)
        {
            float u = k ? 0.f : x * 4.f;
            for (int i = 0; i < 4; ++i) u = up[i].run(u);
            float s = f(u);
            for (int i = 0; i < 4; ++i) s = dn[i].run(s);
            y = s;
        }
        return y;
    }
};

// Noise gate for a single pedal: keyed from the pedal's input, applied to its
// output, so the hiss its own gain adds is shut off too. Knob at minimum = off.
struct PedalGate
{
    float env, gain, aA, aR, aOpen, aClose; int hold, holdMax; bool open;
    void prepare(float sr)
    {
        env = 0.f; gain = 1.f; hold = 0; open = false;
        aA = opCoef(0.15f, sr); aR = opCoef(18.f, sr); aOpen = opCoef(0.35f, sr); aClose = opCoef(70.f, sr);
        holdMax = (int)(0.030f * sr);
    }
    inline float run(float key, float y, float knob)
    {
        const float thr = knob < 0.005f ? 0.f : dB2g(-80.f + 60.f * knob);
        const float s = fabs_(key);
        env += (s > env ? aA : aR) * (s - env);
        if (env > thr) { open = true; hold = holdMax; }
        else if (open) { if (hold > 0) --hold; else if (env < thr * 0.5f) open = false; }
        const float target = (open || thr == 0.f) ? 1.f : 0.f;
        gain += (target > gain ? aOpen : aClose) * (target - gain);
        return y * gain;
    }
};

// ===========================================================================
// Boost: Horizon Devices Precision Drive style. Attack sweeps how much low end
// is cut going in, Drive is a soft mid-focused overdrive (nearly clean at 0),
// Bright sets the top end, Volume slams the amp, and it has its own gate.
// ===========================================================================
struct Boost
{
    BQ hp, mid, br; OP lowcut; OS4 os; PedalGate ng; Smooth gain, on, drv, att;
    float cAtt, cBr, sr, gateK;
    void init(float sr_)
    {
        sr = sr_; hp.init(); mid.init(); br.init(); hp.c = bqHP(40.f, 0.7f, sr);
        lowcut.y = 0.f; os.init(sr); ng.prepare(sr); cAtt = cBr = -1.f; gateK = 0.f;
        gain.init(1.f, 15.f, sr); on.init(0.f, 12.f, sr); drv.init(0.f, 15.f, sr); att.init(0.5f, 15.f, sr);
    }
    void set(float attack, float bright, float drive, float gate)
    {
        gateK = gate; drv.t = drive; att.t = attack;
        if (attack != cAtt) { cAtt = attack; lowcut.set(90.f * exp2_(attack * 3.3f), sr); mid.c = bqPeak(800.f, 0.7f, 3.f + 3.f * attack, sr); }
        if (bright != cBr) { cBr = bright; br.c = bqLP(2800.f * exp2_(bright * 2.2f), 0.7f, sr); }
    }
    inline float run(float x)
    {
        const float o = on.tick();
        if (o < 0.0005f && on.t < 0.5f) return x;
        float y = hp.run(x);
        const float a = att.tick();
        y -= lowcut.run(y) * (0.55f + 0.45f * a);
        y = mid.run(y);
        const float d = drv.tick(), g = 1.f + 40.f * d * d;
        y = os.run(y, [g](float v) { return ftanh(v * g * 0.8f) * 1.25f; });
        y = br.run(y) * gain.tick() / sqrt_(g);
        y = ng.run(x, y, gateK);
        return x + (y - x) * o;
    }
};

// ===========================================================================
// Octaver (Boss OC-5 style): POLY = pitch-shifting granular octaves that
// track chords; ORANGE / RODENT = poly + Keeley style distortion.
// ===========================================================================
struct PolyShift
{
    // Two-head granular pitch shifter with waveform-aligned splicing: whenever a
    // head restarts, its start point is chosen (by normalised cross-correlation
    // against the other head's recent output) so the two heads overlap in phase.
    // That removes the amplitude wobble of a naive crossfading shifter and keeps
    // chords intact.
    float buf[4096]; int w; float phase, offA, offB;
    void clear() { for (int i = 0; i < 4096; ++i) buf[i] = 0.f; w = 0; phase = 0.f; offA = offB = 0.f; }
    inline float tapAt(float d) const
    {
        const int di = (int)d; const float fr = d - (float)di;
        const float a = buf[(w - di) & 4095], c = buf[(w - di - 1) & 4095];
        return a + (c - a) * fr;
    }
    float bestOffset(float dRef, int base, int P, int L) const
    {
        const int ref = w - (int)dRef;
        float er = 0.f;
        for (int j = 0; j < L; ++j) { const float r = buf[(ref - j) & 4095]; er += r * r; }
        if (er < 1e-10f) return 0.f;
        float best = -1e30f; int bd = 0;
        for (int d = 0; d <= P; d += 2)
        {
            const int cand = w - (base + d);
            float c = 0.f, ec = 0.f;
            for (int j = 0; j < L; ++j) { const float a = buf[(cand - j) & 4095]; c += a * buf[(ref - j) & 4095]; ec += a * a; }
            const float sc = (c > 0.f ? c * c : -c * c) / (ec + 1e-9f);
            if (sc > best) { best = sc; bd = d; }
        }
        return (float)bd;
    }
    inline float run(float x, float inc, float W, int P, int L, bool up)
    {
        buf[w] = x; w = (w + 1) & 4095;
        float pB = phase + 0.5f; if (pB >= 1.f) pB -= 1.f;
        const float dA = (up ? 1.f - phase : phase) * W + 2.f + offA, dB = (up ? 1.f - pB : pB) * W + 2.f + offB;
        const float sA = sin2pi(phase * 0.5f), sB = sin2pi(pB * 0.5f);
        const float y = tapAt(dA) * (sA * sA) + tapAt(dB) * (sB * sB);
        float np = phase + inc;
        const int base = up ? (int)W + 2 : 2;
        if (np >= 1.f) { np -= 1.f; offA = bestOffset(dB, base, P, L); }
        if (pB + inc >= 1.f) offB = bestOffset(dA, base, P, L);
        phase = np;
        return y;
    }
};

// ===========================================================================
// One-knob Rockman-style compressor / sustainer: the knob sets threshold,
// ratio and make-up together. Fast attack, smooth release, soft knee.
// ===========================================================================
struct Comp
{
    float env, gain, aAtk, aRel, aG; Smooth amt, on;
    void prepare(float sr)
    {
        env = 0.f; gain = 1.f; aAtk = opCoef(1.2f, sr); aRel = opCoef(170.f, sr); aG = opCoef(6.f, sr);
        amt.init(0.5f, 20.f, sr); on.init(0.f, 12.f, sr);
    }
    inline float run(float x)
    {
        const float o = on.tick(), c = amt.tick();
        if (o < 0.0005f && on.t < 0.5f) return x;
        const float a = fabs_(x);
        env += (a > env ? aAtk : aRel) * (a - env);
        const float thr = -8.f - 28.f * c, ratio = 1.f + 9.f * c, k = 1.f - 1.f / ratio;
        const float over = 6.0206f * log2_(env + 1e-9f) - thr;
        float gr;
        if (over <= -3.f) gr = 0.f;
        else if (over >= 3.f) gr = over * k;
        else gr = k * (over + 3.f) * (over + 3.f) * (1.f / 12.f);
        const float g = dB2g(0.4f * (-thr) * k - gr);
        gain += aG * (g - gain);
        return x + (x * gain - x) * o;
    }
};

// ===========================================================================
// Turbo RAT style distortion: op-amp stage with the RAT's two gain legs (so
// highs get far more gain than lows), LED clipping to ground, then the RAT's
// backwards Filter control (up = darker). Has its own noise gate.
// ===========================================================================
struct Rat
{
    // Keeley Super Rodent style: SD-1 mid-hump overdrive stage feeding a RAT op-amp
    // stage with asymmetric hard diode clipping. Gate keyed from the pedal input.
    BQ inHp, mid, f1, f2, out; OP legA, legB, gbw; OS4 os; PedalGate ng; Smooth dist, lvl;
    float cFilt, sr, gateK;
    void prepare(float sr_)
    {
        sr = sr_; inHp.init(); mid.init(); f1.init(); f2.init(); out.init(); inHp.c = bqHP(50.f, 0.7f, sr); out.c = bqHP(80.f, 0.7f, sr);
        mid.c = bqPeak(720.f, 0.9f, 9.f, sr);
        legA.y = legB.y = gbw.y = 0.f; legA.set(1539.f, sr); legB.set(60.f, sr); gbw.set(8500.f, sr);
        os.init(sr); ng.prepare(sr); dist.init(0.75f, 15.f, sr); lvl.init(0.2f, 15.f, sr); cFilt = -1.f; gateK = 0.f;
    }
    void set(float d, float filter, float level, float gate)
    {
        dist.t = d; lvl.t = dB2g(-34.f + 34.f * level) * (level < 0.01f ? 0.f : 1.f); gateK = gate;
        if (filter != cFilt)
        {
            cFilt = filter; const float fc = 14000.f * exp2_(-filter * 4.6f);
            f1.c = bqLP(fc, 0.6f, sr); f2.c = bqLP(fc * 2.5f, 0.7f, sr);
        }
    }
    inline float run(float x)
    {
        float v = mid.run(inHp.run(x));
        const float d = dist.tick(), rf = 6.f + 2400.f * d * d * d + 260.f * d;
        float y = v + rf * (v - legA.run(v)) + rf * 0.11f * (v - legB.run(v));
        y = gbw.run(y);
        // asymmetric hard clip: the two diode legs clip at different levels (even harmonics = grit)
        y = os.run(y, [](float s) {
            if (s < 0.f) s *= 1.35f;
            const float q = s * s; float c = s / sqrt_(sqrt_(1.f + q * q));
            return s < 0.f ? c * 0.72f : c; });
        y = out.run(f2.run(f1.run(y))) * lvl.tick();
        return ng.run(x, y, gateK);
    }
};

// Keeley Angry Orange style: DS-1 hard-clipping stage into Big Muff style
// cascaded fuzz clipping with a scooped tone stack.
struct Orange
{
    BQ inHp, f1, lp, hp, out; OP legA; OS4 os; PedalGate ng; Smooth dist, tone, lvl; float sr, gateK;
    void prepare(float sr_)
    {
        sr = sr_; inHp.init(); f1.init(); lp.init(); hp.init(); out.init();
        inHp.c = bqHP(70.f, 0.7f, sr); out.c = bqHP(70.f, 0.7f, sr);
        f1.c = bqLP(7500.f, 0.7f, sr); lp.c = bqLP(1100.f, 0.7f, sr); hp.c = bqHP(1100.f, 0.7f, sr);
        legA.y = 0.f; legA.set(600.f, sr);
        os.init(sr); ng.prepare(sr); dist.init(0.75f, 15.f, sr); tone.init(0.5f, 15.f, sr); lvl.init(0.2f, 15.f, sr); gateK = 0.f;
    }
    void set(float d, float t, float level, float gate)
    {
        dist.t = d; tone.t = t; lvl.t = dB2g(-32.f + 32.f * level) * (level < 0.01f ? 0.f : 1.f); gateK = gate;
    }
    inline float run(float x)
    {
        const float v = inHp.run(x), d = dist.tick();
        const float gA = 4.f + 70.f * d * d, gB = 5.f + 45.f * d;
        const float e = v + 1.6f * (v - legA.run(v));
        float y = os.run(e, [gA, gB](float s) {
            s *= gA; const float q = s * s; s = s / sqrt_(sqrt_(1.f + q * q));        // DS-1 hard clip
            float a = ftanh(s * gB * 0.35f);                                          // fuzz stage 1
            float b = ftanh(a * gB * 0.35f + 0.18f) - ftanh(0.18f);                   // fuzz stage 2 (biased)
            return b; });
        y = f1.run(y);
        const float t = tone.tick();
        y = (lp.run(y) * (1.f - t) * 1.15f + hp.run(y) * t * 1.5f);
        y = out.run(y) * lvl.tick();
        return ng.run(x, y, gateK);
    }
};

// ===========================================================================
// Octaver: dry + octave down + octave up, each with its own level.
// POLY = waveform-aligned pitch shifting (tracks chords). ORANGE / RODENT run the
// same octaves + dry through a Keeley Angry Orange / Super Rodent style distortion.
// ===========================================================================
struct Octaver
{
    PolyShift pd, pu; BQ lpD, lpU; Rat rat; Orange orange;
    float W, incD, incU; int P, L;
    Smooth gD, gU, gDry, on, dOr, dRat;

    void prepare(float sr)
    {
        pd.clear(); pu.clear(); rat.prepare(sr); orange.prepare(sr);
        W = 0.030f * sr; if (W > 2400.f) W = 2400.f;
        P = (int)(0.014f * sr); if (P > 900) P = 900; L = (int)(0.006f * sr); if (L > 300) L = 300; if (L < 64) L = 64;
        incD = 0.5f / W; incU = 1.0f / W;
        lpD.init(); lpD.c = bqLP(2600.f, 0.6f, sr);
        lpU.init(); lpU.c = bqLP(6000.f, 0.6f, sr);
        gD.init(0.f, 12.f, sr); gU.init(0.f, 12.f, sr); gDry.init(1.f, 12.f, sr); on.init(0.f, 12.f, sr);
        dOr.init(0.f, 12.f, sr); dRat.init(0.f, 12.f, sr);
    }
    bool active() const { return on.v > 0.0005f || on.t > 0.5f; }
    inline float run(float x, int mode)
    {
        const float fade = on.tick();
        const float lD = gD.tick(), lU = gU.tick(), lDry = gDry.tick();
        const float dn = lpD.run(pd.run(x, incD, W, P, L, false));
        const float up = lpU.run(pu.run(x, incU, W, P, L, true));
        float wet = x * lDry + dn * lD + up * lU;
        dOr.t = mode == 1 ? 1.f : 0.f; dRat.t = mode == 2 ? 1.f : 0.f;
        const float wo = dOr.tick(), wr = dRat.tick();
        if (wo > 0.0005f || mode == 1) wet += (orange.run(wet) - wet) * wo;
        if (wr > 0.0005f || mode == 2) wet += (rat.run(wet) - wet) * wr;
        return x * (1.f - fade) + wet * fade;
    }
};

// ===========================================================================
// Amp voicings. Four distinct circuits, each with its own gain staging,
// interstage filtering, tone stack, power amp and speaker cabinet.
// ===========================================================================
struct Voice
{
    float inHp, preHz, preDb_, preQ;            // tightening + push *before* the clipping
    float preDb; int n;
    float g[4], bias[4], cHp[4], cLp[4];
    float mudHz, mudDb, midHz, midDb, midQ, bassHz, bassDb, trebHz, trebDb, pwr;
    float cabTop;
    float comp, outDb;
};

const Voice kVoice[4] = {
    // REKT - Rectifier into a 4x12, Killswitch Engage: huge gain, very tight, aggressive
    { 190.f, 1300.f, 6.f, 0.6f,
      0.f, 4, {14.f, 9.f, 6.f, 3.5f}, {0.10f, 0.08f, 0.05f, 0.03f},
      {150.f, 120.f, 90.f, 70.f}, {12500.f, 11500.f, 10500.f, 9500.f},
      360.f, -4.5f, 680.f, -3.5f, 0.8f, 110.f, 0.0f, 2700.f, 9.0f, 1.3f,
      8200.f, 0.f, -6.9f },
    // ALT - Weezer: Mesa thickness with Marshall upper mids, big open crunch
    { 140.f, 900.f, 5.f, 0.7f,
      0.f, 3, {10.f, 6.f, 3.5f, 0.f}, {0.16f, 0.10f, 0.05f, 0.f},
      {110.f, 90.f, 70.f, 0.f}, {13000.f, 11500.f, 10000.f, 0.f},
      330.f, -3.5f, 1300.f, 2.5f, 0.8f, 120.f, 0.5f, 2900.f, 8.5f, 1.3f,
      8500.f, 0.f, -8.6f },
    // SLO - Soldano SLO 100, Dokken: saturated, singing, hot upper mids
    { 160.f, 1050.f, 6.5f, 0.6f,
      0.f, 4, {11.f, 8.f, 5.f, 2.5f}, {0.14f, 0.10f, 0.06f, 0.03f},
      {130.f, 110.f, 90.f, 70.f}, {12000.f, 11000.f, 10000.f, 9000.f},
      340.f, -4.5f, 1100.f, 2.0f, 0.8f, 120.f, 0.0f, 2700.f, 9.0f, 1.4f,
      8300.f, 0.f, -8.0f },
    // CLEAN - Rockman X100 CLN2: bright, squashed, glassy
    { 130.f, 2800.f, 4.f, 0.6f,
      -10.f, 1, {1.1f, 0.f, 0.f, 0.f}, {0.02f, 0.f, 0.f, 0.f},
      {60.f, 0.f, 0.f, 0.f}, {15000.f, 0.f, 0.f, 0.f},
      380.f, -4.5f, 2500.f, 2.0f, 0.7f, 120.f, -2.0f, 3000.f, 10.0f, 1.0f,
      10500.f, 1.f, 5.6f },
};

// ===========================================================================
// Speaker cab: modelled Mesa oversized slant 4x12, Celestion V30 and G12M 25
// blended 50/50, miked Fredman style (two SM57s at the same spot, one on axis
// and one at 55 degrees, summed at equal level). Filter and delay model, not a
// capture of a real cab.
// ===========================================================================
struct Cab
{
    BQ hp, thump, box, v1, v2, v3, g1, g2, g3, lp1, lp2; OP off; DL<64> mic; float d;
    void init(float sr)
    {
        BQ* all[] = { &hp, &thump, &box, &v1, &v2, &v3, &g1, &g2, &g3, &lp1, &lp2 };
        for (BQ* b : all) b->init();
        mic.clear(); off.y = 0.f; off.set(4300.f, sr); d = 1.f + 0.000045f * sr;
        hp.c = bqHP(78.f, 0.95f, sr);                 // oversized closed back
        thump.c = bqPeak(115.f, 1.2f, 1.5f, sr);
        box.c = bqPeak(430.f, 0.9f, -4.5f, sr);
        v1.c = bqPeak(1250.f, 1.4f, -1.5f, sr);       // V30: upper-mid bite
        v2.c = bqPeak(2450.f, 1.3f, 6.5f, sr);
        v3.c = bqPeak(4100.f, 1.8f, 5.0f, sr);
        g1.c = bqPeak(780.f, 0.9f, 2.5f, sr);         // G12M: woody mids, softer top
        g2.c = bqPeak(2750.f, 1.1f, 4.0f, sr);
        g3.c = bqHighShelf(4300.f, -1.5f, sr);
    }
    void setTop(float fc, float sr) { lp1.c = bqLP(fc, 0.5412f, sr); lp2.c = bqLP(fc * 1.08f, 1.3066f, sr); }
    inline float run(float x)
    {
        const float c = box.run(thump.run(hp.run(x)));
        float y = 0.5f * (v3.run(v2.run(v1.run(c))) + g3.run(g2.run(g1.run(c))));
        y = lp2.run(lp1.run(y));
        mic.push(y);
        return 0.5f * (y + off.run(mic.tap(d)));
    }
};

struct Amp
{
    Cab cab;
    BQ inHp, preEq, mud, mid, bass, treb;
    OS4 os; BQ cHp[4]; OP cLp[4];   // gain stages run at 4x
    Smooth pre, ampM, cabM; int tone; float sr, env, aAtk, aRel;

    void prepare(float sr_)
    {
        sr = sr_;
        inHp.init(); preEq.init(); mud.init(); mid.init(); bass.init(); treb.init(); cab.init(sr);
        os.init(sr);
        env = 0.f; aAtk = opCoef(9.f, sr); aRel = opCoef(220.f, sr);
        for (int i = 0; i < 4; ++i) { cHp[i].init(); cLp[i].y = 0.f; cLp[i].a = 0.5f; }
        pre.init(1.f, 12.f, sr); ampM.init(1.f, 12.f, sr); cabM.init(1.f, 12.f, sr); tone = -1;
    }
    void setVoice(int t, float bassK, float trebK)
    {
        tone = t; const Voice& v = kVoice[t]; const float sr4 = sr * 4.f;
        inHp.c = bqHP(v.inHp, 0.7f, sr);
        preEq.c = bqPeak(v.preHz, v.preQ, v.preDb_, sr);
        for (int i = 0; i < v.n; ++i) { cHp[i].c = bqHP(v.cHp[i], 0.6f, sr4); cLp[i].set(v.cLp[i], sr4); }
        mud.c   = bqPeak(v.mudHz, 0.9f, v.mudDb, sr);
        mid.c   = bqPeak(v.midHz, v.midQ, v.midDb, sr);
        bass.c  = bqLowShelf(v.bassHz, v.bassDb + (bassK - 0.5f) * 18.f, sr);
        treb.c  = bqHighShelf(v.trebHz, v.trebDb + (trebK - 0.5f) * 18.f, sr);
        cab.setTop(v.cabTop, sr);
    }
    inline float run(float x, float outGain)
    {
        const Voice& v = kVoice[tone]; const float xin = x;
        x = preEq.run(inHp.run(x)) * pre.tick();
        if (v.comp > 0.f)   // the X100's built-in squash
        {
            const float a = fabs_(x);
            env += (a > env ? aAtk : aRel) * (a - env);
            x *= 3.4f / (1.f + 16.f * env);
        }
        float y = os.run(x, [this, &v](float s)
        {
            for (int k = 0; k < v.n; ++k)
            {
                s = ftanh(s * v.g[k] + v.bias[k]) - ftanh(v.bias[k]);
                s = cLp[k].run(cHp[k].run(s));
            }
            return s;
        });
        // tone stack + power amp + cabinet
        y = treb.run(bass.run(mid.run(mud.run(y))));
        y = ftanh(y * v.pwr) * (1.f / v.pwr);
        const float yc = cab.run(y);
        const float cm = cabM.tick(), am = ampM.tick();
        y = y + (yc - y) * cm;
        return y * outGain * am + xin * (1.f - am);
    }
};

// ===========================================================================
// RAD chorus - lush stereo BBD-style chorus (the Rockman signature)
// ===========================================================================
struct Chorus
{
    DL<2048> d[2]; OP lp[2]; float ph; Smooth mix;
    float base;
    void prepare(float sr)
    {
        d[0].clear(); d[1].clear(); lp[0].y = lp[1].y = 0.f; lp[0].set(6800.f, sr); lp[1].set(6800.f, sr);
        ph = 0.f; mix.init(0.f, 20.f, sr); base = 0.0105f * sr;
    }
    inline void run(float x, float& L, float& R, float rate, float depth, float sr, float mixT)
    {
        mix.t = mixT; const float m = mix.tick();
        d[0].push(x); d[1].push(x);
        ph += rate / sr; if (ph >= 1.f) ph -= 1.f;
        const float lfo = sin2pi(ph);
        const float dep = (0.0008f + depth * 0.0034f) * sr;
        const float wl = lp[0].run(d[0].tap(base + dep * lfo));
        const float wr = lp[1].run(d[1].tap(base - dep * lfo));
        const float dry = x * (1.f - m * 0.5f);
        L = dry + wl * m; R = dry + wr * m;
    }
};

// ===========================================================================
// Halo delay - Keeley Halo style dual-voice echo: second voice slightly
// longer and slowly modulated, damped warm feedback, stereo spread.
// ===========================================================================
struct Halo
{
    DL<65536> d[2]; OP damp[2], hp[2]; float modPh, tS, aT; Smooth inG; int maxD;
    void prepare(float sr)
    {
        d[0].clear(); d[1].clear();
        for (int c = 0; c < 2; ++c) { damp[c].y = hp[c].y = 0.f; damp[c].set(5600.f, sr); hp[c].set(140.f, sr); }
        modPh = 0.f; tS = 0.38f * sr; aT = opCoef(45.f, sr); inG.init(0.f, 25.f, sr);
        maxD = (int)(0.9f * sr); if (maxD > 65000) maxD = 65000;
    }
    inline void run(float& L, float& R, bool on, float timeMs, float fb, float halo, float mix, float sr)
    {
        inG.t = on ? 1.f : 0.f; const float ig = inG.tick();
        float tT = timeMs * 0.001f * sr; if (tT > (float)(maxD - 40)) tT = (float)(maxD - 40);
        tS += aT * (tT - tS);
        modPh += 0.33f / sr; if (modPh >= 1.f) modPh -= 1.f;
        const float mod = sin2pi(modPh) * halo * 0.0022f * sr;
        float in[2] = { L, R }, wet[2];
        for (int c = 0; c < 2; ++c)
        {
            const float t = tS * (c ? 1.013f : 1.f);
            float t2 = t * (1.f + 0.115f * halo) + mod;
            const float lim = (float)(maxD - 4); if (t2 > lim) t2 = lim; if (t2 < 4.f) t2 = 4.f;
            const float a = d[c].tap(t < 4.f ? 4.f : t), b = d[c].tap(t2);
            const float voice = a + b * (0.55f * halo);
            float f = damp[c].run(voice); f -= hp[c].run(f);
            f = ftanh(f * 1.15f) * 0.87f;
            d[c].push(in[c] * ig + f * fb);
            wet[c] = voice;
        }
        L = in[0] + wet[0] * mix; R = in[1] + wet[1] * mix;
    }
};

// ===========================================================================
// Strobe tuner. Coarse pitch from YIN picks the note; the fine reading
// comes from demodulating against the target note and watching the phase
// drift, exactly what a strobe disc does optically (sub-cent accuracy).
// ===========================================================================
struct Tuner
{
    BQ lp; float buf[1024]; int w, filled, since, dcount; float dsr;
    bool haveRef; int cur, cand, candN; float refHz, ph, zi, zq, zi2, zq2, pI, pQ, num, den, psi, aLp, aAvg;
    int note; float cents, strobe, coarse; bool voiced;

    void prepare(float sr)
    {
        lp.init(); lp.c = bqLP(1400.f, 0.7071f, sr);
        for (int i = 0; i < 1024; ++i) buf[i] = 0.f;
        w = filled = since = dcount = 0; dsr = sr * 0.25f;
        haveRef = false; cur = 0; cand = 0; candN = 0; refHz = 0.f; ph = 0.f;
        zi = zq = zi2 = zq2 = pI = pQ = num = den = psi = 0.f;
        aAvg = 1.f / (0.30f * dsr);
        note = 0; cents = 0.f; strobe = 0.5f; coarse = 0.f; voiced = false;
    }
    inline float at(int i) const { return buf[(w - filled + i) & 1023]; }

    void clearDemod() { zi = zq = zi2 = zq2 = pI = pQ = num = den = psi = 0.f; ph = 0.f; }

    inline void push(float x)
    {
        const float f = lp.run(x);
        if ((++dcount & 3) != 0) return;
        buf[w] = f; w = (w + 1) & 1023; if (filled < 1024) ++filled;
        if (haveRef) demod(f);
        if (++since >= 512) { since = 0; if (filled >= 812) analyse(); }
    }

    void demod(float x)
    {
        ph += refHz / dsr; if (ph >= 1.f) ph -= 1.f;
        const float I = x * cos2pi(ph), Q = -x * sin2pi(ph);
        zi += aLp * (I - zi);   zq += aLp * (Q - zq);
        zi2 += aLp * (zi - zi2); zq2 += aLp * (zq - zq2);
        const float cross = pI * zq2 - pQ * zi2, dot = zi2 * zi2 + zq2 * zq2;
        pI = zi2; pQ = zq2;
        num += aAvg * (cross - num); den += aAvg * (dot - den);
        if (den > 1e-12f)
        {
            const float dth = num / den;
            psi += dth;
            if (psi > kPi2 * 64.f) psi -= kPi2 * 64.f;
            if (psi < -kPi2 * 64.f) psi += kPi2 * 64.f;
        }
    }

    void analyse()
    {
        const int W = 512, TM = 300, start = filled - (W + TM);
        float mean = 0.f; for (int i = 0; i < W; ++i) mean += at(start + i); mean *= (1.f / 512.f);
        float en = 0.f; for (int i = 0; i < W; ++i) { const float v = at(start + i) - mean; en += v * v; }
        en = sqrt_(en * (1.f / 512.f));
        if (en < 0.0015f) { lost(); return; }
        static float dif[304];
        for (int tau = 1; tau <= TM; ++tau)
        {
            float s = 0.f;
            for (int i = 0; i < W; ++i) { const float d = at(start + i) - at(start + i + tau); s += d * d; }
            dif[tau] = s;
        }
        float run = 0.f; dif[0] = 1.f;
        for (int tau = 1; tau <= TM; ++tau) { run += dif[tau]; dif[tau] = run > 0.f ? dif[tau] * (float)tau / run : 1.f; }
        const int tmin = (int)(dsr / 1100.f); int best = -1;
        for (int tau = tmin; tau < TM; ++tau)
            if (dif[tau] < 0.15f) { while (tau + 1 < TM && dif[tau + 1] < dif[tau]) ++tau; best = tau; break; }
        if (best < 0)
        {
            float mv = 1.f;
            for (int tau = tmin; tau < TM; ++tau) if (dif[tau] < mv) { mv = dif[tau]; best = tau; }
            if (best < 0 || mv > 0.35f) { lost(); return; }
        }
        float bt = (float)best;
        if (best > 1 && best + 1 < TM)
        {
            const float s0 = dif[best - 1], s1 = dif[best], s2 = dif[best + 1];
            const float dn = 2.f * (2.f * s1 - s2 - s0);
            if (fabs_(dn) > 1e-9f) bt += (s2 - s0) / dn;
        }
        if (bt <= 1.f) { lost(); return; }
        const float f0 = dsr / bt;
        if (f0 < 36.f || f0 > 1300.f) { lost(); return; }
        const float midi = 69.f + 12.f * log2_(f0 * (1.f / 440.f));
        int nearest = (int)(midi + 0.5f);
        coarse = (midi - (float)nearest) * 100.f; voiced = true;

        if (!haveRef) { selectNote(nearest); }
        else if (nearest != cur)
        {
            if (nearest == cand) { if (++candN >= 2) selectNote(nearest); } else { cand = nearest; candN = 1; }
        }
        else candN = 0;

        float c = coarse;
        if (nearest == cur && den > 1e-9f)
        {
            const float dth = num / den;
            const float df = dth * dsr * 0.15915494f;
            const float r = df / refHz;
            const float fine = 1731.234f * (r - 0.5f * r * r + 0.3333f * r * r * r);
            if (fabs_(fine) < 45.f) c = fine;
        }
        cents = clampf(c, -50.f, 50.f);
        int nn = ((cur % 12) + 12) % 12; note = nn + 1;
        float t = psi * 0.15915494f * 4.f; t -= (float)(int)t; if (t < 0.f) t += 1.f;
        strobe = t;
    }
    void selectNote(int midiNote)
    {
        cur = midiNote; cand = midiNote; candN = 0; haveRef = true;
        refHz = 440.f * exp2_((float)(midiNote - 69) * 0.08333333f);
        const float bw = 0.02f * refHz < 4.f ? 4.f : 0.02f * refHz;
        const float w = kPi2 * bw / dsr; aLp = w / (1.f + w);
        clearDemod();
    }
    void lost()
    {
        voiced = false; note = 0; cents = 0.f; strobe = 0.5f; haveRef = false; cur = 0; clearDemod();
    }
};

// ===========================================================================
// WET reverb - smooth, pad-like modulated plate in the spirit of the
// Neunaber Wet v3: three controls (Mix, Depth, Tone), a long fixed pre-delay
// and gentle modulation. Dattorro-topology plate; never goes fully wet.
// ===========================================================================
template <int N> inline float apass(DL<N>& d, float x, float len, float g)
{
    const float dd = d.tap(len), v = x - g * dd;
    d.push(v);
    return dd + g * v;
}

struct Reverb
{
    DL<4096> pre, i0, i1, i2, i3, m0, m1;
    DL<16384> dl1, al2, dl2, dr1, ar2, dr2;
    OP bw, dampL, dampR; Smooth inG, decayS;
    float r, lOut, rOut, la, lb, cTone, sr;

    void prepare(float rate)
    {
        sr = rate; r = rate / 29761.f;
        pre.clear(); i0.clear(); i1.clear(); i2.clear(); i3.clear(); m0.clear(); m1.clear();
        dl1.clear(); al2.clear(); dl2.clear(); dr1.clear(); ar2.clear(); dr2.clear();
        bw.y = dampL.y = dampR.y = 0.f; lOut = rOut = 0.f; la = 0.f; lb = 0.37f; cTone = -1.f;
        inG.init(0.f, 25.f, rate); decayS.init(0.5f, 60.f, rate);
    }
    inline void run(float& L, float& R, bool on, float mix, float depth, float tone)
    {
        if (tone != cTone)
        {
            cTone = tone; const float fc = 1000.f * exp2_(tone * 3.6f);
            dampL.set(fc, sr); dampR.set(fc, sr); bw.set(fc * 3.f > sr * 0.4f ? sr * 0.4f : fc * 3.f, sr);
        }
        inG.t = on ? 1.f : 0.f; const float ig = inG.tick();
        decayS.t = 0.30f + 0.54f * depth; const float decay = decayS.tick();

        float x = (L + R) * 0.5f * ig;
        float pd = pre.tap(0.035f * sr); pre.push(x);
        x = bw.run(pd);
        x = apass(i0, x, 142.f * r, 0.75f);  x = apass(i1, x, 107.f * r, 0.75f);
        x = apass(i2, x, 379.f * r, 0.625f); x = apass(i3, x, 277.f * r, 0.625f);

        la += 0.9f / sr; if (la >= 1.f) la -= 1.f;
        lb += 1.1f / sr; if (lb >= 1.f) lb -= 1.f;
        const float exc = 12.f * r;
        // left tank
        float v = apass(m0, x + decay * rOut + kDen, 672.f * r + exc * sin2pi(la), 0.7f);
        float d1 = dl1.tap(4453.f * r); dl1.push(v);
        float a = apass(al2, dampL.run(d1) * decay, 1800.f * r, 0.5f);
        const float newL = dl2.tap(3720.f * r); dl2.push(a);
        // right tank
        v = apass(m1, x + decay * lOut + kDen, 908.f * r + exc * sin2pi(lb), 0.7f);
        d1 = dr1.tap(4217.f * r); dr1.push(v);
        a = apass(ar2, dampR.run(d1) * decay, 2656.f * r, 0.5f);
        const float newR = dr2.tap(3163.f * r); dr2.push(a);
        lOut = newL; rOut = newR;

        const float yL = dr1.tap(266.f * r) + dr1.tap(2974.f * r) - ar2.tap(1913.f * r) + dr2.tap(1996.f * r)
                       - dl1.tap(1990.f * r) - al2.tap(187.f * r) - dl2.tap(1066.f * r);
        const float yR = dl1.tap(353.f * r) + dl1.tap(3627.f * r) - al2.tap(1228.f * r) + dl2.tap(2673.f * r)
                       - dr1.tap(2111.f * r) - ar2.tap(335.f * r) - dr2.tap(121.f * r);
        const float dry = 1.f - 0.6f * mix, wg = mix * 0.9f;
        L = L * dry + yL * wg; R = R * dry + yR * wg;
    }
};

// ===========================================================================
// Parameters
// ===========================================================================
enum Param
{
    P_TONE, P_RAD, P_RADMIX, P_RADRATE, P_DRIVE, P_LEVEL, P_GATE, P_GTHR, P_GREL,
    P_BASS, P_TREB, P_TUNER, P_BOOST, P_BGAIN, P_BVOICE, P_OCT, P_OMODE, P_OCT1,
    P_OCTUP, P_ODIR, P_DLY, P_DTIME, P_DFB, P_HALO, P_DMIX, P_RADDEPTH, P_INGAIN, P_HIZ, P_HIZAMT, P_AMP, P_CAB, P_REV, P_RMIX, P_RDEPTH, P_RTONE, P_COMPON, P_COMP,
    P_NOTE, P_CENTS, P_STROBE,
    // added in 1.1 (appended, so the 1.0 parameter numbers don't move)
    P_BDRIVE, P_BBRIGHT, P_BGATE, P_RATDIST, P_RATFILT, P_RATLVL, P_RATGATE,
    // added in 1.2 (Keeley Angry Orange modes)
    P_ORDIST, P_ORTONE, P_ORLVL, P_ORGATE, P_COUNT
};
enum Kind { K_FLOAT, K_LOG, K_CHOICE, K_BOOL };

struct ParamSpec { const char* name; const char* unit; int kind; float lo, hi, def; int n; const char* const* names; int dec; };

const char* const kToneN[]  = { "REKT", "ALT", "SLO", "CLEAN" };
const char* const kOModeN[] = { "POLY", "ORANGE", "RODENT" };
const char* const kNoteN[]  = { "--", "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" };

const ParamSpec kSpec[P_COUNT] = {
    { "Tone", "", K_CHOICE, 0, 3, 0, 4, kToneN, 0 },
    { "Rad", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Rad Mix", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Rad Rate", "Hz", K_FLOAT, 0.1f, 3.f, 0.65f, 0, 0, 2 },
    { "Drive", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Level", "dB", K_FLOAT, -24, 12, 0, 0, 0, 1 },
    { "Gate", "", K_BOOL, 0, 1, 1, 0, 0, 0 },
    { "Gate Thr", "dB", K_FLOAT, -80, -20, -58, 0, 0, 0 },
    { "Gate Rel", "ms", K_FLOAT, 10, 500, 120, 0, 0, 0 },
    { "Bass", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Treble", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Tuner", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Boost", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "PD Volume", "dB", K_FLOAT, 0, 20, 10, 0, 0, 1 },
    { "PD Attack", "%", K_FLOAT, 0, 100, 55, 0, 0, 0 },
    { "Octaver", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Oct Mode", "", K_CHOICE, 0, 2, 0, 3, kOModeN, 0 },
    { "Oct Down", "%", K_FLOAT, 0, 100, 60, 0, 0, 0 },
    { "Oct Up", "%", K_FLOAT, 0, 100, 0, 0, 0, 0 },
    { "Dry", "%", K_FLOAT, 0, 100, 100, 0, 0, 0 },
    { "Delay", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Dly Time", "ms", K_LOG, 40, 900, 380, 0, 0, 0 },
    { "Dly Fdbk", "%", K_FLOAT, 0, 85, 38, 0, 0, 0 },
    { "Halo", "%", K_FLOAT, 0, 100, 45, 0, 0, 0 },
    { "Dly Mix", "%", K_FLOAT, 0, 60, 22, 0, 0, 0 },
    { "Rad Depth", "%", K_FLOAT, 0, 100, 55, 0, 0, 0 },
    { "In Gain", "dB", K_FLOAT, 0, 30, 0, 0, 0, 1 },
    { "Hi-Z Comp", "", K_BOOL, 0, 1, 1, 0, 0, 0 },
    { "Hi-Z Amount", "%", K_FLOAT, 0, 100, 60, 0, 0, 0 },
    { "Amp", "", K_BOOL, 0, 1, 1, 0, 0, 0 },
    { "Cab", "", K_BOOL, 0, 1, 1, 0, 0, 0 },
    { "Reverb", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Rev Mix", "%", K_FLOAT, 0, 100, 30, 0, 0, 0 },
    { "Rev Depth", "%", K_FLOAT, 0, 100, 55, 0, 0, 0 },
    { "Rev Tone", "%", K_FLOAT, 0, 100, 55, 0, 0, 0 },
    { "Compressor", "", K_BOOL, 0, 1, 0, 0, 0, 0 },
    { "Comp", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Note", "", K_CHOICE, 0, 12, 0, 13, kNoteN, 0 },
    { "Cents", "ct", K_FLOAT, -50, 50, 0, 0, 0, 1 },
    { "Strobe", "", K_FLOAT, 0, 1, 0, 0, 0, 2 },
    { "PD Drive", "%", K_FLOAT, 0, 100, 15, 0, 0, 0 },
    { "PD Bright", "%", K_FLOAT, 0, 100, 60, 0, 0, 0 },
    { "PD Gate", "dB", K_FLOAT, -80, -20, -58, 0, 0, 0 },
    { "Rodent Gain", "%", K_FLOAT, 0, 100, 80, 0, 0, 0 },
    { "Rodent Filter", "%", K_FLOAT, 0, 100, 35, 0, 0, 0 },
    { "Rodent Level", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Rodent Gate", "dB", K_FLOAT, -80, -20, -55, 0, 0, 0 },
    { "Orange Dist", "%", K_FLOAT, 0, 100, 70, 0, 0, 0 },
    { "Orange Tone", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Orange Level", "%", K_FLOAT, 0, 100, 50, 0, 0, 0 },
    { "Orange Gate", "dB", K_FLOAT, -80, -20, -55, 0, 0, 0 },
};

inline float plainOf(int i, float v)
{
    const ParamSpec& s = kSpec[i]; v = clampf(v, 0.f, 1.f);
    switch (s.kind)
    {
        case K_LOG:    return exp2_(log2_(s.lo) + v * (log2_(s.hi) - log2_(s.lo)));
        case K_CHOICE: return (float)(int)(v * (float)(s.n - 1) + 0.5f);
        case K_BOOL:   return v >= 0.5f ? 1.f : 0.f;
        default:       return s.lo + (s.hi - s.lo) * v;
    }
}
inline float normOf(int i, float p)
{
    const ParamSpec& s = kSpec[i];
    switch (s.kind)
    {
        case K_LOG:    return (log2_(p) - log2_(s.lo)) / (log2_(s.hi) - log2_(s.lo));
        case K_CHOICE: return s.n > 1 ? p / (float)(s.n - 1) : 0.f;
        case K_BOOL:   return p >= 0.5f ? 1.f : 0.f;
        default:       return (p - s.lo) / (s.hi - s.lo);
    }
}

int fmtNum(char* o, float v, int dec, int cap)
{
    int n = 0; if (v < 0.f) { o[n++] = '-'; v = -v; } else if (dec > 0 && cap == 1) { o[n++] = '+'; }
    float scale = 1.f; for (int i = 0; i < dec; ++i) scale *= 10.f;
    int total = (int)(v * scale + 0.5f);
    int ip = total, fp = 0; int div = 1; for (int i = 0; i < dec; ++i) div *= 10;
    if (dec > 0) { ip = 0; while (total >= div) { total -= div; ++ip; } fp = total; }
    char tmp[12]; int t = 0; if (ip == 0) tmp[t++] = '0';
    while (ip > 0) { int q = 0, r = ip; while (r >= 10) { r -= 10; ++q; } tmp[t++] = (char)('0' + r); ip = q; }
    while (t) o[n++] = tmp[--t];
    if (dec > 0)
    {
        o[n++] = '.'; char fr[4]; for (int i = dec - 1; i >= 0; --i) { int q = 0, r = fp; while (r >= 10) { r -= 10; ++q; } fr[i] = (char)('0' + r); fp = q; }
        for (int i = 0; i < dec; ++i) o[n++] = fr[i];
    }
    o[n] = 0; return n;
}
void cpy(char* d, const char* s, int cap) { int i = 0; while (s[i] && i < cap - 1) { d[i] = s[i]; ++i; } d[i] = 0; }
void cat(char* d, const char* s, int cap) { int n = 0; while (d[n]) ++n; int i = 0; while (s[i] && n + i < cap - 1) { d[n + i] = s[i]; ++i; } d[n + i] = 0; }

// ===========================================================================
// Engine
// ===========================================================================
struct Engine
{
    float pv[P_COUNT];
    float sr; int monoMode;           // 0 sum, 1 left, 2 right
    int program; bool ready;

    Gate gate; Comp comp; Octaver oct; Boost boost; Amp amp; Chorus chorus; Halo halo; Reverb rev; Tuner tuner;
    Smooth level, mute, radOn; BQ dcL, dcR;
    float cTone, cBass, cTreb, cGrel, cHiz;
    BQ hizPk, hizS1; Smooth inGain, hizGain;

    void applyDefaults()
    {
        for (int i = 0; i < P_COUNT; ++i) pv[i] = normOf(i, kSpec[i].def);
    }

    void prepare(float rate)
    {
        sr = rate < 8000.f ? 44100.f : rate; monoMode = 0;
        gate.prepare(sr); comp.prepare(sr); oct.prepare(sr); boost.init(sr); amp.prepare(sr);
        chorus.prepare(sr); halo.prepare(sr); rev.prepare(sr); tuner.prepare(sr);
        level.init(1.f, 15.f, sr); mute.init(1.f, 10.f, sr); radOn.init(0.f, 15.f, sr);
        dcL.init(); dcR.init(); dcL.c = bqHP(18.f, 0.7f, sr); dcR.c = dcL.c;
        hizPk.init(); hizS1.init(); inGain.init(1.f, 15.f, sr); hizGain.init(1.f, 15.f, sr);
        cTone = cBass = cTreb = cGrel = cHiz = -1.f; ready = true;
    }

    float P(int i) const { return plainOf(i, pv[i]); }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        // --- parameters -------------------------------------------------
        const int tone = (int)P(P_TONE);
        const float bassK = pv[P_BASS], trebK = pv[P_TREB];
        if ((float)tone != cTone || bassK != cBass || trebK != cTreb)
        { cTone = (float)tone; cBass = bassK; cTreb = trebK; amp.setVoice(tone, bassK, trebK); }
        boost.set(pv[P_BVOICE], pv[P_BBRIGHT], pv[P_BDRIVE], pv[P_BGATE]);
        oct.rat.set(pv[P_RATDIST], pv[P_RATFILT], pv[P_RATLVL], pv[P_RATGATE]);
        oct.orange.set(pv[P_ORDIST], pv[P_ORTONE], pv[P_ORLVL], pv[P_ORGATE]);
        // Hi-Z compensation: a line input loads the pickups (~10k), which rolls off the
        // top end and leaves it dark and boomy. Put the highs and the resonant peak back,
        // and add the gain an instrument input would have had. The gain goes in after
        // the gate, so it doesn't move the gate threshold.
        const bool hizOn = P(P_HIZ) > 0.5f; const float hz = pv[P_HIZAMT];
        if (hz != cHiz)
        {
            cHiz = hz;
            hizPk.c = bqPeak(3400.f, 0.8f, 5.f * hz, sr);
            hizS1.c = bqHighShelf(1300.f, 8.f * hz, sr);
        }
        hizGain.t = hizOn ? dB2g(15.f * hz) : 1.f;
        inGain.t = dB2g(P(P_INGAIN));
        const float grel = P(P_GREL);
        if (grel != cGrel) { cGrel = grel; gate.setRelease(grel, sr); }

        const Voice& vo = kVoice[tone];
        const float drive = pv[P_DRIVE];
        amp.pre.t = dB2g(vo.preDb + (drive - 0.5f) * 36.f);
        const float lvl = dB2g(P(P_LEVEL));
        level.t = lvl;
        const bool gateOn = P(P_GATE) > 0.5f;
        const float gthr = dB2g(P(P_GTHR));
        const bool tunerOn = P(P_TUNER) > 0.5f;
        mute.t = tunerOn ? 0.f : 1.f;
        boost.on.t = P(P_BOOST) > 0.5f ? 1.f : 0.f;
        boost.gain.t = dB2g(P(P_BGAIN));
        amp.ampM.t = P(P_AMP) > 0.5f ? 1.f : 0.f; amp.cabM.t = P(P_CAB) > 0.5f ? 1.f : 0.f;
        const bool octOn = P(P_OCT) > 0.5f;
        oct.on.t = octOn ? 1.f : 0.f;
        oct.gD.t = pv[P_OCT1] * 1.5f; oct.gU.t = pv[P_OCTUP] * 1.5f; oct.gDry.t = pv[P_ODIR];
        comp.on.t = P(P_COMPON) > 0.5f ? 1.f : 0.f; comp.amt.t = pv[P_COMP];
        const int omode = (int)P(P_OMODE);
        const bool radP = P(P_RAD) > 0.5f;
        const float radMix = radP ? pv[P_RADMIX] * 0.9f : 0.f;
        const float radRate = P(P_RADRATE), radDepth = pv[P_RADDEPTH];
        const bool revOn = P(P_REV) > 0.5f; const float rMix = pv[P_RMIX], rDepth = pv[P_RDEPTH], rTone = pv[P_RTONE];
        const bool dlyOn = P(P_DLY) > 0.5f;
        const float dTime = P(P_DTIME), dFb = P(P_DFB) * 0.01f, dHalo = pv[P_HALO], dMix = P(P_DMIX) * 0.01f;

        // --- mono source selection -------------------------------------
        float eL = 0.f, eR = 0.f;
        for (int i = 0; i < n; i += 2) { eL += inL[i] * inL[i]; eR += inR[i] * inR[i]; }
        if (eL > 100.f * eR + 1e-9f) monoMode = 1;
        else if (eR > 100.f * eL + 1e-9f) monoMode = 2;
        else if (eL > 1e-9f || eR > 1e-9f) monoMode = 0;

        bool bad = false;
        for (int i = 0; i < n; ++i)
        {
            float x = monoMode == 1 ? inL[i] : (monoMode == 2 ? inR[i] : 0.5f * (inL[i] + inR[i]));
            x *= inGain.tick();
            if (hizOn) x = hizS1.run(hizPk.run(x));
            tuner.push(x);
            x = gate.run(x, gateOn, gthr) * hizGain.tick();
            x = comp.run(x);
            if (oct.active() || octOn) x = oct.run(x, omode);
            x = boost.run(x);
            float y = amp.run(x, dB2g(vo.outDb));
            float L, R;
            chorus.run(y, L, R, radRate, radDepth, sr, radMix);
            halo.run(L, R, dlyOn, dTime, dFb, dHalo, dMix, sr);
            rev.run(L, R, revOn, rMix, rDepth, rTone);
            const float g = level.tick() * mute.tick();
            L = dcL.run(L) * g; R = dcR.run(R) * g;
            L = soft(L); R = soft(R);
            if (!(L == L) || !(R == R)) bad = true;
            outL[i] = L; outR[i] = R;
        }
        if (bad)
        {
            prepare(sr);
            for (int i = 0; i < n; ++i) { outL[i] = 0.f; outR[i] = 0.f; }
        }

        // --- tuner read-outs -------------------------------------------
        if (tunerOn)
        {
            pv[P_NOTE] = (float)tuner.note / 12.f;
            pv[P_CENTS] = (tuner.cents + 50.f) * 0.01f;
            pv[P_STROBE] = tuner.strobe;
        }
        else { pv[P_NOTE] = 0.f; pv[P_CENTS] = 0.5f; pv[P_STROBE] = 0.5f; }
    }

    static inline float soft(float x)
    {
        const float a = fabs_(x);
        if (a < 0.8f) return x;
        const float s = x < 0.f ? -1.f : 1.f;
        return s * (0.8f + 0.2f * ftanh((a - 0.8f) * 5.f));
    }
};

// ===========================================================================
// Programs
// ===========================================================================
const char* const kProgName[5] = { "REKT", "ALT", "SLO", "CLEAN", "OCTAVE LEAD" };

void loadProgram(Engine& e, int idx)
{
    float keepNote = e.pv[P_NOTE], keepC = e.pv[P_CENTS], keepS = e.pv[P_STROBE];
    e.applyDefaults();
    auto S = [&](int p, float plain) { e.pv[p] = normOf(p, plain); };
    switch (idx)
    {
        case 0: S(P_TONE, 0); S(P_DRIVE, 62); S(P_GTHR, -52); S(P_BOOST, 1); S(P_BVOICE, 65); S(P_BGAIN, 10); break;
        case 1: S(P_TONE, 1); S(P_DRIVE, 52); S(P_GTHR, -58); break;
        case 2: S(P_TONE, 2); S(P_DRIVE, 56); S(P_COMPON, 1); S(P_COMP, 30); S(P_REV, 1); S(P_RMIX, 20); S(P_BOOST, 1); S(P_BVOICE, 35); S(P_BGAIN, 6);
                S(P_RAD, 1); S(P_RADMIX, 35); S(P_DLY, 1); S(P_DMIX, 24); S(P_HALO, 60); break;
        case 3: S(P_TONE, 3); S(P_DRIVE, 28); S(P_COMPON, 1); S(P_COMP, 55); S(P_REV, 1); S(P_RMIX, 28); S(P_GTHR, -64); S(P_RAD, 1); S(P_RADMIX, 55); S(P_DLY, 1); S(P_DMIX, 18); break;
        case 4: S(P_TONE, 2); S(P_DRIVE, 58); S(P_OCT, 1); S(P_OMODE, 0); S(P_OCT1, 65); S(P_OCTUP, 25); S(P_BOOST, 1); break;
    }
    e.pv[P_NOTE] = keepNote; e.pv[P_CENTS] = keepC; e.pv[P_STROBE] = keepS;
    e.program = idx;
}

// ===========================================================================
// VST2 glue
// ===========================================================================
struct Instance { AEffect fx; Engine eng; bool used; HostCallback host; int wait, textWait; float sent[3]; };

// MPC only redraws a control when the plugin reports it. While the tuner runs,
// send the read-outs that moved (~25 Hz) and ask for a text redraw when the note
// or cents changed (~10 Hz at most). Called from the audio callback, after process.
void reportTuner(AEffect* a, i32 n)
{
    Instance& in = *(Instance*)a->object; Engine& e = in.eng;
    if (!in.host) return;
    if (in.textWait > 0) in.textWait -= n;
    in.wait -= n; if (in.wait > 0) return;
    in.wait = (int)(e.sr * 0.04f);
    bool text = false;
    for (int k = 0; k < 3; ++k)
    {
        const int i = P_NOTE + k; const float v = e.pv[i];
        const float step = k == 1 ? 0.004f : 0.002f;
        if (k < 2 && in.textWait > 0) continue;
        if (fabs_(v - in.sent[k]) < step) continue;
        in.sent[k] = v; if (k < 2) text = true;
        in.host(a, 0 /* audioMasterAutomate */, i, 0, 0, v);
    }
    if (text) { in.textWait = (int)(e.sr * 0.1f); in.host(a, 42 /* audioMasterUpdateDisplay */, 0, 0, 0, 0.f); }
}
Instance g_pool[4];

Engine& E(AEffect* a) { return ((Instance*)a->object)->eng; }

void procRep(AEffect* a, float** in, float** out, i32 n)
{
    Engine& e = E(a); if (!e.ready) return;
    const float* il = in[0]; const float* ir = in[1] ? in[1] : in[0];
    e.process(il, ir, out[0], out[1], n);
    reportTuner(a, n);
}
void procAcc(AEffect* a, float** in, float** out, i32 n)
{
    float tl[256], tr[256]; Engine& e = E(a); if (!e.ready) return;
    for (int base = 0; base < n; base += 256)
    {
        const int m = n - base < 256 ? n - base : 256;
        e.process(in[0] + base, (in[1] ? in[1] : in[0]) + base, tl, tr, m);
        for (int i = 0; i < m; ++i) { out[0][base + i] += tl[i]; out[1][base + i] += tr[i]; }
    }
}
void setParam(AEffect* a, i32 i, float v) { if (i >= 0 && i < P_COUNT) E(a).pv[i] = clampf(v, 0.f, 1.f); }
float getParam(AEffect* a, i32 i) { return (i >= 0 && i < P_COUNT) ? E(a).pv[i] : 0.f; }

void paramDisplay(Engine& e, int i, char* out)
{
    const ParamSpec& s = kSpec[i]; const float p = plainOf(i, e.pv[i]);
    if (s.kind == K_BOOL) { cpy(out, p > 0.5f ? "ON" : "OFF", 24); return; }
    if (s.kind == K_CHOICE)
    {
        if (i == P_NOTE && (int)p == 0) { cpy(out, "--", 24); return; }
        cpy(out, s.names[(int)p], 24); return;
    }
    if ((i == P_BGATE || i == P_RATGATE || i == P_ORGATE) && e.pv[i] < 0.005f) { cpy(out, "OFF", 24); return; }
    char t[16]; fmtNum(t, p, s.dec, i == P_CENTS ? 1 : 0); cpy(out, t, 24);
    if (s.unit[0]) { cat(out, " ", 24); cat(out, s.unit, 24); }
}

iptr dispatch(AEffect* a, i32 op, i32 index, iptr value, void* ptr, float opt)
{
    Engine& e = E(a); char* s = (char*)ptr;
    switch (op)
    {
        case effOpen: return 0;
        case effClose: ((Instance*)a->object)->used = false; return 0;
        case effSetProgram: if (value >= 0 && value < 5) loadProgram(e, (int)value); return 0;
        case effGetProgram: return e.program;
        case effSetProgramName: return 0;
        case effGetProgramName: cpy(s, kProgName[e.program], 24); return 0;
        case effGetProgramNameIndexed: if (index >= 0 && index < 5) { cpy(s, kProgName[index], 24); return 1; } return 0;
        case effGetParamLabel: if (index >= 0 && index < P_COUNT) cpy(s, kSpec[index].unit, 8); return 0;
        case effGetParamDisplay: if (index >= 0 && index < P_COUNT) paramDisplay(e, index, s); return 0;
        case effGetParamName: if (index >= 0 && index < P_COUNT) cpy(s, kSpec[index].name, 16); return 0;
        case effSetSampleRate: e.prepare(opt); a->initialDelay = e.gate.lookN; return 0;
        case effSetBlockSize: return 0;
        case effMainsChanged: if (value) e.prepare(e.sr); return 0;
        case effProcessEvents: return 1;
        case effCanBeAutomated: return (index >= 0 && index < P_COUNT && (index < P_NOTE || index > P_STROBE)) ? 1 : 0;
        case effGetInputProperties:
        case effGetOutputProperties:
        {
            VstPinProperties* p = (VstPinProperties*)ptr;
            if (index > 1) return 0;
            cpy(p->label, index ? "Right" : "Left", 64); p->flags = kVstPinIsActive | kVstPinIsStereo;
            p->arrangementType = 1; cpy(p->shortLabel, index ? "R" : "L", 8); return 1;
        }
        case effGetPlugCategory: return kPlugCategEffect;
        case effGetEffectName: cpy(s, "MetalGuy", 32); return 1;
        case effGetProductString: cpy(s, "MetalGuy", 32); return 1;
        case effGetVendorString: cpy(s, "Doctor Disco", 64); return 1;
        case effGetVendorVersion: return 1200;
        case effGetTailSize: return 0;
        case effGetVstVersion: return 2400;
        case effStartProcess: case effStopProcess: return 0;
        default: return 0;
    }
}

}  // namespace

MD_EXPORT AEffect* VSTPluginMain(HostCallback);
MD_EXPORT AEffect* mdMain(HostCallback) __asm__("main");

MD_EXPORT AEffect* VSTPluginMain(HostCallback cb)
{
    Instance* inst = 0;
    for (int i = 0; i < 4; ++i) if (!g_pool[i].used) { inst = &g_pool[i]; break; }
    if (!inst) return 0;
    memset(inst, 0, sizeof(Instance));
    inst->used = true;
    Engine& e = inst->eng;
    e.applyDefaults(); loadProgram(e, 0);
    e.prepare(44100.f);

    inst->host = cb; inst->wait = inst->textWait = 0; inst->sent[0] = 0.f; inst->sent[1] = 0.5f; inst->sent[2] = 0.5f;
    AEffect& f = inst->fx;
    f.magic = kEffectMagic; f.dispatcher = dispatch; f.process = procAcc;
    f.setParameter = setParam; f.getParameter = getParam;
    f.numPrograms = 5; f.numParams = P_COUNT; f.numInputs = 2; f.numOutputs = 2;
    f.flags = effFlagsCanReplacing; f.initialDelay = e.gate.lookN;
    f.object = inst; f.uniqueID = 0x44644d67; f.version = 1200;
    f.processReplacing = procRep; f.processDoubleReplacing = 0;
    return &f;
}
MD_EXPORT AEffect* mdMain(HostCallback cb) { return VSTPluginMain(cb); }
