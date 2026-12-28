#!/bin/bash
# Espressif's QEMU (x86-64 Linux), the version these tests were run with. Goes into sim/qemu/.
set -e; cd "$(dirname "$0")"
F=qemu-xtensa-softmmu-esp_develop_9.2.2_20261109-x86_64-linux-gnu.tar.xz
curl -fL -o "$F" "https://github.com/espressif/qemu/releases/download/esp-develop-9.2.2-20261109/$F"
echo "fbc3bffa9fa71192847969a627a584aabe2e86d85bed4902a096ff06c2b8a815  $F" | sha256sum -c
tar xf "$F"; rm "$F"
