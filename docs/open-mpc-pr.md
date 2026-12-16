# PR title
Add MetalGuy (effect, untested on hardware)

# PR body

## What and why
Adds `catalog/plugins/metalguy.json`: MetalGuy, a guitar insert effect for the MPC Key 37 (Gen 1) and other MPCs, in the style of a Rockman X100. Four amp voices (REKT, ALT, SLO, CLEAN) each with a filter-based cab, Hi-Z input compensation, noise gate, one-knob compressor, octaver (Dry / Down / Up), EP-style boost, stereo chorus, dual-voice delay, plate reverb with a Tone knob, and a strobe tuner. MIT, source in the repo. No ROMs, samples or third-party content.

**Not tested on a device.** I do not have access to an MPC. It was checked offline only: 52 automated DSP checks in a native test host (pitch accuracy, levels, gate, tuner accuracy, stability fuzz with random settings), and the zips below pass `catalog_check.py --catalog`. Nobody has loaded it in MPC or listened to the tones. I have not added a `tested.json`, so it should list as "Listed" until someone does. If you would rather hold it as Experimental until a device test exists, I am fine with that.

Distribution: the release carries only `MetalGuy-1.0.0-mpc-sdk.zip` (one `Doctor Disco - VST - MetalGuy/` folder with `plugin.json`, `version.xml`, `VST/` with arm32 and arm64 builds, `Plugin Skins/`, `Q-Links.json`), so the entry has no `asset_pattern` and the catalog converts it. The binaries are freestanding (no libc, no NEEDED libraries) and build from `src/metalguy.cpp` with `build.sh`.

Naming and branding: the name and skin art are original (MetalGuy logo, generic stamped labels). "Rockman X100 style" appears only as a description in the summary. No manufacturer logos or names are in the skin or screenshot. The screenshot is an offline render of the skin, not a device capture (knobs are placeholders), and is pinned to a commit.

## Checks
- [x] Offline first: native DSP tests (`tests/run_tests.py`, 52 checks) and an offline skin render
- [ ] Device-verified: **no, offline only**
- [x] Catalog-conformant: `tools/sdk_release.py` then `catalog_check.py --catalog`:
  ```
  MetalGuy-1.0.0-mpc-armv7.zip   OK: metalguy 1.0.0 (1 warnings)  warning: max_glibc not recorded
  MetalGuy-1.0.0-mpc-aarch64.zip OK: metalguy 1.0.0 (1 warnings)  warning: max_glibc not recorded
  ```
  (the plugin links no shared libraries, so there is no glibc version to record)
- [x] No manufacturer names or logos in the skin art, screenshot or plugin name
- [x] `style` is `multi-fx`; 8 tags from `catalog/tags.json`
- [x] Topic branch, one entry, screenshot pinned to a commit
- [x] Docs synced: no docs needed (catalog entry only)
- [x] Device-generic

SHA-256 of `MetalGuy-1.0.0-mpc-sdk.zip` (the release asset): `17db7f32fd6591d900bda0f2d5641e2bd02ad97acdee5267b21d46c89a363492`

`python3 tools/catalog_build.py --check-registry`: 559 entries, 0 problems.
