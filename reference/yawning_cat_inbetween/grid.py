import sys
from PIL import Image, ImageDraw, ImageFont
src,out,x0,y0,x1,y1,S=sys.argv[1],sys.argv[2],*map(int,sys.argv[3:7]),float(sys.argv[7])
ov = sys.argv[8] if len(sys.argv)>8 else None
im=Image.open(src).convert('RGB')
if ov:
    o=Image.open(ov).convert('RGB'); im=Image.blend(im,o,0.5)
im=im.crop((x0,y0,x1,y1)); im=im.resize((int(im.width*S),int(im.height*S)))
d=ImageDraw.Draw(im); f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',13)
for x in range((x0//50)*50,x1,50):
    if x<x0: continue
    X=(x-x0)*S; m=x%100==0
    d.line([(X,0),(X,im.height)],fill=(40,110,160) if m else (25,45,70))
    if m: d.text((X+2,2),str(x),fill=(120,220,255),font=f)
for y in range((y0//50)*50,y1,50):
    if y<y0: continue
    Y=(y-y0)*S; m=y%100==0
    d.line([(0,Y),(im.width,Y)],fill=(40,110,160) if m else (25,45,70))
    if m: d.text((2,Y+2),str(y),fill=(120,220,255),font=f)
im.save(out)
