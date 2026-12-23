#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Speaker correction for Retroid handhelds on Armada OS.

A systemd user service runs a PipeWire filter-chain which WirePlumber inserts
in front of the built-in speaker, and only there. Nothing needs root, and if
the service stops, sound goes straight to the speaker again.

Usage: tune.py enable | disable | status | loudness <6-15> | uninstall
"""
import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

NAME = "rp5-speaker-tune"
UNIT = f"{NAME}.service"
INPUT_NODE = "rp5_speaker_tune.input"
OUTPUT_NODE = "rp5_speaker_tune.output"
DEFAULT_SINK = "alsa_output.platform-sound.HiFi__Speaker__sink"

LOUDNESS_MIN, LOUDNESS_MAX = 6, 15
LOUDNESS_DEFAULT = 15
CEILING_DB = -0.1
RELEASE_MS = 500
# The speakers make no useful sound below 400 Hz. Removing it spares them the
# excursion and keeps inaudible bass from pulling the limiter down.
HIGHPASS_HZ = 250
HIGHPASS_Q = (0.5412, 1.3066)  # 4th order Butterworth

HERE = Path(__file__).resolve().parent
HOME = Path(pwd.getpwuid(os.getuid()).pw_dir)
DATA = HOME / ".local/share" / NAME
SETTINGS = HOME / ".config" / NAME / "settings.json"
UNIT_FILE = HOME / ".config/systemd/user" / UNIT
RUNTIME = Path(f"/run/user/{os.getuid()}")
CONFIG = RUNTIME / f"{NAME}.conf"
COMPATIBLE = Path("/proc/device-tree/compatible")


class TuneError(Exception):
    pass


def run(*argv, check=True, timeout=20):
    # Decky's bundled libraries must not leak into system programs, and its
    # environment has no session bus.
    env = {
        "HOME": str(HOME),
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "XDG_RUNTIME_DIR": str(RUNTIME),
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={RUNTIME}/bus",
    }
    try:
        result = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as error:
        if check:
            raise TuneError(f"{argv[0]}: {error}") from error
        return subprocess.CompletedProcess(argv, 1, "", str(error))
    if check and result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit {result.returncode}"
        raise TuneError(f"{' '.join(argv[:3])}: {detail}")
    return result


def systemctl(*args, check=True):
    return run("systemctl", "--user", *args, check=check)


def device():
    """(compatible, curve) of this console, or (None, None) if it has no curve."""
    curves = json.loads((HERE / "curves.json").read_text())
    try:
        compatible = COMPATIBLE.read_bytes().decode("ascii", "replace").split("\0")
    except OSError:
        compatible = []
    for entry in compatible:
        if entry in curves:
            return entry, curves[entry]
    return None, None


def clamp_loudness(value):
    try:
        return max(LOUDNESS_MIN, min(LOUDNESS_MAX, round(float(value))))
    except (TypeError, ValueError, OverflowError):
        return LOUDNESS_DEFAULT


def loudness():
    try:
        return clamp_loudness(json.loads(SETTINGS.read_text())["loudness"])
    except (OSError, ValueError, KeyError, TypeError):
        return LOUDNESS_DEFAULT


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    temporary.chmod(0o644)
    os.replace(temporary, path)


def nodes():
    """PipeWire's nodes as {id: properties}, or {} while it is not answering.

    pw-cli rather than pw-dump: pw-dump prints invalid JSON when a node has a
    parameter of a type it does not know, which real hardware can have.
    """
    found, props = {}, {}
    for line in run("pw-cli", "ls", "Node", check=False, timeout=15).stdout.splitlines():
        if header := re.match(r"\s*id (\d+), type ", line):
            props = found.setdefault(int(header[1]), {})
        elif entry := re.match(r'\s*([\w.-]+) = "(.*)"$', line):
            props[entry[1]] = entry[2]
    return found


def speaker_sink(found):
    for props in found.values():
        name = props.get("node.name", "")
        if (props.get("media.class") == "Audio/Sink" and name.startswith("alsa_output.")
                and "Speaker" in name):
            return name
    return None


def build_config(filters, sink, gain, limiter):
    """The filter-chain config. PipeWire reads JSON as is."""
    highpass = [{"type": "bq_highpass", "freq": HIGHPASS_HZ, "gain": 0, "q": q}
                for q in HIGHPASS_Q]
    equalizer = [{"type": "bq_peaking", **band} for band in filters]
    chain = {
        "node.description": "Speaker tune",
        "media.name": "Speaker tune",
        "filter.graph": {
            "nodes": [
                {"type": "builtin", "name": "eq", "label": "param_eq",
                 "config": {"filters": highpass + equalizer}},
                {"type": "ladspa", "name": "limiter", "plugin": str(limiter),
                 "label": "rp5_limiter",
                 "control": {"Gain (dB)": gain, "Ceiling (dB)": CEILING_DB,
                             "Release (ms)": RELEASE_MS}},
            ],
            "links": [
                {"output": "eq:Out 1", "input": "limiter:In L"},
                {"output": "eq:Out 2", "input": "limiter:In R"},
            ],
            "inputs": ["eq:In 1", "eq:In 2"],
            "outputs": ["limiter:Out L", "limiter:Out R"],
        },
        "audio.channels": 2,
        "audio.position": ["FL", "FR"],
        "capture.props": {
            "node.name": INPUT_NODE,
            "media.class": "Audio/Sink",
            "priority.session": 0,
            "filter.smart": True,
            "filter.smart.name": NAME,
            "filter.smart.target": {"node.name": sink},
        },
        "playback.props": {
            "node.name": OUTPUT_NODE,
            "node.passive": True,
            "stream.dont-remix": True,
        },
    }
    modules = [
        {"name": "libpipewire-module-rt", "args": {"nice.level": -11},
         "flags": ["ifexists", "nofail"]},
        {"name": "libpipewire-module-protocol-native"},
        {"name": "libpipewire-module-client-node"},
        {"name": "libpipewire-module-adapter"},
        {"name": "libpipewire-module-filter-chain", "args": chain},
    ]
    config = {
        "context.properties": {"log.level": 2},
        "context.spa-libs": {"audio.convert.*": "audioconvert/libspa-audioconvert",
                             "support.*": "support/libspa-support"},
        "context.modules": modules,
    }
    return json.dumps(config, indent=2) + "\n"


def render():
    """Before each service start: find the speaker, write the config."""
    _, curve = device()
    if curve is None:
        raise TuneError("this console has no speaker curve")
    sink = None
    deadline = time.monotonic() + 10
    while sink is None and time.monotonic() < deadline:
        sink = speaker_sink(nodes())
        if sink is None:
            time.sleep(1)
    # Docked at boot there is no speaker yet; the filter waits for this name.
    write(CONFIG, build_config(curve["filters"], sink or DEFAULT_SINK, loudness(),
                               DATA / "limiter.so"))


UNIT_TEXT = f"""[Unit]
Description=Speaker tune for Retroid handhelds
After=pipewire.service wireplumber.service
BindsTo=pipewire.service
StartLimitIntervalSec=0

[Service]
ExecStartPre=/usr/bin/python3 -I %h/.local/share/{NAME}/tune.py render
ExecStart=/usr/bin/pipewire -c %t/{NAME}.conf
Restart=always
RestartSec=3
Slice=session.slice

[Install]
WantedBy=pipewire.service
"""


def install_files():
    """Copy what the service needs, so it outlives plugin and OS updates.

    Returns whether anything changed.
    """
    limiter = next((path for path in (HERE / "limiter.so", HERE.parent.parent / "bin/limiter.so")
                    if path.is_file()), None)
    if limiter is None:
        raise TuneError("limiter.so is missing; install from a release zip")
    changed = False
    for source, target in ((HERE / "tune.py", DATA / "tune.py"),
                           (HERE / "curves.json", DATA / "curves.json"),
                           (limiter, DATA / "limiter.so")):
        if target.is_file() and target.read_bytes() == source.read_bytes():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        # Replaced, not rewritten: the running service has limiter.so mapped.
        temporary = target.with_name(target.name + ".tmp")
        shutil.copyfile(source, temporary)
        temporary.chmod(0o644)
        os.replace(temporary, target)
        changed = True
    if not UNIT_FILE.is_file() or UNIT_FILE.read_text() != UNIT_TEXT:
        write(UNIT_FILE, UNIT_TEXT)
        changed = True
    return changed


def is_enabled():
    return systemctl("is-enabled", UNIT, check=False).stdout.strip() == "enabled"


def is_loaded(found):
    return any(props.get("node.name") == INPUT_NODE for props in found.values())


def is_routed(speaker):
    """Whether the filter currently feeds the speaker."""
    port = ""
    for line in run("pw-link", "-l", check=False, timeout=15).stdout.splitlines():
        if not line.startswith(" "):
            port = line
        elif port.startswith(f"{speaker}:") and f"|<- {OUTPUT_NODE}:" in line:
            return True
    return False


def status():
    _, curve = device()
    found = nodes() if curve else {}
    speaker = speaker_sink(found)
    return {
        "supported": curve is not None,
        "device": curve["name"] if curve else None,
        "enabled": bool(curve) and is_enabled(),
        "running": is_loaded(found),
        "routed": bool(speaker) and is_routed(speaker),
        "speaker": speaker,
        "loudness": loudness(),
        "loudness_min": LOUDNESS_MIN,
        "loudness_max": LOUDNESS_MAX,
    }


def start():
    systemctl("daemon-reload")
    systemctl("enable", UNIT)
    # --no-block: finding the speaker can outlast a short command timeout.
    systemctl("restart", "--no-block", UNIT)
    # Judged by the service staying up, not by its node being listed: a tuning
    # that works must not be turned off because the check itself failed.
    steady_since = None
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        time.sleep(0.5)
        state = systemctl("show", "-P", "ActiveState", UNIT, check=False).stdout.strip()
        if state != "active":
            steady_since = None
            continue
        steady_since = steady_since or time.monotonic()
        if time.monotonic() - steady_since >= 2:
            return
    log = run("journalctl", "--user", "-u", UNIT, "-n", "5", "-o", "cat", check=False).stdout
    disable()
    raise TuneError(f"the filter did not start, so it was turned off again. {log.strip()}")


def enable():
    if device()[1] is None:
        raise TuneError("this console is not supported: only Retroid Pocket 5 and Flip 2 "
                        "have a measured speaker curve")
    install_files()
    start()


def disable():
    if UNIT_FILE.exists():
        systemctl("disable", "--now", UNIT)
    CONFIG.unlink(missing_ok=True)


def refresh():
    """After a plugin update: move a tuning that is on to the new files."""
    if device()[1] is not None and is_enabled() and install_files():
        start()


def set_loudness(value):
    write(SETTINGS, json.dumps({"loudness": clamp_loudness(value)}) + "\n")
    if is_enabled():
        start()


def uninstall():
    disable()
    UNIT_FILE.unlink(missing_ok=True)
    systemctl("daemon-reload", check=False)
    shutil.rmtree(DATA, ignore_errors=True)
    shutil.rmtree(SETTINGS.parent, ignore_errors=True)


def main(argv):
    commands = {"enable": enable, "disable": disable, "uninstall": uninstall, "render": render,
                "status": lambda: print(json.dumps(status(), indent=2))}
    try:
        if len(argv) == 2 and argv[0] == "loudness":
            set_loudness(float(argv[1]))
        elif len(argv) == 1 and argv[0] in commands:
            commands[argv[0]]()
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except (TuneError, OSError, ValueError) as error:
        print(f"{NAME}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
