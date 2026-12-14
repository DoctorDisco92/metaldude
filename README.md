# MetalDude — MPC Key 37 insert effect

A Rockman X100-style insert effect built for the Akai MPC Key 37 (and other MPC
standalone hardware on MPC OS 3.10.1 or newer). Four amp voicings, a toggleable
Rockman-style chorus on RAD, a noise gate, a strobe tuner, a plate reverb and a
Keeley Halo-style dual-tap delay.

## Install

1. Unzip `metaldude-1.0.0-mpc.zip`.
2. Copy the folder `Doctor Disco - VST - MetalDude` into a folder named
   `VST2 Plugins` on a USB drive or SD card.
3. Plug the drive into the MPC, then open
   **Preferences → Enhancements (Beta)** and enable **Enable Enhancements** and
   **External Plugin Support**.
4. Rescan plugins (or reboot the MPC). MetalDude appears as an insert effect
   under manufacturer **Doctor Disco**.

Requires MPC OS 3.10.1 or newer. No computer and no iLok are involved — the
plugin runs natively on the MPC's ARM processor.

## The four tones

Switch with the REKT / ALT / SLO / CLEAN buttons on the AMP page (or the same
row at the bottom of the TONE page).

| Tone | Voicing | Reference you sent |
| --- | --- | --- |
| **REKT** | Tight, aggressive high gain with a scooped mid and fast attack | Killswitch Engage — "My Last Serenade" |
| **ALT** | Mid-forward '90s alt-rock crunch, slightly looser and brighter | Weezer — "Pork and Beans" |
| **SLO** | Smooth '80s high-gain lead, singing and compressed | Dokken — "Breaking the Chains" |
| **CLEAN** | Glassy, heavily compressed clean with sparkle on top | Candlebox — "Far Behind" |

Each tone carries its own input gain, saturation shape, mid/high voicing,
interstage filtering, speaker-cabinet curve, compressor threshold/ratio/release
and output trim, so switching tones changes the character, not just the gain.

## RAD chorus

**RAD** (on the AMP page) toggles the Rockman-style chorus. It is a short
BBD-flavoured chorus: about 22 ms of base delay modulated ±5.5 ms by a triangle
LFO, opposite phase on left and right for width, with the wet side low-passed at
6.8 kHz to keep the darker bucket-brigade character. RAD MIX and RAD RATE are on
the FX page; the default rate (0.42 Hz) and mix sit close to the X100's fixed
chorus.

## Noise gate

Always available on the TONE page: GATE on/off, GATE THR (−80 to −20 dB) and
GATE REL (release). The detector is fast (0.6 ms) with a 45 ms hold and
hysteresis, so it clamps amp hiss between phrases without chopping sustained
notes or stuttering on decay.

## Strobe tuner

The TUNE page has a scrolling strobe display, a large note readout and a cents
readout. It is chromatic (C through B), reads roughly 40 Hz to 1.2 kHz, and turns
the note green when you are within 2 cents. The strobe drifts left when flat and
right when sharp, faster the further out you are — the usual strobe behaviour.
Tuning is measured on the raw input before the amp, so it works with the gate
closed and with heavy gain.

## Delay and reverb

**Halo** (FX page) is a dual-tap delay in the spirit of the Keeley Halo: tap A at
the set time, tap B at 1.115× that time with a slow sine modulation, the right
channel offset slightly for stereo spread, and feedback that is damped at 5.6 kHz
and high-passed at 140 Hz so repeats thicken instead of piling up. DLY TIME,
DLY FDBK, HALO (tap B level) and DLY MIX control it.

**Reverb** is a plate-style network (eight combs and four allpasses per channel,
16 ms pre-delay, left and right networks detuned against each other) with SIZE,
TONE and MIX.

## Signal path

Input → tuner tap → gate → low cut → drive → pre-EQ → compressor → shape →
interstage filters → shape → cabinet → presence → RAD chorus → Halo delay →
plate reverb → level → output.

## Pages and knobs

| Page | Touch controls |
| --- | --- |
| **AMP** | Tone buttons and RAD toggle on the leather/steel panel |
| **TONE** | Drive, Presence, Low Cut, Level, Gate Thr, Gate Rel, GATE toggle, tone row |
| **FX** | DELAY toggle, Dly Time, Dly Fdbk, Halo, Dly Mix, REVERB toggle, Rev Size, Rev Tone, Rev Mix, Rad Mix, Rad Rate |
| **TUNE** | Strobe display, note and cents readouts, TUNER toggle |

Every knob also responds to the hardware Q-Links, mapped per page, and
double-tapping a knob opens the large edit overlay.

## Notes

- The CH and RAD footswitches on the panel are artwork, matching your mockup;
  the MPC reports no footswitch presses to plugin UIs, so tone switching and
  chorus are done with the on-screen buttons.
- Programs ship with REKT, ALT, SLO, CLEAN and HALO LEAD presets.
- Settings are saved with the MPC project; no external files are written.

## Support

If the plugin does not appear, confirm MPC OS is 3.10.1+, that External Plugin
Support is enabled, and that the folder is named exactly
`Doctor Disco - VST - MetalDude` inside `VST2 Plugins`.
