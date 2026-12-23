#!/bin/bash
# Installs RP5 Speaker Tune and turns it on. Run as your normal user, not root.
set -euo pipefail

main() {
    local name=rp5-speaker-tune plugins="$HOME/homebrew/plugins"
    local url=${RP5_SPEAKER_TUNE_URL:-https://github.com/OunissiDhiaEddine/RP5-AOSAF/releases/latest/download}
    die() { echo "error: $*" >&2; exit 1; }

    [[ $EUID -ne 0 ]] || die "run this without sudo"
    tr '\0' '\n' </proc/device-tree/compatible 2>/dev/null |
        grep -qxE 'retroidpocket,(rp5|rpflip2)' || die "this is not a Retroid Pocket 5 or Flip 2 running Linux"

    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    cd "$work"
    echo "Downloading..."
    curl -fsSL --retry 3 -O "$url/$name.zip" -O "$url/$name.zip.sha256"
    sha256sum --quiet -c "$name.zip.sha256" || die "the download is damaged, try again"
    unzip -q "$name.zip"

    echo "Turning the speaker tuning on..."
    python3 "$name/py_modules/speaker_tune/tune.py" enable
    status=$(python3 "$name/py_modules/speaker_tune/tune.py" status)
    if [[ $status != *'"routed": true'* ]]; then
        echo "It is on, but not connected to the speakers. Please report this:"
        echo "$status"
    fi

    if [[ -w $plugins ]]; then
        rm -rf "${plugins:?}/$name"
        cp -r "$name" "$plugins/$name"
        echo "Done, the speakers are tuned from now on. Reboot once to see the switch in Decky."
    else
        echo "Done, the speakers are tuned from now on."
        echo "Decky's plugin folder was not writable, so there is no switch in Game Mode."
    fi
}

main
