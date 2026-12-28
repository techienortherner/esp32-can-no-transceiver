#!/bin/bash
# Needs root (creates a vcan interface), can-utils, sim/get_qemu.sh and `pio run -e qemu` first.
# Boots the firmware on a virtual ESP32 (Espressif QEMU, TWAI model) on a private vcan and checks both directions. ~15 s.
cd "$(dirname "$0")/.."; T=${SIMTMP:-$(mktemp -d)}; B=firmware/.pio/build/qemu; IF=vcannox
PY=${PY:-$HOME/.platformio/penv/bin/python}
$PY -m esptool --chip esp32 merge-bin --pad-to-size 4MB -o $T/flash.bin 0x1000 $B/bootloader.bin 0x8000 $B/partitions.bin 0x10000 $B/firmware.bin >$T/merge.log 2>&1 || { cat $T/merge.log; exit 1; }
rm -f $T/uart.log $T/bus.log      # a stale log would look like a booted ESP32
MADE=; ip link show $IF >/dev/null 2>&1 || { ip link add $IF type vcan && ip link set $IF up && MADE=1; }
sim/qemu/bin/qemu-system-xtensa -nographic -machine esp32 -object can-bus,id=cb -object can-host-socketcan,id=ch,if=$IF,canbus=cb \
  -global driver=esp32.twai,property=canbus,value=cb -drive file=$T/flash.bin,if=mtd,format=raw -serial file:$T/uart.log -monitor none </dev/null >$T/qemu.log 2>&1 & Q=$!
candump -L $IF > $T/bus.log & D=$!
for i in $(seq 40); do grep -q 'CAN up' $T/uart.log 2>/dev/null && break; sleep .5; done
sleep 1.2
for k in 0011223344556677 FFFFFFFFFFFFFFFF 0000000000000000 A5; do cansend $IF 18EF80F9#$k; sleep .15; done
cansend $IF 7DF#02010C; sleep 1
kill $Q $D; wait 2>/dev/null; [ $MADE ] && ip link del $IF
echo "--- ESP32 console"; grep -aE 'CAL|CAN up|RX |rror|abort|Guru' $T/uart.log | head -20; echo "--- bus"; cat $T/bus.log; echo "--- qemu"; head -5 $T/qemu.log
ok=1; grep -qa 'CAN up' $T/uart.log || ok=0; grep -qa 'RX 000007DF \[3\] 02 01 0C' $T/uart.log || ok=0
for k in FFEEDDCCBBAA9988 0000000000000000 FFFFFFFFFFFFFFFF 5A; do grep -q "18EFF980#$k$" $T/bus.log || { echo "missing echo $k"; ok=0; }; done
[ $(grep -c 18FFA080 $T/bus.log) -ge 2 ] || { echo "no heartbeat"; ok=0; }
cp $T/bus.log sim/bus.log
[ $ok = 1 ] && echo PASS || { echo FAIL; tail -20 $T/uart.log 2>/dev/null; exit 1; }
