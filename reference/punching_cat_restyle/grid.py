import sys
from PIL import Image, ImageDraw, ImageFont
src,out,x0,y0,x1,y1,S=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:7]),float(sys.argv[7])
ov = sys.argv[8] if len(sys.argv)>8 else None
def onwhite(p, tint=None):
    im=Image.open(p).convert('RGBA')
    if tint:
        a=im.split()[3]; im=Image.new('RGBA',im.size,tint+(0,)); im.putalpha(a.point(lambda v:int(v*0.8)))
    bg=Image.new('RGBA',im.size,(255,255,255,255)); bg.alpha_composite(im); return bg
im=onwhite(src)
if ov:
    o=Image.open(ov).convert('RGBA'); a=o.split()[3]; t=Image.new('RGBA',o.size,(0,90,255,0)); t.putalpha(a.point(lambda v:int(v*0.7))); im.alpha_composite(t)
im=im.convert('RGB').crop((x0,y0,x1,y1)); im=im.resize((int(im.width*S),int(im.height*S)))
d=ImageDraw.Draw(im); f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',13)
step=50
for x in range((x0//step)*step,x1,step):
    if x<x0: continue
    X=(x-x0)*S; m=x%100==0
    d.line([(X,0),(X,im.height)],fill=(120,170,220) if m else (215,230,245))
    if m: d.text((X+2,2),str(x),fill=(0,60,200),font=f)
for y in range((y0//step)*step,y1,step):
    if y<y0: continue
    Y=(y-y0)*S; m=y%100==0
    d.line([(0,Y),(im.width,Y)],fill=(120,170,220) if m else (215,230,245))
    if m: d.text((2,Y+2),str(y),fill=(0,60,200),font=f)
im.save(out)
