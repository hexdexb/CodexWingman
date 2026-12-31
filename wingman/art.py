"""Small, resolution-independent Wingman artwork. No online resources."""
from functools import lru_cache
from math import cos, sin, pi
from PIL import Image, ImageDraw, ImageColor, ImageTk

PAPER = "#ffffff"
BG = "#f4f7fc"
INK = "#18253d"
SUB = "#586d88"
LINE = "#dfe6f0"
BLUE = "#2464eb"
MUTE = "#899ab1"
RED = "#cc414b"
GREEN = "#138558"


def tint(a, b, t):
    return tuple(round(x + t*(y-x)) for x,y in zip(ImageColor.getrgb(a),ImageColor.getrgb(b)))


def shape(w,h,bg,edge,r):
    # Draw the corners at high resolution only.
    img = Image.new("RGBA",(w,h),bg)
    if edge:
        ImageDraw.Draw(img).rectangle((0,0,w-1,h-1),outline=edge)
    r = min(r,h//2,w//2)
    if r<1:
        return img
    corner=Image.new("RGBA",(8*r,8*r))
    ImageDraw.Draw(corner).ellipse((0,0,8*r-1,8*r-1),fill=bg,outline=edge,width=4)
    corner=corner.resize((2*r,2*r),Image.Resampling.LANCZOS).crop((0,0,r,r))
    for i,xy in enumerate(((0,0),(0,h-r),(w-r,h-r),(w-r,0))):
        img.paste(corner.rotate(90*i),xy)
    return img


def art(name, width, color=SUB, index=0):
    natural,h=(320,158) if name=="flight" else (64,64) if name in ("logo","avatar") else (24,24)
    height=round(width*h/natural)
    s=max(4,round(width/natural*3))
    img=Image.new('RGBA',(s*natural,s*h))
    d=ImageDraw.Draw(img)
    def coords(a):return tuple(round(x*s) for x in a)
    def poly(c,*p):d.polygon(coords(p),fill=c)
    def disc(c,x,y,r):d.ellipse(coords((x-r,y-r,x+r,y+r)),fill=c)
    def rect(c,r,*p):d.rounded_rectangle(coords(p),round(r*s),fill=c)
    def line(*p,c=color,b=1.85):
        d.line(coords(p),fill=c,width=round(b*s),joint="curve")
        disc(c,*p[:2],b/2)
        disc(c,*p[-2:],b/2)
    def box(x1,y1,x2,y2,r=2,b=1.8):d.rounded_rectangle(coords((x1,y1,x2,y2)),round(r*s),outline=color,width=round(b*s))
    def star(x,y,l,c):
        poly(c,x,y-l,x+.25*l,y-.25*l,x+l,y,x+.25*l,y+.25*l,x,y+l,x-.25*l,y+.25*l,x-l,y,x-.25*l,y-.25*l)
    if name=="logo":
        for y in range(64*s):
            d.line((0,y,64*s,y),fill=tint("#3586ff","#1546d7",y/(64*s)))
        img.putalpha(shape(64*s,64*s,PAPER,None,16*s).getchannel('A'))
        poly("#a4deff",11,32,52,14,29,49,25,38)
        poly(PAPER,8,23,55,13,26,33,15,31)
        poly(PAPER,20,37,55,13,38,43,29,52,30,42)
        poly("#74bdff",29,52,34,42,38,43)
    elif name=="flight":
        # Paper glider and a single dotted flight path.
        d.ellipse(coords((72,11,250,148)),fill="#f1f6ff")
        d.ellipse(coords((102,26,219,136)),fill="#e5efff")
        sky="#e5efff"
        for x,y,k in [(43,80,1),(238,53,.64),(209,111,1.13)]:
            for dx,r in [(10,9),(25,15),(39,8)]:
                disc(sky,x+k*dx,y-r*k*.6,k*r)
            rect(sky,4,x,y-6*k,x+51*k,y+4*k)
            line(x+9*k,y+10*k,x+31*k,y+10*k,c="#d7e7ff",b=2)
        for x,y,l,c in [(100,39,6,"#8eafff"),(239,23,4,"#4484fe"),(255,86,7,"#ffba56"),(69,110,3.4,"#628df9"),(143,15,3,"#ffbf5c")]:
            star(x,y,l,c)
        for x,y,r in [(76,47,2.3),(275,72,2),(212,139,2.1),(48,100,1.8),(122,57,1.6)]:
            disc("#91b8ff",x,y,r)
        track=[]
        for start,a,b,end in [((23,119),(77,154),(151,148),(133,115)),((133,115),(120,96),(95,140),(143,127)),((143,127),(164,122),(169,108),(176,96))]:
            for i in range(150):
                t=i/150
                pt=[(1-t)**3*x+3*t*(1-t)**2*y+3*t*t*(1-t)*z+t**3*w for x,y,z,w in zip(start,a,b,end)]
                if not track or (track[-1][0]-pt[0])**2+(track[-1][1]-pt[1])**2>7.6**2:
                    track.append(pt)
                    disc("#74a1f1",*pt,1.4)
        d.ellipse(coords((154,127,208,132)),fill="#dbe9ff")
        poly("#5699ff",102,67,226,23,149,83)
        poly("#2a60e5",149,83,226,23,160,112)
        poly("#173fa6",160,112,165,85,184,96)
        poly("#4485fa",165,85,226,23,205,107)
        poly("#2464ec",165,85,226,23,194,94)
        poly("#c2ddff",149,83,226,23,160,81,160,112)
        poly("#81b5ff",160,81,226,23,165,85,160,112)
        line(99,81,118,88,c="#aecbff",b=2.3)
        line(112,94,124,98,c="#aecbff",b=2.3)
    elif name=="avatar":
        colors=[("#e3efff","#387af6","#124bc6"),("#d8f7f2","#0eb9a4","#087d82"),("#f0eaff","#9669ff","#6540cc"),("#fff1d9","#ffab38","#d86a16"),("#ffebf2","#f46791","#cb386b"),("#e1f4ff","#14a8ed","#086ab9")]
        light,mid,dark=colors[index%len(colors)]
        rect(light,18,0,0,64,64)
        if index%3==0:
            line(32,24,32,14,c=dark,b=3)
            disc(mid,32,12,3.4)
            rect(dark,4,10,29,54,41)
            rect(dark,12,14,20,50,50)
            rect(mid,12,14,19,50,47)
            rect(PAPER,9,18,24,46,43)
            for x in (26,38):rect(dark,2,x-2,30,x+2,37)
        elif index%3==1:
            rect(mid,10,13,19,51,47)
            poly(mid,21,44,21,54,33,45)
            rect(dark,7,17,23,47,42)
            for x in (26,38):line(x-2,34,x,31,x+2,34,c=PAPER,b=2.6)
            star(47,16,8,dark)
            star(17,13,3.7,mid)
        else:
            poly(mid,12,16,25,21,39,21,52,16,51,39,44,46,20,46,13,39)
            rect(mid,12,13,20,51,47)
            rect(dark,10,17,25,47,44)
            for x in (26,38):rect(PAPER,2,x-2,31,x+2,38)
            star(32,18,5,dark)
        line(28,48,36,48,c=dark,b=2.3) if index%3==2 else None
    elif name=="plus":
        line(5,12,19,12,b=2.3);line(12,5,12,19,b=2.3)
    elif name=="search":
        d.ellipse(coords((3,3,16.5,16.5)),outline=color,width=2*s)
        line(15,15,21,21,b=2)
    elif name=="copy":
        box(8,8,21,21);line(5,16,3,16,3,3,16,3,16,5)
    elif name=="edit":
        line(3,20,4,15,16.8,2.4,21.5,7,9,19.5,3,20)
        line(14,5.5,18,9.5)
    elif name=="trash":
        line(3,6,21,6);line(9,5,9,3,15,3,15,5)
        line(5.5,7,7,21,17,21,18.5,7);line(10,10,10.5,17,b=1.4);line(14,10,13.5,17,b=1.4)
    elif name=="guide":
        line(12,6,8,4,2,4,2,18,8,18,12,20,16,18,22,18,22,4,16,4,12,6,12,19)
    elif name=="link":
        for arc in (0,180):
            d.arc(coords((4,6.8,14.5,17.3)) if arc else coords((9.5,6.8,20,17.3)),arc-90,arc+90,fill=color,width=2*s)
        line(9,12,15,12);img=img.rotate(43,resample=Image.Resampling.BICUBIC)
    elif name=="model":
        line(2,8,12,3,22,8,12,13,2,8,b=1.7)
        line(2.8,12.5,12,17,21.2,12.5,b=1.7)
        line(2.8,17,12,21.5,21.2,17,b=1.7)
    elif name in ("eye","blind"):
        for sign in (1,-1):
            line(*(a for i in range(21) for a in (2+i,12+sign*6*sin(i*pi/20))))
        disc(color,12,12,3.3)
        if name=="blind":line(4,3,20,21,c=PAPER,b=4);line(3,4,19,22)
    elif name=="chev":
        line(6,9,12,15,18,9,b=2.2)
    elif name=="sync":
        d.arc(coords((3,3,21,21)),42,178,fill=color,width=2*s)
        d.arc(coords((3,3,21,21)),220,360,fill=color,width=2*s)
        line(21,5,21,11,15,11);line(3,19,3,13,9,13)
    elif name=="pulse":
        line(2,12,7,12,10,4,14,20,17,12,22,12)
    elif name=="check":
        line(4,12,10,18,20,6,b=2.5)
    elif name=="dot":
        disc(color,12,12,8)
    elif name=="clear":
        line(6,6,18,18);line(6,18,18,6)
    return img.resize((width,height),Image.Resampling.LANCZOS)


@lru_cache(maxsize=128)
def icon(*args):
    return ImageTk.PhotoImage(art(*args))


@lru_cache(maxsize=36)
def tile(w,h,bg,edge,r):
    return ImageTk.PhotoImage(shape(w,h,bg,edge,r))
