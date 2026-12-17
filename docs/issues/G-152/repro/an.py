import sys,numpy as np
from PIL import Image
run,pre,n=sys.argv[1],sys.argv[2],int(sys.argv[3]); y0,y1,x0,x1=map(float,sys.argv[4:8])
d=f'E:/ViblivionQA/artifacts/vib_run_{run}/'
def ld(i):
    a=np.asarray(Image.open(f'{d}Repro_{pre}_{i}.png').convert('RGB')).astype(int); h,w,_=a.shape
    return a[int(h*y0):int(h*y1),int(w*x0):int(w*x1)]
fr=[ld(i) for i in range(n)]
r=[int(np.abs(fr[i+1]-fr[i]).max()) for i in range(n-1)]
m=[round(float(np.abs(fr[i+1]-fr[i]).mean()),3) for i in range(n-1)]
print(pre,run,'ident(max<3)',sum(c<3 for c in r),'/',n-1,'max',r,'mean',m)
