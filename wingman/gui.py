"""Entry point for the desktop UI and console-free MCP transport."""
import sys

if __name__ == "__main__" and sys.argv[1:]:
    if sys.argv[1:] == ["--mcp-server"]:
        import mcp_server
        mcp_server.main()
        sys.exit(0)
    sys.exit(2)

import ctypes as ct
from ctypes import wintypes
import tkinter as tk
from tkinter import ttk
from pathlib import Path
import widgets as ui
from widgets import (Button, Field, Panel, frame, label, px, line, face, fitted,
                     INK, PAPER, BG, LINE, BLUE, MUTE, GREEN, RED, SUB, icon, tile)
from store import AgentStore, VERSION
from mcp_server import find_codex
from dialogs import Editor, confirm, notice, explain, friendly


def center(win,parent=None,w=None,h=None):
    win.update_idletasks()
    wa=win.work if parent is None else parent.work
    width=w or win.winfo_reqwidth()
    height=h or win.winfo_reqheight()
    x,y=(wa.left+wa.right)//2,(wa.top+wa.bottom)//2
    if parent:
        x=parent.winfo_rootx()+parent.winfo_width()//2
        y=parent.winfo_rooty()+parent.winfo_height()//2
    x=max(wa.left,min(wa.right-width-px(8),x-width//2))
    y=max(wa.top,min(wa.bottom-height-42,y-height//2-18))
    win.geometry(f"{width}x{height}+{x}+{y}")
    win.deiconify()


class App(tk.Tk):
    def __init__(self,scale=None):
        if sys.platform=="win32":
            ct.windll.user32.SetProcessDPIAware()
            ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Wingman.CodexWingman.Desktop")
        super().__init__()
        self.withdraw()
        self.title("CodexWingman")
        self.iconbitmap(default=str(Path(__file__).with_name("wing.ico")))
        self.configure(bg=BG)
        self.work=wintypes.RECT()
        ct.windll.user32.SystemParametersInfoW(48,0,ct.byref(self.work),0)
        avail_w=self.work.right-self.work.left-32
        avail_h=self.work.bottom-self.work.top-56
        ui.SCALE=min(scale or ct.windll.user32.GetDpiForSystem()/96,avail_w/730,avail_h/520)
        self.minsize(px(720),px(450))
        self.dialog=None
        self.store=None
        self.toast_job=None
        self._header()
        self._footer()
        self._content()
        self.bind("<Control-n>",lambda e:self.edit())
        self.bind("<Control-f>",lambda e:self.search.entry.focus_set())
        self.bind("<F5>",lambda e:self.refresh())
        self.refresh()
        center(self,w=min(px(956),avail_w),h=min(px(660),avail_h))

    def _header(self):
        row=frame(self,PAPER,height=px(80))
        row.pack(fill="x")
        row.pack_propagate(False)
        label(row,image=icon("logo",px(40))).pack(side="left",padx=(px(32),px(11)))
        label(row,"CodexWingman",23,INK,True,True).pack(side="left")
        self.add=Button(row,"添加子代理",self.edit,"main","plus",141,40,15)
        self.add.pack(side="right",padx=(px(17),px(32)))
        Button(row,"使用说明",lambda:explain(self),"ghost","guide",111).pack(side="right")
        line(self)

    def _footer(self):
        row=frame(self,PAPER,height=px(46))
        row.pack(side="bottom",fill="x")
        row.pack_propagate(False)
        frame(self,LINE,height=1).pack(side="bottom",fill="x")
        self.cli=label(row,size=13,color=SUB,compound="left")
        self.cli.pack(side="left",padx=(px(32),px(24)))
        self.state_text=label(row,size=13,color=SUB,compound="left")
        self.state_text.pack(side="left")
        label(row,"v"+VERSION,13,SUB,latin=True).pack(side="right",padx=(px(17),px(32)))
        self.sync=Button(row,"重新同步",self.resync,"ghost","sync",98,30,13)

    def _content(self):
        outer=frame(self)
        outer.pack(fill="both",expand=True,padx=px(32),pady=(0,px(24)))
        title=frame(outer,height=px(84))
        title.pack(fill="x")
        title.pack_propagate(False)
        label(title,"我的子代理",21,INK,True).pack(side="left")
        self.count=label(title,size=14,color=SUB)
        self.count.pack(side="left",padx=px(10),pady=(px(4),0))
        self.search=Field(title,"搜索昵称或模型",search=True,w=228)
        self.search.var.trace_add("write",lambda *_:self.draw_list())
        self.body=frame(outer)
        self.body.pack(fill="both",expand=True)
        self.canvas=tk.Canvas(self.body,bd=0,bg=BG,highlightthickness=0,yscrollincrement=px(26))
        self.bar=ttk.Scrollbar(self.body,command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.rows=frame(self.canvas)
        self.inner=self.canvas.create_window(0,0,window=self.rows,anchor="nw")
        self.rows.bind("<Configure>",self.reflow)
        self.canvas.bind("<Configure>",self.reflow)
        self.bind("<MouseWheel>",lambda e:self.canvas.yview_scroll(-int(e.delta/120)*3,"units") if self.bar.winfo_ismapped() else None)
        self.empty=None

    def reflow(self,event=None):
        w=self.canvas.winfo_width()
        h=self.rows.winfo_reqheight()
        self.canvas.itemconfig(self.inner,width=w)
        self.canvas.config(scrollregion=(0,0,w,h))
        if h>self.canvas.winfo_height():
            if not self.bar.winfo_manager():
                self.bar.pack(side="right",fill="y",before=self.canvas,padx=(px(7),0))
        elif self.bar.winfo_manager():
            self.bar.pack_forget()
            self.canvas.yview_moveto(0)

    def refresh(self):
        present=bool(find_codex())
        self.cli.picture=icon("dot",px(12),GREEN if present else RED)
        self.cli.config(text="  Codex 已检测到" if present else "  未找到 Codex",image=self.cli.picture)
        self.error=""
        try:
            self.store=AgentStore()
        except (OSError,ValueError) as exc:
            self.store=None
            self.error=friendly(exc)
        self.add.lock(not self.store)
        try:
            synced=self.store and self.store.synced()
            info="配置已同步" if synced else ("配置待同步" if self.store and self.store.agents else "等待首次同步")
            hue=GREEN if synced else "#d99316"
        except (ValueError,OSError):
            info,hue="配置异常，请重新同步",RED
        if self.error:
            info,hue="无法读取配置",RED
        self.state_text.picture=icon("dot",px(12),hue)
        self.state_text.config(text="  "+info,image=self.state_text.picture)
        if self.store and (self.store.agents or self.store.approved):
            self.sync.pack(side="right")
        else:
            self.sync.pack_forget()
        self.search.var.set("")
        if self.store and self.store.agents:
            self.search.pack(side="right")
        else:
            self.search.pack_forget()

    def draw_list(self):
        agents=self.store.agents if self.store else []
        self.count.config(text=f"共 {len(agents)} 个" if agents else "")
        query=self.search.var.get().strip().casefold()
        items=[(i,a) for i,a in enumerate(agents) if query in (a["name"]+" "+a["model"]).casefold()]
        if self.empty:
            self.empty.destroy()
            self.empty=None
        for w in self.rows.winfo_children():w.destroy()
        if not items:
            self.bar.pack_forget()
            self.canvas.pack_forget()
            self.empty=Panel(self.body,r=15)
            self.empty.pack(fill="both",expand=True)
            f=frame(self.empty,PAPER)
            f.place(relx=.5,rely=.48,anchor="center")
            if self.error:
                label(f,"读取失败",20,INK,True).pack()
                label(f,self.error,14,SUB,wraplength=px(510)).pack(pady=px(14))
                Button(f,"重试",self.refresh,"main","sync").pack()
            elif query:
                label(f,"没有找到匹配的子代理",18,INK,True).pack(pady=px(12))
                Button(f,"清空搜索",lambda:self.search.var.set(""),"soft").pack()
            else:
                art=label(f,image=icon("flight",px(314)))
                art.pack(pady=(0,px(13)))
                label(f,"添加你的第一个子代理",21,INK,True).pack()
                label(f,"接入支持 Responses 的模型，就能在 Codex 里用昵称调用。",14,SUB).pack(pady=(px(9),px(23)))
                Button(f,"添加子代理",self.edit,"main","plus",147,41,15).pack()
                def resize(e):
                    art.picture=icon("flight",max(px(130),min(px(314),int((e.height-px(154))*2))))
                    art.configure(image=art.picture)
                self.empty.bind("<Configure>",resize,add="+")
            return
        self.canvas.pack(side="left",fill="both",expand=True)
        self.canvas.yview_moveto(0)
        for pos,(i,agent) in enumerate(items):
            self.card(agent,i,pos)

    def card(self,a,i,pos):
        card=Panel(self.rows,h=96,r=13)
        card.pack(fill="x",pady=(px(12) if pos else 0,0))
        avatar=icon("avatar",px(54),BLUE,i%6)
        chain=icon("link",px(15),MUTE)
        model_icon=icon("model",px(14),"#4769ad")
        card.pics=[avatar,chain,model_icon]
        action=frame(card,PAPER)
        action.place(relx=1,x=-px(12),rely=.5,anchor="e")
        Button(action,"复制指令",lambda:self.copy(a),"flat","copy",104,35).pack(side="left")
        frame(action,LINE,width=1,height=px(19)).pack(side="left",padx=px(8))
        Button(action,"编辑",lambda:self.edit(a),"ghost","edit",78,35).pack(side="left")
        Button(action,"删除",lambda:self.remove(a),"warn","trash",78,35).pack(side="left",padx=(px(4),0))
        def draw(e):
            card.delete("item")
            def picture(x,y,photo):
                card.create_image(x,px(y),image=photo,anchor="w",tags="item")
            def text(x,y,t,f,fg):
                card.create_text(x,px(y),anchor="w",text=t,font=f,fill=fg,tags="item")
            picture(px(22),48,avatar)
            left=px(93)
            space=e.width-left-px(321)
            name_font=face(17,True)
            name=fitted(a["name"],space-px(114),name_font)
            text(left,34,name,name_font,INK)
            tx=left+name_font.measure(name)+px(13)
            tf=face(13,False,True)
            model=fitted(a["model"],min(px(235),space-(tx-left)-px(38)),tf)
            card.tag=tile(tf.measure(model)+px(37),px(24),"#eef4ff",None,px(6))
            picture(tx,34,card.tag)
            picture(tx+px(8),34,model_icon)
            text(tx+px(27),34,model,tf,"#325ca6")
            picture(left,64,chain)
            text(left+px(21),64,fitted(a["base_url"],space-px(23),face(14,False,True)),face(14,False,True),SUB)
        card.bind("<Configure>",draw,add="+")

    def copy(self,a):
        self.clipboard_clear()
        self.clipboard_append(f"请用「{a['name']}」只读分析当前项目，概括项目结构和主要功能。")
        self.toast("调用指令已复制，可粘贴到 Codex")

    def toast(self,text):
        if self.toast_job:
            self.after_cancel(self.toast_job)
            self.message.destroy()
        self.message=Panel(self,w=min(650,len(text)*15+66),h=42,r=10,fill=INK,edge=None)
        self.message.place(relx=.5,rely=1,y=-px(68),anchor="s")
        self.message.create_text(px(min(650,len(text)*15+66))//2,px(21),text=text,font=face(14),fill=PAPER)
        def dismiss():
            self.toast_job=None
            self.message.destroy()
        self.toast_job=self.after(3600,dismiss)

    def edit(self,agent=None):
        if self.store:
            self.dialog=Editor(self,agent)

    def remove(self,agent):
        if confirm(self,"删除子代理",f"确定删除「{agent['name']}」吗？\n\n本地密钥及对应的调用规则将一并移除。其他子代理不受影响。","删除",True):
            self.save(self,"子代理已删除",aid=agent["id"])

    def resync(self):
        self.save(self,"Codex 配置已同步")

    def save(self,parent,message,**changes):
        if not self.store.approved:
            if not confirm(parent,"允许同步到 Codex？",
                "首次保存将备份并更新 Codex 的 config.toml 和 AGENTS.md，注册本程序和子代理昵称。以后添加、修改和删除会自动同步。\n\n配置目录\n"+str(self.store.main)+"\n\n请将此 EXE 保存在固定位置。","允许并保存"):
                return False
        try:
            self.store.commit(**changes,consent=True)
        except (ValueError,OSError) as exc:
            notice(parent,"保存失败",friendly(exc))
            return False
        self.refresh()
        self.toast(message)
        return True


if __name__=="__main__":
    App().mainloop()
