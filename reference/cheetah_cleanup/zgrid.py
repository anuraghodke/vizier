import sys
from PIL import Image, ImageDraw, ImageFont
src, out, x0,y0,x1,y1 = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:7])
overlay = sys.argv[7] if len(sys.argv)>7 else None
im = Image.open(src).convert('RGBA')
bg = Image.new('RGBA', im.size, 'white'); bg.alpha_composite(im); im = bg
if overlay:
    ov = Image.open(overlay).convert('RGBA')
    r = Image.new('RGBA', ov.size, (230,30,30,0)); r.putalpha(ov.split()[3].point(lambda v:int(v*0.75)))
    im.alpha_composite(r)
im = im.crop((x0,y0,x1,y1)); S=1.4
im = im.resize((int(im.width*S), int(im.height*S)))
d = ImageDraw.Draw(im)
try: f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',14)
except: f=None
for x in range((x0//25)*25, x1, 25):
    if x<x0: continue
    X=(x-x0)*S; major = x%100==0
    d.line([(X,0),(X,im.height)], fill=(0,120,255) if major else (200,230,255), width=1)
    if major: d.text((X+2,2),str(x),fill=(0,0,220),font=f)
for y in range((y0//25)*25, y1, 25):
    if y<y0: continue
    Y=(y-y0)*S; major = y%100==0
    d.line([(0,Y),(im.width,Y)], fill=(0,120,255) if major else (200,230,255), width=1)
    if major: d.text((2,Y+2),str(y),fill=(0,0,220),font=f)
im.convert('RGB').save(out)
