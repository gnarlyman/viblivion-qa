import sys, pathlib, numpy as np
from PIL import Image
def stats(p):
    a=np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
    h,w,_=a.shape
    a=a[int(h*0.12):int(h*0.85), :int(w*0.7)]  # drop top message, bottom HUD, sword side
    Y=0.2126*a[...,0]+0.7152*a[...,1]+0.0722*a[...,2]
    clip=(a.max(axis=2)>=250).mean()*100
    return Y.mean(), clip
for rid in sys.argv[1:]:
    d=pathlib.Path(rf"E:\ViblivionQA\artifacts\vib_run_{rid}")
    shots=sorted(d.glob("Repro_[tc]*.png"))
    ys=[];cs=[]
    for p in shots:
        y,c=stats(p); ys.append(y); cs.append(c)
    log=(d/"Repro.log").read_text(errors="replace")
    mag=[l.strip() for l in log.splitlines() if "Magicka" in l or "=" in l and "GetAV" in l]
    print(f"V#{rid} n={len(shots)} Y:", " ".join(f"{y:.0f}" for y in ys))
    print(f"   clip%:", " ".join(f"{c:.1f}" for c in cs))
    print("   ", mag[-6:])
