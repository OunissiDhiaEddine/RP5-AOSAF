#!/usr/bin/env python3
"""Fit the community GraphicEQ curves with biquads, which add no latency.

Writes py_modules/speaker_tune/curves.json. Needs numpy and scipy; only
developers changing a curve run this.
"""
import json
from pathlib import Path

import numpy as np
from scipy.optimize import least_squares

RATE = 48000
OUT = Path(__file__).resolve().parent.parent / "py_modules/speaker_tune/curves.json"
# From https://github.com/kokoko3k/jdsp4rp5.app (GPL-2.0), measured with a
# calibrated microphone while holding the console.
SOURCES = {
    "retroidpocket,rp5": ("Retroid Pocket 5", 9,
        "480 0; 600 -5; 700 -16; 1000 -18; 1200 -10; 1670 -10; 2160 -18; 2800 -18; "
        "3800 -28; 5000 -7; 7000 0"),
    "retroidpocket,rpflip2": ("Retroid Pocket Flip 2", 9,
        "347 0; 450 -4.5; 500 -8; 600 -4.5; 1015 -17.5; 1500 -13; 2300 -8; 4000 -8.5; "
        "6000 -13.5; 7000 -16.5; 8500 -22.5; 11000 -12; 12000 -4; 16000 0"),
}


def parse(text):
    return np.array([[float(x) for x in pair.split()] for pair in text.split(";")]).T


def response(params, freqs):
    """dB response of peaking biquads [log2 f, gain, log2 q]..., PipeWire's formula."""
    z = np.exp(-2j * np.pi * freqs / RATE)
    total = np.zeros(len(freqs))
    for lf, gain, lq in params.reshape(-1, 3):
        w = 2 * np.pi * 2**lf / RATE
        a, alpha = 10 ** (gain / 40), np.sin(w) / (2 * 2**lq)
        num = (1 + alpha * a) - 2 * np.cos(w) * z + (1 - alpha * a) * z**2
        den = (1 + alpha / a) - 2 * np.cos(w) * z + (1 - alpha / a) * z**2
        total += 20 * np.log10(np.abs(num / den))
    return total


def fit(points, count):
    freqs = np.geomspace(200, 18000, 500)
    target = np.interp(np.log2(freqs), np.log2(points[0]), points[1])
    rng = np.random.default_rng(5)
    best = None
    low = np.tile([np.log2(250), -30, np.log2(0.4)], count)
    high = np.tile([np.log2(16000), 12, np.log2(8)], count)
    for _ in range(24):
        centres = np.sort(rng.uniform(np.log2(400), np.log2(13000), count))
        start = np.column_stack([centres, np.full(count, -6.0), rng.uniform(0, 1.5, count)])
        result = least_squares(lambda p: response(p, freqs) - target, start.ravel(),
                               bounds=(low, high), max_nfev=150)
        if best is None or result.cost < best.cost:
            best = result
    error = response(best.x, freqs) - target
    return best.x.reshape(-1, 3), np.sqrt(np.mean(error**2)), np.abs(error).max()


curves = {}
for compatible, (name, count, text) in SOURCES.items():
    points = parse(text)
    params, rms, worst = fit(points, count)
    print(f"{name}: rms error {rms:.2f} dB, worst {worst:.2f} dB")
    curves[compatible] = {
        "name": name,
        "source": text,
        "filters": [{"freq": round(2**f, 1), "gain": round(g, 2), "q": round(2**q, 3)}
                    for f, g, q in sorted(params.tolist())],
    }
OUT.write_text(json.dumps(curves, indent=2) + "\n")
