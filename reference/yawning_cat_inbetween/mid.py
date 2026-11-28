from draw import *
A=np.array(Image.open('A.png').convert('RGB')).astype(float)
img=A.copy()
# --- erase head/neck above y=820 and the tail
img[:820,:,:]=BG
er=Image.new('L',(W,H),0)
ImageDraw.Draw(er).polygon([(560,680),(962,680),(962,900),(952,955),(935,1005),(912,1050),(900,1100),(888,1125),(872,1165),(820,1178),(560,1178)],fill=255)
er=np.array(er)>0
img[er]=BG
# repair body line where tail touched it
yy=np.arange(985,1216); re=np.interp(yy,[985,1000,1050,1100,1170,1200,1216],[980,976,958,934,903,895,889])
for y,r in zip(yy,re): img[y,820:int(r)+4]=BG
comp(img, stroke_mask([(972,985),(967,1000),(949,1050),(925,1100),(909,1140),(894,1170),(886,1200),(881,1216)],18,(1,1)), PURPLE, 0.85,0.2)

# --- tail tip trailing out from behind the neck (drawn before neck so neck overlaps)
cl=[(995,790),(945,774),(900,748),(870,716),(858,684)]
ws=[100,94,84,72,62]
tm=np.zeros((H,W))
for (x0,y0),(x1,y1),w0,w1 in zip(cl[:-1],cl[1:],ws[:-1],ws[1:]):
    for t in np.linspace(0,1,40):
        pass
cl=[(1000,802),(950,792),(898,772),(856,738),(832,700),(830,662)]
tm=stroke_mask(cl,98,(1,0.6))
ys=np.arange(H); xn=np.interp(ys,[600,684,752,830,900],[960,972,985,990,992])
tm[np.arange(W)[None,:]>(xn[:,None]-2)]=0
comp(img, tm, PURPLE, 0.88,0.14)

# --- ears / forehead fills
L_ear=[(768,212),(830,232),(900,255),(960,272),(1030,285),(1046,297),(1030,305),(990,302),(920,303),(860,315),(818,340),(798,322),(782,272)]
R_ear=[(1405,172),(1340,200),(1260,232),(1180,262),(1112,284),(1098,297),(1112,304),(1160,300),(1250,296),(1330,300),(1380,316),(1394,260),(1402,205)]
comp(img, fill_mask(L_ear), PURPLE, 0.88,0.14)
comp(img, fill_mask(R_ear), PURPLE, 0.88,0.14)
# inner ears (foreshortened as ears roll back)
comp(img, fill_mask([(782,232),(822,246),(830,268),(810,292),(792,274)]), LPINK, 0.55,0.55)
comp(img, stroke_mask([(790,240),(812,262)],6,(0.3,0.3)), (240,170,250), 0.5,0.5)
comp(img, fill_mask([(1395,190),(1392,238),(1374,256),(1356,232),(1372,206)]), LPINK, 0.55,0.55)
comp(img, stroke_mask([(1388,205),(1375,240)],6,(0.3,0.3)), (240,170,250), 0.5,0.5)
# ear outer edges + head sides
comp(img, stroke_mask([(768,212),(778,262),(792,320),(810,378),(842,432),(885,468)],16,(0.7,0.6)), PURPLE)
comp(img, stroke_mask([(1405,172),(1400,222),(1392,275),(1380,330),(1355,392),(1322,448)],16,(0.7,0.6)), PURPLE)

# --- closed eyes, squeezed up toward the brow
comp(img, stroke_mask([(935,352),(985,358),(1035,353)],15), PURPLE)
comp(img, stroke_mask([(1162,350),(1222,340),(1278,323)],15), PURPLE)

# --- nose (heart)
def heart(cx,cy,w,h):
    pts=[]
    for t in np.linspace(0,2*np.pi,60,endpoint=False):
        x=16*np.sin(t)**3; y=13*np.cos(t)-5*np.cos(2*t)-2*np.cos(3*t)-np.cos(4*t)
        pts.append((cx+x/32*w, cy-(y-2)/30*h))
    return pts
comp(img, fill_mask(heart(1104,402,84,66),smooth=False), PINK, 0.9,0.12)

# --- mouth
comp(img, stroke_mask([(1104,436),(1104,452)],13,(1,1)), PURPLE)
comp(img, stroke_mask([(905,478),(960,483),(1030,481),(1078,470),(1104,452),(1130,469),(1190,477),(1260,470),(1310,462)],16), PURPLE)
inner=[(905,480),(916,545),(946,604),(990,650),(1050,678),(1115,688),(1180,680),(1240,648),(1280,590),(1300,525),(1310,462)]
comp(img, stroke_mask(inner,16), PURPLE)
# chin / jaw and neck
comp(img, stroke_mask([(900,485),(912,560),(942,628),(972,684),(985,752),(990,830)],17,(0.6,1)), PURPLE)
comp(img, stroke_mask([(975,690),(1040,720),(1115,732),(1190,722),(1250,692),(1280,655)],16), PURPLE)
comp(img, stroke_mask([(1310,462),(1300,540),(1290,640),(1285,740),(1284,830)],17,(0.6,1)), PURPLE)

# --- tongue
comp(img, fill_mask([(p[0],p[1]) for p in heart(1118,620,96,112)],smooth=False), PINK, 0.9,0.12)
comp(img, stroke_mask([(1118,592),(1118,622),(1118,655)],9,(0.4,0.3)), PURPLE, 0.6,0.3)

# --- fangs (white)
for pts in [[(976,492),(990,522),(1003,550)],[(1030,500),(1018,528),(1008,550)],
            [(1210,486),(1220,515),(1230,544)],[(1258,481),(1246,512),(1236,544)],
            [(1022,674),(1028,646),(1036,630),(1052,628),(1064,642)],[(1043,640),(1046,672)],
            [(1220,674),(1214,646),(1206,632),(1190,630),(1180,646)],[(1199,640),(1197,672)]]:
    comp(img, stroke_mask(pts,13,(0.9,0.6)), WHITE, 0.7,0.4)

# --- whiskers
for pts in [[(1005,412),(880,432),(740,466)],[(1008,442),(870,470),(715,516)],
            [(1195,402),(1340,398),(1478,404)],[(1200,428),(1360,432),(1512,452)]]:
    comp(img, stroke_mask(pts,13,(0.7,0.15)), WHITE, 0.82,0.25)

Image.fromarray(np.clip(img,0,255).astype(np.uint8)).save('mid.png')
