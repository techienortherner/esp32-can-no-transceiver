#!/usr/bin/env python3
"""Frames the virtual ESP32 really sent/received (bus.log -> bits -> the ngspice circuit -> decoded at both ends, 250k."""
import re,sys
from sim import sweep
fr=[(int(i,16),list(bytes.fromhex(d)),int(len(i)>3)) for i,d in re.findall(r' ([0-9A-F]+)#([0-9A-F]*)',open(sys.argv[1]).read())]
esp=[f for f in fr if f[0] in(0x18FFA080,0x18EFF980)]; oth=[f for f in fr if f[0]==0x18EF80F9]
assert esp and len(oth)==4, 'bus.log incomplete'
hb=[f for f in esp if f[0]==0x18FFA080][:1]; ec=[f for f in esp if f[0]==0x18EFF980]
r=sweep([(f"ESP {e[0]:08X}#{bytes(e[1]).hex()[:16]}",dict(bitrate=250e3,fesp=e,foth=o)) for e,o in zip(hb+ec,[oth[0]]+oth)],2)
sys.exit(0 if len(r)==5 and all(x[1]['ok'] for x in r) else 1)
