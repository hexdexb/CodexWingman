import tkinter as tk
from tkinter import font
from functools import lru_cache
from art import PAPER, BG, INK, SUB, LINE, BLUE, MUTE, RED, GREEN, icon, tile

SCALE=1


def px(n):
    return round(n*SCALE)


@lru_cache(maxsize=64)
def face(size=14, bold=False, latin=False):
    return font.Font(family="Segoe UI" if latin else "Microsoft YaHei UI",
                     size=-px(size),weight="bold" if bold else "normal")


def label(parent,text="",size=14,color=INK,bold=False,latin=False,**kw):
    item=tk.Label(parent,text=text,font=face(size,bold,latin),fg=color,bg=parent["bg"],
                  bd=0,highlightthickness=0,padx=0,pady=0,**kw)
    item.picture=kw.get("image")
    return item


def frame(parent,bg=None,**kwargs):
    return tk.Frame(parent,bg=bg or parent["bg"],**kwargs)


def line(parent):
    frame(parent,LINE,height=1).pack(fill="x")


def fitted(text,width,f):
    if f.measure(text)<=width:
        return text
    a,b=0,len(text)
    while a<b:
        m=(a+b+1)//2
        if f.measure(text[:m]+"…")<=width:a=m
        else:b=m-1
    return text[:a]+"…"


class Panel(tk.Canvas):
    def __init__(self,parent,w=1,h=1,r=12,fill=PAPER,edge=LINE):
        super().__init__(parent,bg=parent["bg"],width=px(w),height=px(h),bd=0,highlightthickness=0)
        self.fill,self.edge,self.r=fill,edge,px(r)
        self.bind("<Configure>",self.render)

    def render(self,event=None):
        w,h=self.winfo_width(),self.winfo_height()
        if min(w,h)<2:return
        self.delete("panel")
        self.surface=tile(w,h,self.fill,self.edge,self.r)
        self.create_image(0,0,image=self.surface,anchor="nw",tags="panel")
        self.tag_lower("panel")


class Button(tk.Canvas):
    styles={
        "main":(BLUE,"#1553d3",PAPER,None),
        "soft":("#edf4ff","#dceaff","#205ed7",None),
        "ghost":(PAPER,"#eef3fa","#425674",None),
        "flat":(PAPER,"#edf4ff",BLUE,None),
        "warn":(PAPER,"#fff0f1",RED,None),
        "danger":(RED,"#b52f3b",PAPER,None),
        "line":(PAPER,"#f4f7fc",INK,LINE)
    }
    def __init__(self,parent,title,fn,kind="line",glyph=None,w=None,h=36,size=14):
        self.fn,self.title,self.glyph,self.kind=fn,title,glyph,kind
        self.f=face(size,kind in ("main","danger"))
        self.sz=px(17 if size>=14 else 16)
        self.gap=px(7) if title and glyph else 0
        width=px(w) if w else self.f.measure(title)+self.gap+(self.sz if glyph else 0)+px(26)
        super().__init__(parent,bg=parent["bg"],width=width,height=px(h),bd=0,highlightthickness=0,
                         takefocus=True,cursor="hand2")
        self.hot=self.pressed=self.busy=False
        self.bind("<Configure>",self.draw)
        self.bind("<FocusIn>",self.draw)
        self.bind("<FocusOut>",self.draw)
        self.bind("<Enter>",lambda e:self.hover(True))
        self.bind("<Leave>",lambda e:self.hover(False))
        self.bind("<ButtonPress-1>",self.press)
        self.bind("<ButtonRelease-1>",self.release)
        self.bind("<space>",self.invoke)
        self.bind("<Return>",self.invoke)

    def press(self,event):
        if not self.busy:
            self.pressed=True
            self.draw()

    def release(self,event):
        invoke=self.pressed and 0<=event.x<self.winfo_width() and 0<=event.y<self.winfo_height()
        self.pressed=False
        self.draw()
        if invoke:self.invoke()

    def invoke(self,event=None):
        if not self.busy:self.fn()
        return "break"

    def hover(self,value):
        self.hot=value
        self.draw()

    def lock(self,busy):
        self.busy=busy
        self.configure(cursor="arrow" if busy else "hand2",takefocus=not busy)
        self.draw()

    def draw(self,event=None):
        self.delete("all")
        w,h=self.winfo_width(),self.winfo_height()
        if min(w,h)<2:return
        bg,hover,fg,edge=self.styles[self.kind]
        if self.hot or self.pressed:bg=hover
        if self.busy:bg,fg="#f1f4f9",MUTE
        if self.focus_get()==self:edge="#7cadff"
        self.pic=tile(w,h,bg,edge,px(8))
        self.create_image(0,0,image=self.pic,anchor="nw")
        width=self.f.measure(self.title)+self.gap+(self.sz if self.glyph else 0)
        x=(w-width)//2
        y=h//2+int(self.pressed)
        if self.glyph:
            self.symbol=icon(self.glyph,self.sz,fg)
            self.create_image(x,y,image=self.symbol,anchor="w")
            x+=self.sz+self.gap
        if self.title:self.create_text(x,y,text=self.title,fill=fg,font=self.f,anchor="w")


class Field(Panel):
    def __init__(self,parent,hint="",value="",secret=False,search=False,choice=False,w=200):
        super().__init__(parent,w,36 if search else 40,r=8,edge="#d3ddec")
        self.var=tk.StringVar(value=value)
        self.hint=hint
        self.values=[]
        self.popup=None
        inner=frame(self,PAPER)
        inner.place(x=px(6),rely=.5,relwidth=1,width=-px(12),anchor="w",height=px(30))
        self.side=None
        if search:
            label(inner,image=icon("search",px(17),MUTE)).pack(side="left",padx=(px(5),px(7)))
            self.side=Button(inner,"",lambda:self.var.set(""),"ghost","clear",29,29)
        elif secret:
            self.side=Button(inner,"",self.toggle,"ghost","eye",29,29)
            self.side.pack(side="right")
        elif choice:
            self.side=Button(inner,"",self.select,"ghost","chev",29,29)
            self.side.pack(side="right")
        self.entry=tk.Entry(inner,relief="flat",font=face(14),bg=PAPER,fg=INK,textvariable=self.var,
                            selectbackground=BLUE,selectforeground=PAPER,insertbackground=BLUE,
                            show="•" if secret else "",highlightthickness=0,bd=0)
        self.entry.pack(side="left",fill="both",expand=True,padx=(0 if search else px(7),px(3)))
        self.note=label(self.entry,hint,14,MUTE,cursor="xterm")
        self.note.bind("<Button-1>",lambda e:self.entry.focus_set())
        self.entry.bind("<FocusIn>",lambda e:self.active(True))
        self.entry.bind("<FocusOut>",lambda e:self.active(False))
        if choice:self.entry.bind("<Down>",lambda e:self.select())
        self.var.trace_add("write",lambda *_:self.placeholder(search))
        self.placeholder(search)

    def placeholder(self,search=False):
        empty=not self.var.get()
        if empty and self.focus_get()!=self.entry:self.note.place(x=0,rely=.5,anchor="w")
        else:self.note.place_forget()
        if search:
            if empty:self.side.pack_forget()
            elif not self.side.winfo_manager():self.side.pack(side="right",before=self.entry)

    def active(self,on):
        self.edge=BLUE if on else "#d3ddec"
        if on:self.note.place_forget()
        elif not self.var.get():self.note.place(x=0,rely=.5,anchor="w")
        self.render()

    def toggle(self):
        hidden=bool(self.entry["show"])
        self.entry.config(show="" if hidden else "•")
        self.side.glyph="blind" if hidden else "eye"
        self.side.draw()

    def select(self):
        if not self.values:
            self.entry.focus_set()
            if hasattr(self,"on_empty"):self.on_empty()
            return
        if self.popup and self.popup.winfo_exists():return
        pop=self.popup=tk.Toplevel(self)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.transient(self.winfo_toplevel())
        pop.configure(bg=LINE)
        bar=tk.Scrollbar(pop,relief="flat",bd=0,width=px(12))
        box=tk.Listbox(pop,font=face(14),height=min(7,len(self.values)),relief="flat",
                       activestyle="none",selectbackground="#e4efff",selectforeground=BLUE,
                       fg=INK,highlightthickness=0,bd=0,yscrollcommand=bar.set)
        for text in self.values:box.insert("end","  "+text)
        bar.configure(command=box.yview)
        if len(self.values)>7:bar.pack(side="right",fill="y",pady=1,padx=1)
        box.pack(fill="both",expand=True,padx=1,pady=1)
        pop.update_idletasks()
        x,y=self.winfo_rootx(),self.winfo_rooty()+self.winfo_height()+px(3)
        if y+pop.winfo_reqheight()>self.winfo_screenheight()-px(40):
            y=self.winfo_rooty()-pop.winfo_reqheight()-px(3)
        pop.geometry(f"{self.winfo_width()}x{pop.winfo_reqheight()}+{x}+{max(0,y)}")
        def close(event=None,accept=False):
            if accept and box.curselection():self.var.set(self.values[box.curselection()[0]])
            pop.destroy()
            self.winfo_toplevel().grab_set()
            self.entry.focus_set()
            return "break"
        def motion(e):
            box.selection_clear(0,"end")
            box.selection_set(box.nearest(e.y))
        def outside(e):
            if e.widget==pop:close()
        box.bind("<Motion>",motion)
        box.bind("<ButtonRelease-1>",lambda e:close(e,True))
        box.bind("<Return>",lambda e:close(e,True))
        pop.bind("<Button-1>",outside)
        pop.bind("<Escape>",close)
        pop.deiconify()
        pop.grab_set()
        box.focus_force()
        box.selection_set(0)
        return "break"

    def lock(self,locked):
        self.entry.config(state="disabled" if locked else "normal",disabledbackground=PAPER,disabledforeground=SUB)
        if self.side:self.side.lock(locked)
