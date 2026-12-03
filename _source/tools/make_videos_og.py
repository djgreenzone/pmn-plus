#!/usr/bin/env python3
"""OG/Twitter card for /top-10-music-videos (1200x630). Re-run only if the design changes (no per-week text)."""
import os,subprocess
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageEnhance
R=os.path.abspath(os.path.join(os.path.dirname(__file__),'..','..'))
F=lambda n:ImageFont.truetype(R+'/_source/fonts/BebasNeue-Regular.ttf',n)
subprocess.run(['ffmpeg','-loglevel','error','-y','-ss','4','-i',R+'/assets/home/home-hero-bg-1280.mp4','-frames:v','1','/tmp/_mvog.png'],check=True)
W,H=1200,630
im=Image.open('/tmp/_mvog.png').convert('RGB'); s=max(W/im.width,H/im.height); im=im.resize((int(im.width*s)+1,int(im.height*s)+1),Image.LANCZOS)
x=(im.width-W)//2; im=im.crop((x,0,x+W,H)); im=ImageEnhance.Brightness(im).enhance(.62)
# left-to-right + bottom darkening
g=Image.new('L',(W,H)); gp=g.load()
for yy in range(H):
    for xx in range(W):
        a=int(215*max(0,1-xx/(W*.82)))+int(150*max(0,(yy-H*.45)/(H*.55)))
        gp[xx,yy]=min(235,a)
im=Image.composite(Image.new('RGB',(W,H),(0,0,0)),im,g)
d=ImageDraw.Draw(im,'RGBA')
TEAL=(34,197,197)
M=76
# logo + wordmark
lg=Image.open(R+'/assets/pmn-logo.png').convert('RGBA').resize((78,78),Image.LANCZOS); im.paste(lg,(M,M-6),lg)
d.text((M+96,M+6),'POLYNESIAN MUSIC NETWORK',font=F(30),fill=(255,255,255,235))
# play button (right)
cx,cy,r=900,300,104
glow=Image.new('RGBA',(W,H),(0,0,0,0)); ImageDraw.Draw(glow).ellipse((cx-r-28,cy-r-28,cx+r+28,cy+r+28),fill=(34,197,197,70)); glow=glow.filter(ImageFilter.GaussianBlur(26)); im.paste(glow,(0,0),glow)
d=ImageDraw.Draw(im,'RGBA'); d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=TEAL+(255,))
d.polygon([(cx-30,cy-52),(cx-30,cy+52),(cx+58,cy)],fill=(4,44,43,255))
# text block (bottom-left, inside safe area)
d.text((M,322),'PASIFIKA MUSIC VIDEOS · 2026',font=F(44),fill=TEAL+(255,),anchor='ls')
d.text((M,456),'PMN+ TOP 10',font=F(140),fill=(255,255,255,255),anchor='ls')
d.text((M,552),'MUSIC VIDEOS',font=F(104),fill=(255,255,255,255),anchor='ls')
d.text((W-M,552),'polynesianmusicnetwork.com',font=F(30),fill=(255,255,255,200),anchor='rs')
out=R+'/assets/og/music-videos-top10.jpg'; im.save(out,quality=86,optimize=True,progressive=True); print(out,os.path.getsize(out)//1024,'KB')
