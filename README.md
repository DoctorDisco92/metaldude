# MetalGuy

A Rockman X100 style insert effect for the **Akai MPC Key 37 (Gen 1)** standalone mode (native VST2 `.so`, ARM Linux).
Freestanding build: no libc, no external dependencies.

## Signal chain

`Hi-Z > Gate > Compressor > Octaver > Boost > Amp > Cab > RAD chorus > Halo delay > WET reverb`

The strobe tuner taps the signal after the Hi-Z EQ and mutes the output while it is on.

The screen uses three tabs (**AMP** with the tuner, **TONE + FX**, **PEDALS**); a fourth tab does not open on a Key 37.

| Section | What it is |
|---|---|
| Amps | **REKT** (Rectifier, modern metalcore), **ALT** (Mesa + Marshall alt rock), **SLO** (Soldano SLO 100 lead), **CLEAN** (Rockman X100 CLN2). Gain stages run 4x oversampled. Each has a filter-based speaker-cab simulation (not an IR). |
| Hi-Z | Adds instrument-level gain and restores the top end a pickup loses into a line input. |
| Gate | Look-ahead noise gate with threshold and release. |
| Compressor | One knob (threshold, ratio and make-up move together). |
| Octaver | **Dry**, **Octave Down**, **Octave Up**. Modes POLY, ORANGE (Keeley Angry Orange style: DS-1 into Big Muff style fuzz; Dist, Tone, Level, Gate) and RODENT (Keeley Super Rodent style: SD-1 into RAT; Gain, Filter, Level, Gate). Each distortion mode has its own noise gate. |
| Boost | Horizon Devices Precision Drive style: Volume, Drive, Attack, Bright and its own Gate. |
| RAD | Rockman style stereo chorus. |
| Delay | Keeley Halo style dual-voice delay. |
| Reverb | Neunaber WET v3 style plate with Depth, Mix and Tone. |
| Tuner | Strobe display on the AMP page. |

## Install

1. Download `release/MetalGuy-1.2.0.zip` (or `MetalGuy-1.2.0-mpc-sdk.zip`, the single-folder format open-mpc uses) and unzip it.
2. Copy the `VST2 Plugins/Doctor Disco - VST - MetalGuy` folder into the `VST2 Plugins` folder on your MPC's storage, following the same layout as your other external plugins.
3. Restart the MPC and add **MetalGuy** as an insert.

## Build

Needs clang + lld. `./build.sh` builds ARM32 and ARM64 `.so` files and a native test library; `python3 tests/run_tests.py` runs the DSP tests (numpy/scipy); `python3 tools/package.py` builds the release zip.

## Honest status

- Run on an MPC Key 37 (1.1.0; 1.2.0 is a test build). No other models have been tried. The DSP also has 63 automated checks in a native test host.
- The plugin folder layout, `plugin.json`, and skin/Q-Link JSON are modeled on an earlier working plugin, not verified against an official spec, and no `version.xml` is included. The open-mpc catalog tooling generates its own packaging and may need adjustments.
- The strobe display refresh depends on how often the MPC polls parameters.
- The octaver uses time-domain pitch shifting: good on chords, slightly artifacty on the lowest notes.
- Both 32-bit and 64-bit ARM builds are included.

MIT licensed.
