from sim import sweep
sweep([(f"{d} {int(b/1e3)}k",dict(diode=d,bitrate=b)) for d in('1n4007','1n4007_fast','1n5408','1n4148','schottky') for b in(250e3,500e3)],3)
