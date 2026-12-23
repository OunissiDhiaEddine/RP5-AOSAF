#!/bin/bash
# Builds out/rp5-speaker-tune.zip, the Decky plugin. Needs npm and an ARM64 C compiler.
set -euo pipefail
cd "$(dirname "$0")/.."
name=rp5-speaker-tune
make -B -s -C dsp CC="${CC:-aarch64-linux-gnu-gcc}"
npm run -s check
npm run -s build
rm -rf out
mkdir -p "out/$name/dist"
cp -r plugin.json package.json main.py py_modules bin LICENSE README.md "out/$name/"
cp dist/index.js "out/$name/dist/"
find out -name __pycache__ -prune -exec rm -rf {} +
(cd out && zip -qrX "$name.zip" "$name" && sha256sum "$name.zip" >"$name.zip.sha256")
