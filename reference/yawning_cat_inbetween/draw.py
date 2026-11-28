import numpy as np
from PIL import Image, ImageDraw, ImageFilter
W,H=2360,1640
PURPLE=(175,35,192); PINK=(212,71,229); LPINK=(225,110,240); WHITE=(255,255,255); BG=(1,5,21)
rng=np.random.default_rng(7)

def catmull(pts, closed=False):
    pts=np.array(pts,float)
    if closed: P=np.vstack([pts[-1],pts,pts[0],pts[1]])
    else: P=np.vstack([pts[0]*2-pts[1],pts,pts[-1]*2-pts[-2]])
    out=[]
    for i in range(1,len(P)-2):
        p0,p1,p2,p3=P[i-1],P[i],P[i+1],P[i+2]
        k=max(4,int(np.linalg.norm(p2-p1)/2))
        for t in np.linspace(0,1,k,endpoint=False):
            out.append(0.5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t*t+(-p0+3*p1-3*p2+p3)*t**3))
    out.append(P[-2]); return np.array(out)

def grain(a, lo=0.72, amt=0.4, blur=0.7):
    g=rng.random(a.shape)
    g=np.array(Image.fromarray((g*255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(blur))).astype(float)/255
    g=(g-g.mean())/g.std()*0.5+0.5
    return np.clip(a*(lo+amt*g),0,1)

def stroke_mask(pts, w, taper=(0.5,0.5), S=2):
    m=Image.new('L',(W*S,H*S),0); d=ImageDraw.Draw(m)
    c=catmull(pts); L=np.concatenate([[0],np.cumsum(np.linalg.norm(np.diff(c,axis=0),axis=1))]); tot=L[-1]
    s=np.arange(0,tot,1.0); xs=np.interp(s,L,c[:,0]); ys=np.interp(s,L,c[:,1])
    for j,(x,y) in enumerate(zip(xs,ys)):
        f0=min(1,s[j]/35); f1=min(1,(tot-s[j])/35)
        f=min(taper[0]+(1-taper[0])*f0, taper[1]+(1-taper[1])*f1)
        r=w*f/2*S; d.ellipse([x*S-r,y*S-r,x*S+r,y*S+r],fill=255)
    m=m.resize((W,H),Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.6))
    return np.array(m).astype(float)/255

def fill_mask(pts, S=2, smooth=True):
    c=catmull(pts,closed=True) if smooth else np.array(pts,float)
    m=Image.new('L',(W*S,H*S),0); ImageDraw.Draw(m).polygon([(x*S,y*S) for x,y in c],fill=255)
    m=m.resize((W,H),Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2))
    return np.array(m).astype(float)/255

def comp(img, a, color, lo=0.75, amt=0.35):
    a=grain(a,lo,amt)[...,None]
    img[...]=img*(1-a)+np.array(color,float)*a
