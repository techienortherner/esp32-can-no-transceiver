#!/usr/bin/env python3
"""Restart the board and print what it says: console.py [port] [seconds]. Needs pyserial."""
import sys, time, serial
port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 8
s = serial.Serial(); s.port = port; s.baudrate = 115200; s.timeout = .3; s.dtr = s.rts = False; s.open()
s.rts = True; time.sleep(.1); s.rts = False                      # reset through the EN pin
end, buf = time.time() + secs, b''
while time.time() < end:
    buf += s.read(4096)
    *lines, buf = buf.split(b'\n')
    for l in lines:
        l = l.decode('ascii', 'replace').strip()
        if l and not l.startswith(('I (', 'load:', 'ho ', 'clk', 'mode:', 'entry', 'config', 'ets ')): print(l, flush=True)
