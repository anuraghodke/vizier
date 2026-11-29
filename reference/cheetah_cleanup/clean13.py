import numpy as np, cv2
from PIL import Image
for i in [1,2,3]:
    a=np.array(Image.open(f'src{i}.png'))
    al=a[...,3].astype(np.uint8)
    dark=(a[...,0]<70)&(al>170)
    core=dark.astype(np.uint8)
    n,lab,st,_=cv2.connectedComponentsWithStats(core,8)
    keep=np.zeros_like(core)
    for k in range(1,n):
        if st[k,cv2.CC_STAT_AREA]>=150: keep[lab==k]=1
    m=cv2.dilate(keep,np.ones((7,7),np.uint8))
    out=a.copy(); out[...,3]=np.where(m>0,al,0)
    out[...,0]=37; out[...,1]=0; out[...,2]=25
    Image.fromarray(out,'RGBA').save(f'out{i}.png')
