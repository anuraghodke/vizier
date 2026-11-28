import json, sys, numpy as np
from PIL import Image, ImageDraw, ImageFilter
W,H = 2360,1640
COLOR = (37,0,25)
def catmull(pts, n=12):
    pts = np.array(pts, float)
    if len(pts) < 3: 
        return np.linspace(pts[0], pts[-1], 30)
    P = np.vstack([pts[0]*2-pts[1], pts, pts[-1]*2-pts[-2]])
    out=[]
    for i in range(1,len(P)-2):
        p0,p1,p2,p3 = P[i-1],P[i],P[i+1],P[i+2]
        seg = np.linalg.norm(p2-p1); k = max(4,int(seg/2))
        for t in np.linspace(0,1,k,endpoint=False):
            t2,t3=t*t,t*t*t
            out.append(0.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t2+(-p0+3*p1-3*p2+p3)*t3))
    out.append(P[-2]); return np.array(out)
def render(strokes, out, width=11, seed=0):
    S=2
    mask = Image.new('L',(W*S,H*S),0); d=ImageDraw.Draw(mask)
    for st in strokes:
        pts = st['p'] if isinstance(st,dict) else st
        w = (st.get('w',width) if isinstance(st,dict) else width)
        taper = st.get('taper',True) if isinstance(st,dict) else True
        closed = st.get('closed',False) if isinstance(st,dict) else False
        if closed: pts = pts+[pts[0]]
        c = catmull(pts)
        L = np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]); tot=L[-1]
        # resample uniformly
        s = np.arange(0,tot,1.0); xs=np.interp(s,L,c[:,0]); ys=np.interp(s,L,c[:,1])
        for j,(x,y) in enumerate(zip(xs,ys)):
            f=1.0
            if taper and not closed:
                e=min(s[j], tot-s[j]); f = 0.45+0.55*min(1,e/40)
            r = w*f/2*S
            d.ellipse([x*S-r,y*S-r,x*S+r,y*S+r],fill=255)
    mask = mask.resize((W,H), Image.LANCZOS)
    rng = np.random.default_rng(seed)
    a = np.array(mask).astype(float)/255
    grain = rng.random((H,W))
    grain = np.array(Image.fromarray((grain*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))).astype(float)/255
    a = a*(0.78+0.35*grain); a=np.clip(a,0,1)
    img = np.zeros((H,W,4),np.uint8); img[...,0]=COLOR[0]; img[...,1]=COLOR[1]; img[...,2]=COLOR[2]
    img[...,3]=(a*255).astype(np.uint8)
    Image.fromarray(img,'RGBA').save(out)
if __name__=='__main__':
    strokes=json.load(open(sys.argv[1])); render(strokes, sys.argv[2])
