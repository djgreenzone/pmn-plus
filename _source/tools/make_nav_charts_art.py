#!/usr/bin/env python3
"""Two evergreen 4:5 tiles for the Charts dropdown in the site header. No dates/ranks in the art, so no weekly regen."""
import os,subprocess,random
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageEnhance
R=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'))
F=lambda n:ImageFont.truetype(R+'/_source/fonts/BebasNeue-Regular.ttf',n)
S=2; W,H=300*S*2//2*1, 375*S  # work canvas 600x750
W,H=600,750
TEAL=(34,197,197)
def grad_bg(top,bot):
    im=Image.new('RGB',(W,H)); d=ImageDraw.Draw(im)
    for y in range(H):
        t=y/(H-1); d.line([(0,y),(W,y)],fill=tuple(int(top[i]+(bot[i]-top[i])*t) for i in range(3)))
    return im
def glow(im,cx,cy,r,col,a):
    g=Image.new('RGBA',(W,H),(0,0,0,0)); ImageDraw.Draw(g).ellipse((cx-r,cy-r,cx+r,cy+r),fill=col+(a,)); g=g.filter(ImageFilter.GaussianBlur(r*.55)); im.paste(g,(0,0),g)
def text_block(d,l1,l2,c2,eyebrow,foot):
    M=44
    d.text((M,92),eyebrow,font=F(40),fill=TEAL+(255,),anchor='ls')
    d.text((M,262),l1,font=F(200),fill=(255,255,255,255),anchor='ls')
    d.text((M,432),l2,font=F(200),fill=c2+(255,),anchor='ls')
    d.text((M,H-44),foot,font=F(30),fill=(255,255,255,190),anchor='ls')
os.makedirs(R+'/assets/nav',exist_ok=True)
# --- A: Top 10 Music (equalizer) ---
im=grad_bg((3,32,34),(0,0,0)); glow(im,430,250,230,TEAL,95)
bars=Image.new('RGBA',(W,H),(0,0,0,0)); bd=ImageDraw.Draw(bars); random.seed(10); n=14; bw=(W-88)/n; base=H-96
for i in range(n):
    h=int(50+(random.random()*0.5+0.5)*(70+(1-abs(i-n/2)/(n/2))*80)); x0=44+i*bw+4
    for y in range(h):
        a=int(70+150*(y/h)); bd.line([(x0,base-y),(x0+bw-8,base-y)],fill=TEAL+(a,))
    bd.rounded_rectangle((x0,base-h,x0+bw-8,base-h+10),5,fill=(120,235,235,255))
im.paste(bars,(0,0),bars)
d=ImageDraw.Draw(im,'RGBA'); text_block(d,'TOP 10','MUSIC',TEAL,'PMN+ HOT 10','THE WEEK’S BIGGEST PASIFIKA SONGS')
im.save(R+'/assets/nav/charts-top10-music.jpg',quality=86,optimize=True,progressive=True)
# --- B: Top 10 Videos (hero-video frame + play) ---
subprocess.run(['ffmpeg','-loglevel','error','-y','-ss','4','-i',R+'/assets/home/home-hero-bg-1280.mp4','-frames:v','1','/tmp/_navfr.png'],check=True)
fr=Image.open('/tmp/_navfr.png').convert('RGB'); cw=int(fr.height*W/H); x=max(0,int(fr.width*.40-cw/2)); fr=fr.crop((x,0,x+cw,fr.height)).resize((W,H),Image.LANCZOS)
fr=ImageEnhance.Brightness(fr).enhance(.72); _b=Image.new('RGB',(W,H),(0,0,0)); _b.paste(fr,(0,95)); fr=_b
g=Image.new('L',(W,H)); gp=g.load()
for y in range(H):
    for xx in range(W): gp[xx,y]=min(255,int(255*min(1,max(0,1-(y-95)/(H*.5))))+int(190*max(0,(y-H*.6)/(H*.4))))
im=Image.composite(Image.new('RGB',(W,H),(0,0,0)),fr,g)
glow(im,300,590,110,TEAL,80)
d=ImageDraw.Draw(im,'RGBA'); cx,cy,r=300,590,58
d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=TEAL+(255,)); d.polygon([(cx-17,cy-29),(cx-17,cy+29),(cx+33,cy)],fill=(4,44,43,255))
text_block(d,'TOP 10','VIDEOS',TEAL,'PMN+ MUSIC VIDEOS','THE BEST PASIFIKA MUSIC VIDEOS')
im.save(R+'/assets/nav/charts-top10-videos.jpg',quality=86,optimize=True,progressive=True)
for f in ('charts-top10-music','charts-top10-videos'): print(f,os.path.getsize(R+'/assets/nav/%s.jpg'%f)//1024,'KB')
