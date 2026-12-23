#!/bin/bash
# Runs check.py in booted containers, one per scenario, in parallel.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
image=${IMAGE:-rp5-speaker-tune-test}
work=$(mktemp -d)
scenarios=(first second reboot)

cleanup() {
    for s in "${scenarios[@]}"; do docker rm -f "$image-$s" >/dev/null 2>&1 || true; done
    rm -rf "$work"
}
trap cleanup EXIT

[[ -n ${IMAGE:-} ]] || docker build -q -t "$image" "$here" >/dev/null
make -s -C "$root/dsp" OUT="$work/limiter.so"

as_user() {
    local name=$1
    shift
    docker exec -u armada -w /home/armada -e XDG_RUNTIME_DIR=/run/user/1000 \
        -e DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "$name" "$@"
}

wait_ready() {
    for _ in $(seq 30); do
        if as_user "$1" wpctl status 2>/dev/null | grep -q Speaker; then return; fi
        sleep 1
    done
    echo "PipeWire did not start in $1" >&2
    return 1
}

scenario() {
    local name="$image-$1" tune=/plugin/py_modules/speaker_tune/tune.py
    docker run -d --name "$name" --privileged --cgroupns=private -e container=docker \
        --tmpfs /run --tmpfs /tmp "$image" >/dev/null
    docker exec "$name" mkdir -p /plugin/bin
    docker cp -q "$root/py_modules" "$name:/plugin/"
    docker cp -q "$work/limiter.so" "$name:/plugin/bin/limiter.so"
    docker cp -q "$here/check.py" "$name:/check.py"
    docker exec "$name" bash -c "printf 'retroidpocket,rp5\0qcom,sm8250\0' >/etc/compat
        sed -i 's#/proc/device-tree/compatible#/etc/compat#' $tune
        chmod -R a+rX /plugin
        mkdir -p /opt/pw-utils
        mv /usr/bin/pw-* /opt/pw-utils/"
    wait_ready "$name"
    [[ $1 == first ]] || as_user "$name" python3 "$tune" enable
    if [[ $1 == reboot ]]; then
        docker restart "$name" >/dev/null
        wait_ready "$name"
    fi
    as_user "$name" timeout 120 python3 -B /check.py "$1"
}

pids=()
for s in "${scenarios[@]}"; do
    scenario "$s" >"$work/$s.log" 2>&1 &
    pids+=($!)
done
failed=0
for i in "${!scenarios[@]}"; do
    wait "${pids[$i]}" || failed=1
    sed "s/^/[${scenarios[$i]}] /" "$work/${scenarios[$i]}.log"
done
exit $failed
