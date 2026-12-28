#!/usr/bin/env python3
"""Pass/fail check: cases that must work, and broken ones that must not."""
import sys
from sim import sweep
F = lambda **k: dict(design='floating', **k)
good = [('250k', F(bitrate=250e3)), ('1M', F(bitrate=1e6)), ('1N4148', F(diode='1n4148')), ('weak node, 30R pin, 3.0 V, 1M, ground noise',
        F(node='weak', ron=30., vdd=3.0, bitrate=1e6, noise=2., nfreq=1e6, ciso=2e-10, vth=1.6))]
bad = [('must fail: shared ground, no tricks', dict(design='naive')), ('must fail: no calibration', F(cal=False, vdac=0.0)),
       ('must fail: 1k in TX path', F(rs=1000.)), ('must fail: 4.7 nF leakage + noise', F(ciso=4.7e-9, noise=2., nfreq=1e6))]
r = sweep(good + bad, 2)
ok = all(x[1]['ok'] for x in r[:len(good)]) and not any(x[1]['ok'] or 'SIM ERROR' in x[1]['why'] for x in r[len(good):])
print('PASS' if ok else 'FAIL'); sys.exit(not ok)
