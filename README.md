<p align="center">
  <img src="docs/logo.png" width="140" alt="RP5 Speaker Tune logo">
</p>

<h1 align="center">RP5 Speaker Tune</h1>

<p align="center">
  <b>One switch in Game Mode that fixes the Retroid Pocket 5 speakers on <a href="https://armadaos.dev/">Armada OS</a>.</b><br>
  No system files changed · headphones untouched · about 1.5 ms of delay
</p>

<p align="center">
  <a href="https://github.com/OunissiDhiaEddine/RP5-AOSAF/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/OunissiDhiaEddine/RP5-AOSAF?color=1b8cff"></a>
  <a href="https://github.com/OunissiDhiaEddine/RP5-AOSAF/actions/workflows/build.yml"><img alt="Build status" src="https://github.com/OunissiDhiaEddine/RP5-AOSAF/actions/workflows/build.yml/badge.svg?branch=main"></a>
  <img alt="Platform: Armada OS on ARM64" src="https://img.shields.io/badge/Armada_OS-ARM64-23232e">
  <a href="LICENSE"><img alt="License: GPL-2.0" src="https://img.shields.io/badge/license-GPL--2.0-23232e"></a>
</p>

<p align="center">
  <img src="docs/screenshots/plugin.png" width="820" alt="The plugin's panel, with the tuning on and off">
</p>

<p align="center"><sub>Rendered from the plugin's own interface code outside Steam, so the styling differs slightly on the console.</sub></p>

## Why

The Retroid Pocket 5 speakers sound bad out of the box. On Android, the community fixes them with
[jdsp4rp5](https://github.com/kokoko3k/jdsp4rp5.app), which works by changing Android's own audio files, so it cannot
run on Armada. This is a native version for Armada, built on the same measured curves.

## Features

- **Set it once.** The tuning comes back after every reboot, in Game Mode and on the desktop.
- **Only the built-in speakers change.** Headphones and HDMI are left alone.
- **Made for games.** It adds about 1.5 ms of delay. The Android version adds about 70 ms.
- **Fails safe.** If the filter ever stops, sound goes straight to the speakers.
- **Leaves the system alone.** Everything lives in your home folder, and the volume buttons work as before.

## Install

**From the desktop (easiest).** Switch to Desktop Mode, open Konsole and run:

```bash
curl -fsSL https://raw.githubusercontent.com/OunissiDhiaEddine/RP5-AOSAF/main/install.sh | bash
```

The speakers are tuned right away. It asks for your password once, to add the switch to Decky, and the Steam interface
reloads at the end.

**Without leaving Game Mode.** Open Decky's settings, turn on Developer mode, then in the Developer tab choose
*Install Plugin from URL* and enter:

```
https://github.com/OunissiDhiaEddine/RP5-AOSAF/releases/latest/download/rp5-speaker-tune.zip
```

Then open **RP5 Speaker Tune** in the quick access menu and turn on **Tune speakers**.

### Supported consoles

| Console | Status |
| --- | --- |
| Retroid Pocket 5 | Works, confirmed by ear on one console |
| Retroid Pocket Flip 2 | Has its own curve, not tried on a console yet |
| Anything else | No measured curve, so it refuses to turn on |

> [!NOTE]
> The curves were measured on Android, which processes sound a little differently, so they may need adjusting on
> Armada. Start at a low volume, and please [report how it sounds](../../issues).

## Use

| Control | What it does |
| --- | --- |
| **Tune speakers** | Turns the correction on or off. It remembers your choice. |
| **Loudness** | 6 to 15 dB, 15 by default as on Android. Lower it if loud scenes sound squashed. |

Expect clearer, more even sound, possibly a bit quieter than before. Do not expect bass: these speakers play almost
nothing below 400 Hz.

To remove it, uninstall the plugin in Decky. Without Decky:

```bash
python3 ~/.local/share/rp5-speaker-tune/tune.py uninstall
```

<details>
<summary><b>If something is wrong</b></summary>

Run this in Konsole and put the output in an [issue](../../issues):

```bash
python3 ~/.local/share/rp5-speaker-tune/tune.py status; journalctl --user -u rp5-speaker-tune -n 30
```

If you also use an equalizer from another plugin, turn one of the two off, or both will apply.

</details>

## How it works

A systemd user service runs a PipeWire filter-chain. WirePlumber's *smart filter* policy inserts it in front of the
speaker, and only when sound goes there:

```mermaid
flowchart LR
    G[Game or app] --> D{Output}
    D -->|Headphones, HDMI| H[Untouched]
    D -->|Speakers| P
    subgraph Speaker Tune
        P[High-pass<br>250 Hz] --> E[9-band<br>correction] --> L[Gain and<br>limiter]
    end
    L --> S[Built-in speakers]
```

<p align="center">
  <img src="docs/response.png" width="820" alt="Line chart: the filter's measured response follows the community curve from 480 Hz up, and removes bass below about 250 Hz">
</p>

<p align="center"><sub>Measured by playing noise through the running filter in the test container (<a href="docs/response.csv">data</a>).</sub></p>

- **No added latency from the correction.** The community curve is fitted with 9 biquad filters, within 1 dB on the
  Pocket 5 and 1.5 dB on the Flip 2 (`tools/fit_eq.py`).
- **A limiter written for this.** PipeWire has none, so `dsp/limiter.c` adds a small stereo one with 1.5 ms of
  lookahead. Its output never goes above -0.1 dB.
- **A high-pass the Android version lacks.** It removes bass the speakers cannot play, which would only strain them and
  make the limiter work harder.

### Built with

| Part | Technology |
| --- | --- |
| Limiter | C, as a LADSPA plugin cross-compiled for ARM64 |
| Audio routing | PipeWire filter-chain, WirePlumber smart filters, systemd |
| Control and installer | Python standard library, Bash |
| Game Mode interface | TypeScript and React, on Decky Loader |
| Tests | Booted Fedora containers with real PipeWire, on every push |

### Development

This builds `out/rp5-speaker-tune.zip` and needs an ARM64 cross compiler:

```bash
npm ci && tools/package.sh
```

This boots Fedora 45 containers with real PipeWire and WirePlumber, then measures what reaches a fake speaker after
restarts, crashes, output changes and a reboot:

```bash
tests/container/run.sh
```

Pushing a `v*` tag, or publishing a release with one on GitHub, builds and attaches the plugin.

## Credits and license

The speaker curves are by [kokoko3k](https://github.com/kokoko3k/jdsp4rp5.app), with the Pocket 5 curve improved by
tobakutiku. Licensed under [GPL-2.0](LICENSE), like the original. Not affiliated with Retroid, Valve or Armada.

**Also for the RP5:** [RP5 POD](https://github.com/OunissiDhiaEddine/RP5-Power-On-Demand), automatic per-app performance
and fan profiles on Android.
