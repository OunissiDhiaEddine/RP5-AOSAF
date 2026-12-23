"""End-to-end checks against real PipeWire and WirePlumber, inside the container.

Plays noise the way a game would, with no target, and records what reaches the
fake speaker and headphone sinks.
"""
import json
import os
import re
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, "/plugin/py_modules")
from speaker_tune import tune  # noqa: E402

# run.sh moves the pw-* tools here: not every Armada image has them, so tune.py
# must do without, while these checks need them.
os.environ["PATH"] += ":/opt/pw-utils"

RATE = 48000
SPEAKER = "alsa_output.platform-sound.HiFi__Speaker__sink"
HEADPHONES = "alsa_output.platform-sound.HiFi__Headphones__sink"
FAILED = []


def check(name, ok, detail=""):
    print(f"{'ok  ' if ok else 'FAIL'} {name} {detail}", flush=True)
    if not ok:
        FAILED.append(name)


def noise(level_db, seconds=3):
    x = np.random.default_rng(1).standard_normal((int(RATE * seconds), 2)).astype("f4")
    return x / np.abs(x).max() * 10 ** (level_db / 20)


def play(signal, record_from):
    signal.astype("<f4").tofile("/tmp/in.raw")
    raw = ["--raw", "--format", "f32", "--rate", str(RATE), "--channels", "2"]
    # Linked by hand: WirePlumber would send a recorder of the speaker to the
    # filter's input, which is the untuned sound.
    recorder = subprocess.Popen(["pw-record", *raw, "--target", "0",
                                 "-P", '{ "node.name": "check-recorder" }', "/tmp/out.raw"])
    time.sleep(0.5)
    for side in ("FL", "FR"):
        subprocess.run(["pw-link", f"{record_from}:monitor_{side}", f"check-recorder:input_{side}"],
                       check=True)
    time.sleep(0.3)
    subprocess.run(["pw-play", *raw, "/tmp/in.raw"], check=True, timeout=30)
    time.sleep(0.4)
    recorder.terminate()
    recorder.wait()
    return np.fromfile("/tmp/out.raw", "<f4").reshape(-1, 2)


def response(signal, out, channel=0):
    """(freqs, dB) of the path from signal to out."""
    x, y = signal[:, channel], out[:, channel]
    size = 1 << int(np.ceil(np.log2(len(x) + len(y))))
    lag = int(np.argmax(np.abs(np.fft.irfft(np.fft.rfft(y, size) * np.conj(np.fft.rfft(x, size))))))
    y = y[lag:lag + len(x)]
    x = x[:len(y)]
    n, window = 8192, np.hanning(8192)
    cross = power = 0
    for i in range(0, len(x) - n, n // 2):
        a, b = np.fft.rfft(x[i:i + n] * window), np.fft.rfft(y[i:i + n] * window)
        cross, power = cross + b * np.conj(a), power + np.abs(a) ** 2
    return np.fft.rfftfreq(n, 1 / RATE), 20 * np.log10(np.abs(cross / power) + 1e-9)


def expected(freqs, loudness):
    points = np.array([[float(v) for v in p.split()] for p in tune.device()[1]["source"].split(";")]).T
    eq = np.interp(np.log2(freqs), np.log2(points[0]), points[1])
    highpass = -10 * np.log10(1 + (tune.HIGHPASS_HZ / freqs) ** 8)
    return eq + highpass + loudness


def settle():
    for _ in range(20):
        if tune.speaker_sink(tune.graph()):
            break
        time.sleep(0.5)
    time.sleep(1)


def tuned(name, loudness):
    signal = noise(-40)
    out = play(signal, SPEAKER)
    for channel in (0, 1):
        freqs, db = response(signal, out, channel)
        band = (freqs > 200) & (freqs < 16000)
        error = np.abs(db[band] - expected(freqs[band], loudness))
        check(f"{name}, channel {channel}", error.max() < 1.8 and np.sqrt(np.mean(error**2)) < 0.5,
              f"worst {error.max():.2f} dB, rms {np.sqrt(np.mean(error**2)):.2f} dB")


def flat(name, sink):
    signal = noise(-20)
    freqs, db = response(signal, play(signal, sink))
    band = (freqs > 100) & (freqs < 16000)
    check(name, np.abs(db[band]).max() < 0.2, f"worst {np.abs(db[band]).max():.2f} dB")


def node_id(name):
    return int(re.search(rf"(\d+)\. {re.escape(name)}\s", tune.graph())[1])


def first_run():
    flat("stock sound is untouched before enabling", SPEAKER)
    tune.enable()
    status = tune.status()
    check("reports on", status["enabled"] and status["running"] and status["routed"], json.dumps(status))
    tuned("curve reaches the speaker", tune.LOUDNESS_DEFAULT)
    out = play(noise(0), SPEAKER)
    peak = 20 * np.log10(np.abs(out).max())
    check("full-scale noise stays under the ceiling", peak <= tune.CEILING_DB + 0.01, f"{peak:.2f} dBFS")
    tune.set_loudness(6)
    tuned("loudness 6", 6)
    tune.set_loudness(tune.LOUDNESS_DEFAULT)

    subprocess.run(["wpctl", "set-default", str(node_id(HEADPHONES))], check=True)
    time.sleep(1)
    flat("headphones are not tuned", HEADPHONES)
    subprocess.run(["wpctl", "set-default", str(node_id(SPEAKER))], check=True)
    time.sleep(1)
    tuned("back on the speaker", tune.LOUDNESS_DEFAULT)


def second_run():
    subprocess.run(["systemctl", "--user", "restart", "pipewire", "wireplumber"], check=True)
    settle()
    time.sleep(3)
    tuned("after PipeWire restarts", tune.LOUDNESS_DEFAULT)

    # Docking switches the card profile, which removes the speaker.
    subprocess.run(["pw-cli", "destroy", str(node_id(SPEAKER))], check=True, stdout=subprocess.DEVNULL)
    time.sleep(1)
    flat("without a speaker, sound plays untouched elsewhere", HEADPHONES)
    subprocess.run(["systemctl", "--user", "restart", "pipewire", "wireplumber"], check=True)
    settle()
    time.sleep(3)

    pid = subprocess.run(["systemctl", "--user", "show", "-P", "MainPID", tune.UNIT],
                         capture_output=True, text=True, check=True).stdout.strip()
    subprocess.run(["kill", "-9", pid], check=True)
    time.sleep(5)
    tuned("after the filter is killed", tune.LOUDNESS_DEFAULT)
    tune.disable()
    flat("stock sound returns after disabling", SPEAKER)


def after_reboot():
    settle()
    time.sleep(2)
    check("still on after a reboot", tune.status()["enabled"])
    tuned("curve after a reboot", tune.LOUDNESS_DEFAULT)


{"first": first_run, "second": second_run, "reboot": after_reboot}[sys.argv[1]]()
sys.exit(bool(FAILED))
