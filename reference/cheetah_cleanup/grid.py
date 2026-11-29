import sys
from PIL import Image, ImageDraw
src, out = sys.argv[1], sys.argv[2]
overlay = sys.argv[3] if len(sys.argv)>3 else None
im = Image.open(src).convert('RGBA')
bg = Image.new('RGBA', im.size, 'white'); bg.alpha_composite(im); im = bg
if overlay:
    ov = Image.open(overlay).convert('RGBA')
    # tint overlay red
    r = Image.new('RGBA', ov.size, (230,30,30,0))
    a = ov.split()[3]
    r.putalpha(a.point(lambda v: int(v*0.8)))
    im.alpha_composite(r)
d = ImageDraw.Draw(im)
for x in range(0, im.width, 50):
    d.line([(x,0),(x,im.height)], fill=(0,150,255,255) if x%250==0 else (190,225,255,255), width=2 if x%250==0 else 1)
    if x%250==0: d.text((x+3,355),str(x),fill=(0,0,255))
for y in range(0, im.height, 50):
    d.line([(0,y),(im.width,y)], fill=(0,150,255,255) if y%250==0 else (190,225,255,255), width=2 if y%250==0 else 1)
    if y%250==0: d.text((360,y+3),str(y),fill=(0,0,255))
im = im.crop((350,350,1950,1200)).convert('RGB')
im.save(out)
