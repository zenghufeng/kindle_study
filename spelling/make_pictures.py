#!/usr/bin/env python3
"""Regenerate the bundled pictures using the Noto Color Emoji font."""

import json, math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageEnhance, ImageFilter

root=Path(__file__).resolve().parent
font=ImageFont.truetype('/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf',109)

def emoji(e):
    im=Image.new('RGBA',(160,160),(0,0,0,0))
    ImageDraw.Draw(im).text((0,0),e,font=font,embedded_color=True)
    b=im.getbbox()
    if not b: raise ValueError(e)
    return im.crop(b)

class Pic:
    def __init__(self):
        self.im=Image.new('RGBA',(480,240),'white')
        self.d=ImageDraw.Draw(self.im)
    def e(self,e,x,y,h=200,flip=False):
        t=emoji(e)
        if flip:t=ImageOps.mirror(t)
        w=round(t.width*h/t.height)
        t=t.resize((w,h),Image.Resampling.LANCZOS)
        # Add a dark contour so pale emoji remain visible on e-ink.
        alpha=t.getchannel('A')
        pad=Image.new('L',(t.width+8,t.height+8),0)
        pad.paste(alpha,(4,4))
        outline=pad.filter(ImageFilter.MaxFilter(7))
        dark=Image.new('RGBA',pad.size,(35,35,35,255));dark.putalpha(outline)
        self.im.alpha_composite(dark,(round(x-w/2)-4,round(y-h/2)-4))
        self.im.alpha_composite(t,(round(x-w/2),round(y-h/2)))
        self.d=ImageDraw.Draw(self.im)
    def line(self,pts,w=6,fill='black'):
        self.d.line(pts,fill=fill,width=w,joint='curve')
    def ellipse(self,b,fill='white',w=5):
        self.d.ellipse(b,fill=fill,outline='black',width=w)
    def rect(self,b,fill='white',w=5):
        self.d.rectangle(b,fill=fill,outline='black',width=w)
    def waves(self,y=30):
        for x in range(20,460,110):
            self.line([(x+j,y+8*math.sin(j/110*2*math.pi)) for j in range(0,111,5)],5)
    def sound(self,x,y,direction=1):
        for r in (25,48,71):
            box=(x-r,y-r,x+r,y+r)
            self.d.arc(box,-45 if direction==1 else 135,45 if direction==1 else 225,fill='black',width=6)

def make(word):
 p=Pic()
 if word=='get up':
   p.e('🛏️',140,160,145)
   p.e('🧍',365,125,210)
   p.line([(255,100),(305,100)],6)
   p.line([(290,85),(307,100),(290,115)],6)
   p.e('☀️',100,45,75)
 elif word=='brush my teeth':
   p.e('🦷',170,120,190);p.e('🪥',320,115,175)
 elif word=='wash my face':
   p.e('👦',240,120,205)
   p.e('💧',125,80,65);p.e('💧',355,145,75);p.e('🧼',365,60,65);p.e('💧',130,175,45)
 elif word=='get dressed':
   p.e('👕',190,120,215);p.e('👖',315,125,195)
 elif word=='have breakfast':
   p.e('🍞',135,125,140);p.e('🥛',250,120,175);p.e('🍳',365,135,125)
 elif word=='on the desk':
   p.e('🏀',240,65,100)
   p.rect((90,118,390,137),'#cccccc')
   p.rect((110,137,132,230),'#dddddd');p.rect((348,137,370,230),'#dddddd')
   p.rect((275,137,348,170),'#eeeeee')
 elif word=='in the box':
   p.d.polygon([(125,95),(85,55),(155,65),(180,100)],fill='#dddddd',outline='black')
   p.d.polygon([(355,95),(395,55),(325,65),(300,100)],fill='#dddddd',outline='black')
   p.ellipse((120,65,360,125),'#777777')
   p.e('🏀',240,85,110)
   p.rect((125,105,355,225),'#dddddd')
   p.line([(125,105),(355,105)],6)
   p.line([(215,110),(215,145),(265,145),(265,110)],4)
 elif word=='under the bed':
   # side view bed with open space underneath
   p.rect((65,35,88,225),'#bbbbbb')
   p.rect((395,85,418,225),'#bbbbbb')
   p.rect((88,95,395,130),'#cccccc')
   p.d.rounded_rectangle((90,65,395,105),radius=12,fill='white',outline='black',width=5)
   p.d.rounded_rectangle((100,45,175,78),radius=12,fill='#eeeeee',outline='black',width=4)
   p.rect((180,65,395,105),'#aaaaaa')
   p.e('🏀',240,180,88)
   p.line([(45,230),(435,230)],4)
 elif word=='by car':p.e('🚗',240,120,215)
 elif word=='on foot':
   p.e('🚶',190,120,225);p.e('👣',320,135,120)
 elif word=='by bus':p.e('🚌',240,120,215)
 elif word=='run':
   p.e('🏃',255,120,225)
   for y,x in [(70,100),(120,75),(170,110)]:p.line([(x,y),(x+65,y)],6)
 elif word=='jump':
   # jumping child
   p.ellipse((215,35,265,85),'white')
   p.line([(240,85),(240,145)],12)
   p.line([(240,105),(195,75),(170,40)],11)
   p.line([(240,105),(285,75),(310,40)],11)
   p.line([(240,145),(200,170),(180,150)],11)
   p.line([(240,145),(280,170),(300,150)],11)
   p.line([(100,225),(380,225)],5)
   p.line([(365,150),(365,75)],5);p.line([(350,92),(365,75),(380,92)],5)
   p.line([(115,150),(115,75)],5);p.line([(100,92),(115,75),(130,92)],5)
 elif word=='play ping-pong':
   p.e('🏓',155,120,190);p.e('🏓',325,120,190,flip=True)
 elif word=='play basketball':
   p.rect((175,8,305,100),'white')
   p.rect((215,45,265,85),'white',3)
   p.ellipse((190,88,290,112),'white')
   p.line([(198,105),(215,155),(265,155),(282,105)],4)
   p.line([(220,108),(230,153)],3);p.line([(260,108),(250,153)],3)
   p.e('🏀',375,165,125)
 elif word=='play football':
   p.line([(70,220),(70,35),(410,35),(410,220)],9)
   for x in range(110,410,40):p.line([(x,38),(x,218)],2,'#777777')
   for y in range(75,220,36):p.line([(73,y),(407,y)],2,'#777777')
   p.e('⚽',240,155,150)
 elif word=='in the sky':
   p.e('☁️',130,85,105);p.e('☁️',350,155,110)
   p.e('🐦',260,75,90)
   p.line([(30,225),(450,225)],4)
   p.e('🌳',80,195,65);p.e('🌳',400,195,65)
 elif word=='star':p.e('⭐',240,120,220)
 elif word=='sun':p.e('☀️',240,120,220)
 elif word=='cloud':p.e('☁️',240,120,190)
 elif word=='moon':p.e('🌙',240,120,220)
 elif word=='in the sea':
   p.waves(25);p.waves(215)
   p.e('🐟',160,115,100);p.e('🐠',320,120,110);p.e('🪸',240,175,65)
 elif word=='seahorse':
   # seahorse silhouette
   pts=[]
   # Draw a custom seahorse using thick curves
   def curve(points,width,fill):
     p.line(points,width,fill)
   body=[]
   for i in range(101):
     t=i/100
     if t<.65:
       u=t/.65
       x=245+35*math.sin(u*math.pi*1.5)
       y=65+u*125
     else:
       u=(t-.65)/.35
       a=u*math.pi*1.65
       x=220+28*math.cos(a)
       y=190+28*math.sin(a)
     body.append((x,y))
   # tail fin
   p.d.polygon([(275,100),(325,85),(315,145),(270,155)],fill='#aaaaaa',outline='black')
   for i,(x,y) in enumerate(body):
     r=30 if i<35 else max(7,30-(i-35)*.36)
     p.d.ellipse((x-r-4,y-r-4,x+r+4,y+r+4),fill='black')
   for i,(x,y) in enumerate(body):
     r=30 if i<35 else max(7,30-(i-35)*.36)
     p.d.ellipse((x-r,y-r,x+r,y+r),fill='#cccccc')
   p.d.rounded_rectangle((155,48,235,78),radius=10,fill='#cccccc',outline='black',width=5)
   p.ellipse((215,25,285,100),'#cccccc')
   p.d.rectangle((215,53,230,73),fill='#cccccc')
   p.d.ellipse((232,45,246,59),fill='black')
   p.d.polygon([(235,28),(240,8),(253,25),(267,10),(275,35)],fill='#aaaaaa',outline='black')
   for y in (115,135,155,173):p.line([(238,y),(265,y-3)],4)
 elif word=='dolphin':p.e('🐬',240,120,220)
 elif word=='clownfish':p.e('🐠',240,120,220)
 elif word=='spring':
   p.e('🌷',145,135,175);p.e('🌸',250,100,150);p.e('🌱',350,155,140)
 elif word=='summer':
   p.e('☀️',145,110,190);p.e('🍉',320,140,160)
 elif word=='autumn':
   p.e('🍁',175,115,190);p.e('🍂',320,135,155)
 elif word=='winter':
   p.e('⛄',180,120,220);p.e('❄️',325,100,145)
 elif word=='fruit':
   p.e('🍎',125,130,145);p.e('🍌',240,105,155);p.e('🍇',355,130,150)
 elif word=='apple':p.e('🍎',240,120,220)
 elif word=='pear':p.e('🍐',240,120,220)
 elif word=='banana':p.e('🍌',240,120,210)
 elif word=='grape':p.e('🍇',240,120,220)
 elif word=='orange':p.e('🍊',240,120,220)
 elif word=='smell':
   p.e('👃',165,120,180);p.e('🌸',340,125,150)
   for y in (85,125,165):
     p.line([(235+j,y+6*math.sin(j/10)) for j in range(0,45,3)],4)
 elif word=='taste':
   p.e('👅',165,120,190);p.e('🍦',330,120,190)
 elif word=='touch':
   p.e('✋',165,125,190);p.e('🧸',320,120,200)
 elif word=='see':
   p.e('👁️',150,120,140);p.e('🌳',370,120,180)
 elif word=='hear':
   p.e('👂',320,120,200);p.e('🔔',135,120,150);p.sound(205,120)
 elif word=='draw a picture':
   p.e('🖼️',180,120,190);p.e('✏️',335,120,190)
 elif word=='read a book':
   p.e('👦',240,65,115);p.e('📖',240,165,140)
 elif word=='make breakfast':
   p.e('🍳',220,130,190)
   for x in (180,220,260):
     p.line([(x+7*math.sin(j/12),75-j) for j in range(0,60,3)],4)
   p.e('🍞',365,150,100)
 else:raise ValueError(word)
 # flatten and convert to high-contrast grayscale
 bg=Image.new('RGBA',p.im.size,'white');bg.alpha_composite(p.im)
 g=ImageOps.grayscale(bg.convert('RGB'))
 g=ImageEnhance.Contrast(g).enhance(1.15)
 return g

data=json.loads((root/'vocabulary.json').read_text())
words=[w['word'] for u in data['units'] for w in u['words']]
for w in words:
    make(w).save(root / 'assets' / 'images' / (w.replace(' ', '_') + '.png'), optimize=True)
