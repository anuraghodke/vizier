import numpy as np
from PIL import Image, ImageDraw, ImageFilter
W,H=2360,1640
rng=np.random.default_rng(3)
def catmull(pts, closed=False):
    pts=np.array(pts,float)
    if len(pts)==2: return np.linspace(pts[0],pts[1],40)
    P=np.vstack([pts[-1],pts,pts[0],pts[1]]) if closed else np.vstack([pts[0]*2-pts[1],pts,pts[-1]*2-pts[-2]])
    out=[]
    for i in range(1,len(P)-2):
        p0,p1,p2,p3=P[i-1],P[i],P[i+1],P[i+2]
        k=max(4,int(np.linalg.norm(p2-p1)/2))
        for t in np.linspace(0,1,k,endpoint=False):
            out.append(0.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t**3))
    out.append(P[-2]); return np.array(out)
class Canvas:
    def __init__(s): s.S=2; s.m=Image.new('L',(W*s.S,H*s.S),0); s.d=ImageDraw.Draw(s.m)
    def line(s,pts,w=17,taper=(0.55,0.55)):
        S=s.S; c=catmull(pts); L=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]); tot=L[-1]
        ss=np.arange(0,tot+0.5,1.0); xs=np.interp(ss,L,c[:,0]); ys=np.interp(ss,L,c[:,1])
        for j,(x,y) in enumerate(zip(xs,ys)):
            f0=min(1,ss[j]/30); f1=min(1,(tot-ss[j])/30)
            f=min(taper[0]+(1-taper[0])*f0, taper[1]+(1-taper[1])*f1)
            wob=1+0.06*np.sin(ss[j]/23.0)
            r=w*f*wob/2*S; s.d.ellipse([x*S-r,y*S-r,x*S+r,y*S+r],fill=255)
    def fill(s,pts,smooth=True):
        S=s.S; c=catmull(pts,closed=True) if smooth else np.array(pts,float)
        s.d.polygon([(x*S,y*S) for x,y in c],fill=255)
    def alpha(s):
        m=s.m.resize((W,H),Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.7))
        a=np.array(m).astype(float)/255
        g=rng.random((H,W)); g=np.array(Image.fromarray((g*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(float)/255
        g=(g-g.mean())/g.std()
        a=np.clip(a*(0.9+0.12*g),0,1)
        # rough edges
        return a
def rot(pts,ang,c=(1160,440)):
    t=np.deg2rad(ang); cx,cy=c
    return [(cx+(x-cx)*np.cos(t)-(y-cy)*np.sin(t), cy+(x-cx)*np.sin(t)+(y-cy)*np.cos(t)) for x,y in pts]
def save(alpha, color, path):
    out=np.zeros((H,W,4),np.uint8); out[...,0],out[...,1],out[...,2]=color; out[...,3]=(np.clip(alpha,0,1)*255).astype(np.uint8)
    Image.fromarray(out,'RGBA').save(path)
