#!/usr/bin/env python3
"""Transceiver-less CAN front ends in ngspice, against a standard ISO 11898-2 node.
  naive    : ESP ground = vehicle ground, TX = 2 GPIOs + 2 diodes, RX = CANL
  lifted   : same, but one silicon diode in the ESP's ground lead raises it ~0.8 V
  floating : isolated/battery ESP, its GND tied to CANL. TX = 1 GPIO + 1 diode, RX = CANH
RX pin threshold trimmed by the ESP's own DAC pin (calibrated on a recessive bus, 8-bit)."""
import subprocess,bisect,os,sys,json,itertools,tempfile
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
sys.path.insert(0,os.path.dirname(__file__)); import canbits as C
TMP=os.environ.get('SIMTMP') or tempfile.mkdtemp()
DI={'schottky':'D(IS=2e-7 N=1.02 RS=2 CJO=12p TT=0)',# rectifiers: TT is the published-model order of magnitude (us of stored charge); real parts vary a lot
 '1n4007':'D(IS=7e-9 N=1.8 RS=0.04 CJO=26p TT=4.3u)','1n5408':'D(IS=2e-8 N=1.8 RS=0.02 CJO=50p TT=5u)','1n4007_fast':'D(IS=7e-9 N=1.8 RS=0.04 CJO=26p TT=1u)',
 '1n4148':'D(IS=2.52n N=1.75 RS=0.57 CJO=4p TT=4n)'}
NODE={'typ':(4.3,24,0.7,24),'weak':(4.3,42,0.7,42),'strong':(4.3,6,0.7,6)}   # ->2.0 / 1.5 / 3.0 V into 60R
BASE=dict(design='floating',bitrate=500e3,diode='schottky',node='typ',ron=17.,npins=1,rs=15.,vcm=2.5,rterm=60.,split=True,
  goff=0.,noise=0.,nfreq=100e3,ciso=50e-12,riso=20e6,vth=1.5,vdd=3.3,wifi=True,cal=True,delta=0.7,ra=4700.,rb=3300.,nodes=4,clk=1.002,rxdrop=None)
F_ESP=(0x18FEF1F9,[1,2,3,4,5,6,7,8],1); F_OTH=(0x18FEEE00,[0xFF,0,0xFF,0,0x55,0xAA,0,0],1)
def slots(esp=F_ESP,oth=F_OTH):
    """-> list of (esp_bits, oth_bits, bus_bits, frame, whoTX)"""
    I=[1]*11; out=[]
    e=C.encode(*esp); o=C.encode(*oth)
    out.append((e+[1]+I,[1]*len(e)+[0]+I,esp,'esp'))
    out.append(([1]*len(o)+[0]+I,o+[1]+I,oth,'oth'))
    for a,b in((esp,oth),(oth,esp)):            # arbitration: ESP sends a, other sends b, together
        x=C.encode(*a);y=C.encode(*b); k=next(i for i in range(len(x)) if x[i]!=y[i])
        if x[k]==0: out.append((x+[1]+I,y[:k+1]+[1]*(len(x)-k-1)+[0]+I,a,'arb-esp'))
        else:       out.append((x[:k+1]+[1]*(len(y)-k-1)+[0]+I,y+[1]+I,b,'arb-oth'))
    return out
def pwl(bits,bt,t0,delays,edge=30e-9):
    """1 while dominant"""
    pts=[(0,0),(t0/2,0)];prev=1      # two points: ngspice misreads a one-point PWL
    for i,b in enumerate(bits):
        if b!=prev:
            t=t0+i*bt+delays[i]; pts+= [(t,1-prev),(t+edge,1-b)]; prev=b
    return ' '.join(f'{t:.10g} {v}' for t,v in pts)
def deck(p,espb,othb,delE,delO,t0,tend,bt,vdac):
    d=p['design']; n=p['npins']; ron=p['ron']/n; L=[f"* {d}"]
    sw=lambda s:f"PWL({pwl(s,bt,t0,delE if s is espb else delO)})"
    L+=[f"Ve edom 0 {sw(espb)}",f"Vo odom 0 {sw(othb)}"]
    a,ra,b,rb=NODE[p['node']]
    # standard node + the bus: 4-section 20 m cable, 120R at each end, other nodes' 30k/CM bias
    L+=[f"Vh oh 0 {a}",f"Vl ol 0 {b}",f"S1 oh oh1 odom 0 SW",f"R1 oh1 h4 {ra}",f"S2 l4 ol1 odom 0 SW",f"R2 ol1 ol {rb}",".model SW SW(VT=0.5 VH=0.01 RON=0.1 ROFF=100MEG)"]
    for i in range(4): L+=[f"Lh{i} h{i} h{i+1} 1.25u",f"Ll{i} l{i} l{i+1} 1.25u",f"Kc{i} Lh{i} Ll{i} 0.4",f"Cd{i} h{i+1} l{i+1} 170p",f"Ch{i} h{i+1} 0 60p",f"Cl{i} l{i+1} 0 60p"]
    L+=[f"Vcm cm 0 {p['vcm']}",f"Rch h2 cm {15e3/p['nodes']}",f"Rcl l2 cm {15e3/p['nodes']}"]
    for e in (0,4):
        r=p['rterm']           # 60 = nominal half terminator
        if p['split']: L+=[f"Rt{e}a h{e} s{e} {r}",f"Rt{e}b s{e} l{e} {r}",f"Ct{e} s{e} 0 4.7n"]
        else: L+=[f"Rt{e} h{e} l{e} {2*r}"]
    L+=[f".model DX {DI[p['diode']]}",".model DE D(IS=1e-14 N=1 RS=5 CJO=1p)",".model DP D(IS=7e-9 N=1.8 RS=0.04 CJO=15p)"]
    # vehicle ground at the ESP: DC shift + ripple versus the other node
    L+=[f"Vg vg 0 SIN({p['goff']} {p['noise']} {p['nfreq']})"]
    if d=='floating': L+=[f"Rgnd g l0 0.05",f"Ciso g vg {p['ciso']}",f"Riso g vg {p['riso']}"]
    elif d=='lifted': L+=["Dlift g vg DP","Clift g vg 470u IC=0.75",("Iload vdd0 g PULSE(0.08 0.24 60u 1u 1u 150u 400u)" if p['wifi'] else "Iload vdd0 g 0.08"),f"Vsup vdd0 vg 5"]  # load returns through the diode
    else: L+=["Rgnd g vg 0.05"]
    L+=[f"Vdd vdd g {p['vdd']}"]
    # TX high side: GPIO(high = dominant) -> R -> diode -> CANH
    L+=[f"Btp tp0 g V={p['vdd']}*V(edom)",f"Rtp tp0 tp {ron}",f"Rs1 tp tpd {p['rs']/n}",f"Dt1 tpd h0 DX area={n}","De1 tp vdd DE","De2 g tp DE"]
    if d!='floating': L+=[f"Btn tn0 g V={p['vdd']}*(1-V(edom))",f"Rtn tn0 tn {ron}",f"Rs2 tn tnd {p['rs']/n}",f"Dt2 l0 tnd DX area={n}","De3 tn vdd DE","De4 g tn DE"]
    src='h0' if d=='floating' else 'l0'
    L+=[f"Ra {src} rx {p['ra']}",f"Rb rx dac {p['rb']}",f"Vdac dac g {vdac}","Crx rx g 8p","De5 rx vdd DE","De6 g rx DE"]
    return L
def run_op(p,vdac):
    I=[1]; L=deck(p,I,I,[0],[0],1e-6,2e-6,1e-6,vdac)
    if p['design']=='lifted': L=[x for x in L if not x.startswith(('Clift',))]
    L=[x.replace(f"SIN({p['goff']} {p['noise']} {p['nfreq']})",f"{p['goff']}") for x in L]
    return spice(L,".op",["v(rx,g)","v(h0,l0)","v(g)"],op=True)
def spice(L,an,vecs,op=False):
    f=os.path.join(TMP,f"d{os.getpid()}"); 
    body='\n'.join(L)+f"\n.options reltol=1e-3 abstol=1e-9 method=gear\n.control\nset wr_singlescale\nset numdgt=8\n{an[1:]}\nwrdata {f}.out {' '.join(vecs)}\n.endc\n.end\n"
    open(f+'.cir','w').write(body)
    r=subprocess.run(['ngspice','-b',f+'.cir'],capture_output=True,text=True)
    if 'aborted' in r.stdout+r.stderr or 'singular' in r.stderr or not os.path.exists(f+'.out'): raise RuntimeError(r.stderr[-800:]+r.stdout[-300:])
    a=np.loadtxt(f+'.out',ndmin=2); os.remove(f+'.out'); return a[0,1:] if op else a
def calibrate(p):
    """What the firmware does: find the DAC code where the pin flips on a recessive bus, then step off by delta volts of bus."""
    lsb=p['vdd']/256; r0=run_op(p,0.0)[0]; r1=run_op(p,p['vdd']*0.9)[0]; assert abs(run_op(p,0.0)[1])<0.05,'idle bus is not recessive'; k=(r1-r0)/(p['vdd']*0.9)
    flip=(p['vth']-r0)/k
    if not 0<flip<p['vdd']: return None,'threshold outside DAC reach'
    step=p['delta']*p['rb']/p['ra']*(1 if p['design']!='floating' else -1)
    v=round((round(flip/lsb)*lsb+step)/lsb)*lsb
    return (v,None) if 0<=v<p['vdd'] else (min(max(v,0),p['vdd']),'DAC clipped')
def simulate(**kw):
    p={**BASE,**kw}; bt=1/p['bitrate']; t0=20e-6
    E=[];O=[];dE=[];dO=[];S=[]
    for e,o,fr,who in slots(p.get('fesp',F_ESP),p.get('foth',F_OTH)):
        S.append((len(E),len(e),fr,who)); E+=e;O+=o
        dE+=[150e-9 if who in('oth','arb-oth') else 0]*len(e); dO+=[150e-9 if who in('esp','arb-esp') else 0]*len(e)  # receivers answer late
    tend=t0+len(E)*bt+5e-6
    if p['cal']: vd,note=calibrate(p)
    else: vd,note=p['vdac'],None
    R=dict(design=p['design'],vdac=vd,note=note,ok=False,why='')
    if vd is None: R['why']=note; return R
    vec=["v(h0,l0)","v(h4,l4)","v(rx,g)","v(tp,g)","v(tp0,tp)","v(h0)","v(l0)","v(g)"]+(["v(tn,tn0)"] if p['design']!='floating' else [])
    a=spice(deck(p,E,O,dE,dO,t0,tend,bt,vd),f".tran 20n {tend} 0 {min(50e-9,bt/40)}"+(" uic" if 0 else ""),vec)
    t=a[:,0]; g=lambda i:np.interp(ts,t,a[:,i])
    ts=t0+(np.arange(len(E))+0.8)*bt; bus=np.minimum(E,O)
    vo,vr=g(2),g(3); dom=bus==0
    inv=p['design']=='floating'                       # floating: dominant drives the pin HIGH
    m=np.where(dom,1,-1)*(vr-p['vth'])*(1 if inv else -1)
    R['rx_margin']=float(m.min()); eo=(np.array(E)==0)&(np.array(O)==1)
    R['tx_vdiff']=float(vo[eo].min()); R['rec_vdiff']=float(np.abs(vo[~dom]).max())
    w=np.diff(a[:,0],append=a[-1,0])>=1e-9            # ngspice leaves zero-width garbage points at breakpoints
    R['ipin_mA']=max(float(1e3*np.abs(a[w,c]).max()/p['ron']) for c in((5,) if inv else (5,9)))
    R['cm_after_tx']=float(((g(6)+g(7))/2)[~dom].min())
    R['pin_min']=float(min(a[:,3].min(),a[:,4].min())); R['pin_max']=float(max(a[:,3].max(),a[:,4].max()))
    # full decode at both ends, sampling in time quanta with resync
    def lv(col,th,s):                                 # threshold once -> edge list -> bisect
        x=((a[:,col]>th)!=s).astype(int); k=np.flatnonzero(np.diff(x))+1; e=t[k].tolist(); v=[int(x[0])]+x[k].tolist()
        return lambda q:v[bisect.bisect_right(e,q)]
    got_e=C.decode_stream(lv(3,p['vth'],inv),5e-6,tend-3e-6,bt*p['clk']); got_o=C.decode_stream(lv(2,0.7,True),5e-6,tend-3e-6,bt*p['clk'])
    want=[(f[0],bool(f[2]),f[1],'ok',True) for _,_,f,_ in S]
    R['dec_esp']=[x[:5] for x in got_e]==want; R['dec_oth']=[x[:5] for x in got_o]==want
    if not R['dec_esp']: R['why']+='ESP misreads; '
    if not R['dec_oth']: R['why']+='other node misreads; '
    if R['rx_margin']<0.05: R['why']+=f"RX margin {R['rx_margin']*1e3:.0f} mV; "
    if R['tx_vdiff']<1.5: R['why']+=f"TX {R['tx_vdiff']:.2f} V <1.5 ISO; "
    if note: R['why']+=note
    R['iso_tx']=R['tx_vdiff']>=1.5
    R['ok']=R['dec_esp'] and R['dec_oth'] and R['rx_margin']>=0.05 and R['tx_vdiff']>=0.9 and R['rec_vdiff']<=0.5
    return R
def line(lbl,r):
    if 'rx_margin' not in r: print(f"{lbl:46s} FAIL {r['why']}"); return
    print(f"{lbl:46s} {'pass' if r['ok'] else 'FAIL'}  TXdiff {r['tx_vdiff']:.2f}  rec {r['rec_vdiff']*1e3:4.0f}mV  RXmargin {r['rx_margin']*1e3:5.0f}mV  pin {r['ipin_mA']:.0f}mA  CMmin {r['cm_after_tx']:.2f}  {r['why']}",flush=True)
def _job(j):
    try: return j[0],simulate(**j[1])
    except Exception as e: return j[0],dict(why='SIM ERROR '+str(e)[-200:],ok=False)
def sweep(jobs,procs=2):
    from multiprocessing import Pool
    with Pool(procs) as P: out=[]; [ (line(*r),out.append(r)) for r in P.imap(_job,jobs)]
    return out
if __name__=='__main__':
    sweep([(f"{d} 500k split-term={sp}",dict(design=d,split=sp)) for d in('naive','lifted','floating') for sp in(True,False)])
