# RP5 Speaker Tune

**One switch in Game Mode that fixes the Retroid Pocket 5 speakers on [Armada OS](https://armadaos.dev/).**

On Android the community fixes these speakers with
[jdsp4rp5](https://github.com/kokoko3k/jdsp4rp5.app). It changes Android's own audio files, so it cannot run on
Armada. This is a native version for Armada that uses the same measured curves. Turn it on once and it stays on,
in Game Mode and on the desktop, after every reboot.

- **Only the built-in speakers change.** Headphones and HDMI are left alone.
- **No root and no system files touched.** Your volume buttons work as before.
- **About 1.5 ms of added delay**, so it is fine for games.
- **Fails safe.** If the filter ever stops, sound goes straight to the speakers.

> [!IMPORTANT]
> Version 0.1 is tested on the audio software Armada ships, but **not yet on a real console**. The curve was measured
> on Android, which processes sound a little differently, so it may need adjusting on Armada. Start at a low volume,
> and please [report how it sounds](../../issues).

| Console | Curve |
| --- | --- |
| Retroid Pocket 5 | Yes |
| Retroid Pocket Flip 2 | Yes, but the automated tests only cover the Pocket 5 |
| Anything else | No measured curve, so it refuses to turn on |

## Install

**From the desktop (easiest).** Switch to Desktop Mode, open Konsole and run:

```bash
curl -fsSL https://raw.githubusercontent.com/OunissiDhiaEddine/RP5-AOSAF/main/install.sh | bash
```

The speakers are tuned right away. Reboot once and the switch appears in Decky.

**Without leaving Game Mode.** Open Decky's settings, turn on Developer mode, then in the Developer tab choose
*Install Plugin from URL* and enter:

```
https://github.com/OunissiDhiaEddine/RP5-AOSAF/releases/latest/download/rp5-speaker-tune.zip
```

Then open **RP5 Speaker Tune** in the quick access menu and turn on **Tune speakers**.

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

## If something is wrong

Run this in Konsole and put the output in an [issue](../../issues):

```bash
python3 ~/.local/share/rp5-speaker-tune/tune.py status; journalctl --user -u rp5-speaker-tune -n 30
```

If you also use an equalizer from another plugin, turn one of the two off, or both will apply.

## How it works

A systemd user service runs a PipeWire filter-chain. WirePlumber's *smart filter* policy inserts it in front of the
speaker, and only when sound goes there:

```
game -> high-pass 250 Hz -> 9-band correction -> gain + limiter (-0.1 dB) -> speaker
```

- The correction is the community curve fitted with 9 biquads, within 1 dB on the Pocket 5 and 1.5 dB on the Flip 2
  (`tools/fit_eq.py`).
- The high-pass is not in the Android version. It removes bass the speakers cannot play, which would only strain them
  and make the limiter work harder.
- PipeWire has no limiter, so `dsp/limiter.c` adds a small one with 1.5 ms of lookahead.

### Development

```bash
npm ci && tools/package.sh
```

builds `out/rp5-speaker-tune.zip` and needs an ARM64 cross compiler. The next command boots Fedora 45 containers with
real PipeWire and WirePlumber, and measures what reaches a fake speaker:

```bash
tests/container/run.sh
```

Pushing a `v*` tag builds and publishes a release.

## Credits and license

The speaker curves are by [kokoko3k](https://github.com/kokoko3k/jdsp4rp5.app), with the Pocket 5 curve improved by
tobakutiku. Licensed under GPL-2.0, like the original.
