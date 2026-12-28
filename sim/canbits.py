"""CAN bit layer: encoder, and a decoder that samples a waveform the way the ESP32's TWAI does."""
def crc15(bits):
    c=0
    for b in bits:
        n=b^(c>>14&1); c=(c<<1)&0x7fff
        if n: c^=0x4599
    return c
def ib(v,n): return [(v>>i)&1 for i in range(n-1,-1,-1)]
def encode(cid,data,ext):
    """-> (bits up to and incl. CRC delimiter, index of ACK slot). 0=dominant. Whole frame adds ACK,ACKdel,EOF7,IFS3."""
    if ext: h=[0]+ib(cid>>18,11)+[1,1]+ib(cid&0x3ffff,18)+[0,0,0]
    else:   h=[0]+ib(cid,11)+[0,0,0]
    b=h+ib(len(data),4)
    for d in data: b+=ib(d,8)
    b+=ib(crc15(b),15)
    out=[];run=0;last=None
    for x in b:
        out.append(x)
        run=run+1 if x==last else 1; last=x
        if run==5: out.append(1-x); last=1-x; run=1
    return out+[1]
def decode_stream(level,t0,t1,bt,sp=0.8,tq=20,sjw=3):
    """level(t)->0 dominant/1 recessive. Returns list of (cid,ext,data,ok,ack_seen,t_sof)."""
    q=bt/tq; t=t0; res=[]; prev=1
    # wait for 7 recessive bits is assumed at t0 (caller leaves idle)
    while t<t1:
        l=level(t)
        if not(prev==1 and l==0): prev=l; t+=q; continue
        sof=t; start=t; raw=[]; des=[]; run=0; last=None; need=None; err=None; ack=None; prev=0; phase='body'
        crcdel=None; tail=0
        while True:
            # walk one bit in time quanta, resynchronising on recessive->dominant edges
            n=tq; i=1; moved=False; samp=None
            while i<=n:
                tt=start+i*q
                if samp is None and i>=round(sp*tq): samp=level(start+round(sp*tq)*q if not moved else tt)
                l=level(tt)
                if prev==1 and l==0 and not moved and i<n:
                    if i<sp*tq: n+=min(i,sjw)      # late edge: lengthen
                    else: n-=min(n-i,sjw)          # early edge: shorten
                    moved=True
                prev=l; i+=1
            start+=n*q; b=samp
            if phase=='body':
                stuffed=(run==5)
                if stuffed:
                    if b==last: err='stuff'; break
                    last=b; run=1
                else:
                    run=run+1 if b==last else 1; last=b; des.append(b)
                    if len(des)>=14:
                        ext=des[13]==1
                        k=35 if ext else 15
                        if len(des)>=k+4 and need is None:
                            dlc=min(8,int(''.join(map(str,des[k:k+4])),2)); need=k+4+dlc*8+15
                if need and len(des)==need and run!=5: phase='tail'
                elif need and len(des)==need and run==5: phase='laststuff'
            elif phase=='laststuff':
                if b==last: err='stuff'; break
                phase='tail'
            else:
                tail+=1
                if tail==1 and b!=1: err='crcdel'; break
                if tail==2: ack=(b==0)
                if tail>2 and b!=1: err='form'; break
                if tail==9: break
            if start>t1: err='trunc'; break
        t=start; prev=level(t)
        if err: res.append((None,None,None,err,ack,sof)); 
        else:
            ext=des[13]==1
            cid=int(''.join(map(str,des[1:12]+(des[14:32] if ext else []))),2)
            k=39 if ext else 19; n=(need-k-15)//8
            data=[int(''.join(map(str,des[k+8*j:k+8*j+8])),2) for j in range(n)]
            ok='ok' if crc15(des[:need-15])==int(''.join(map(str,des[need-15:need])),2) else 'crc'
            res.append((cid,ext,data,ok,ack,sof))
    return res
def selftest():
    import random
    for e in (0,1):
        for _ in range(200):
            cid=random.getrandbits(29 if e else 11); d=[random.choice([0,255,random.getrandbits(8)]) for _ in range(random.randint(0,8))]
            b=encode(cid,d,e)+[0]+[1]*11; bt=2e-6
            f=lambda t,off=0: 1 if t<10e-6 or (t-10e-6)/(bt*1.002)>=len(b) else b[int((t-10e-6)/(bt*1.002))]
            r=decode_stream(f,0,10e-6+len(b)*bt,bt)
            assert len(r)==1 and r[0][:5]==(cid,bool(e),d,'ok',True),(r,cid,e,d)
    assert crc15([0]*5)==0
    print("canbits selftest ok (400 random frames, 0.2% clock error)")
if __name__=='__main__': selftest()
