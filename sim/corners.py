import sys,time; from sim import sweep
T=time.time()
F=lambda **k:dict(design='floating',**k); L=lambda **k:dict(design='lifted',npins=2,rs=10.,delta=0.5,**k)
A=[('250k',F(bitrate=250e3)),('1M',F(bitrate=1e6)),
 ('other node weak (1.5 V)',F(node='weak')),('other node strong (3 V)',F(node='strong')),
 ('pin threshold 1.0 V',F(vth=1.0)),('pin threshold 1.85 V',F(vth=1.85)),
 ('weak GPIO 30R, 3.0 V supply',F(ron=30.,vdd=3.0)),('strong GPIO 12R, 3.5 V supply',F(ron=12.,vdd=3.5)),
 ('1N4148 instead of Schottky',F(diode='1n4148')),
 ('ground offset +5 V',F(goff=5.)),('ground noise 4 Vpp 100 kHz',F(noise=2.)),('ground noise 4 Vpp 1 MHz',F(noise=2.,nfreq=1e6)),
 ('isolation 1 nF',F(ciso=1e-9)),('isolation 1 nF + 4 Vpp 1 MHz',F(ciso=1e-9,noise=2.,nfreq=1e6)),
 ('isolation 4.7 nF + 4 Vpp 1 MHz',F(ciso=4.7e-9,noise=2.,nfreq=1e6)),
 ('ESP truly grounded to vehicle (10 uF)',F(ciso=1e-5)),
 ('WORST: weak node+GPIO+3.0V, 1M, noise',F(node='weak',ron=30.,vdd=3.0,bitrate=1e6,noise=2.,nfreq=1e6,ciso=2e-10,vth=1.85))]
B=[('grounded+lift diode, typ',L()),('  250k',L(bitrate=250e3)),('  other node weak',L(node='weak')),
 ('  ground noise 0.4 Vpp',L(noise=0.2)),('  ground noise 1 Vpp',L(noise=0.5)),('  1M',L(bitrate=1e6))]
N=[('MUST FAIL: no calibration, DAC=0',F(cal=False,vdac=0.0)),('MUST FAIL: trip set at 2.5 V',F(delta=2.5)),
 ('MUST FAIL: 1k in TX path',F(rs=1000.)),('MUST FAIL: clock 4% off',F(clk=1.04))]
r=sweep({'A':A,'B':B,'N':N}[sys.argv[1]],int(sys.argv[2])); print(f"{sum(x[1]['ok'] for x in r)}/{len(r)} pass  {time.time()-T:.0f}s")
