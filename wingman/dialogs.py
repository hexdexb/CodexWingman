from queue import SimpleQueue
import threading
import tkinter as tk
from urllib.parse import urlsplit

from api import request, normalize_base_url
from store import validate_name
from widgets import Button,Field,frame,label,line,face,px,icon,PAPER,INK,SUB,GREEN,RED,BLUE


def friendly(e):
    if isinstance(e,PermissionError):
        return "无法写入配置，请检查文件权限以及文件是否被占用。"
    if isinstance(e,OSError):
        return "无法访问本地配置，请检查目录权限和磁盘空间。"
    if isinstance(e,ValueError) and not isinstance(e,UnicodeError):
        return str(e)
    return "操作未成功，请检查接口和配置后重试。"


class Dialog(tk.Toplevel):
    def __init__(self,parent,title,width,sub=None):
        super().__init__(parent)
        self.withdraw()
        self.work=parent.work
        self.parent=parent
        self.title(title)
        self.resizable(False,False)
        self.transient(parent)
        self.configure(bg=PAPER)
        self.protocol("WM_DELETE_WINDOW",self.close)
        self.bind("<Escape>",lambda e:self.close())
        self.ok=False
        frame(self,width=px(width),height=1).pack()
        main=self.body=frame(self)
        main.pack(fill="both",padx=px(27))
        header=frame(main)
        header.pack(fill="x",pady=(px(19),px(18)))
        label(header,title,21,INK,True).pack(anchor="w")
        if sub:
            label(header,sub,13,SUB).pack(anchor="w",pady=(px(5),0))
            label(header,image=icon("flight",px(102))).place(relx=1,rely=.5,anchor="e")
        line(self)
        self.footer=frame(self)
        self.footer.pack(fill="x",padx=px(27),pady=px(16))

    def show(self):
        self.update_idletasks()
        w,h=self.winfo_reqwidth(),self.winfo_reqheight()
        x=self.parent.winfo_rootx()+(self.parent.winfo_width()-w)//2
        y=self.parent.winfo_rooty()+(self.parent.winfo_height()-h)//2
        self.geometry(f"+{max(self.work.left,min(x,self.work.right-w-12))}+{max(self.work.top,min(y-12,self.work.bottom-h-40))}")
        self.deiconify()
        self.grab_set()
        self.focus_force()

    def close(self):
        self.destroy()
        if isinstance(self.parent,tk.Toplevel) and self.parent.winfo_exists():
            self.parent.grab_set()
            self.parent.focus_set()


def message(parent,title,content,yes="知道了",warn=False,cancel=False):
    d=Dialog(parent,title,452)
    label(d.body,content,14,SUB,justify="left",wraplength=px(392)).pack(anchor="w",pady=(0,px(24)))
    def accept():
        d.ok=True
        d.close()
    b=Button(d.footer,yes,accept,"danger" if warn else "main",w=max(84,30+len(yes)*15))
    b.pack(side="right")
    if cancel:
        Button(d.footer,"取消",d.close,w=76).pack(side="right",padx=px(10))
    d.show()
    if not warn:b.focus_set()
    d.wait_window()
    return d.ok


def confirm(parent,title,content,yes,warn=False):
    return message(parent,title,content,yes,warn,True)


def notice(parent,title,content):
    message(parent,title,content)


def explain(parent):
    notice(parent,"使用说明",
        "1   添加子代理\n填写昵称、接口地址和 API Key。获取模型列表或手动输入模型名称。测试会发送简短的请求，服务商可能计费。\n\n"
        "2   连接 Codex\n首次保存时允许同步。将 EXE 保留在固定位置，完全退出 Codex 后重新打开并新建对话。移动 EXE 后请点击「重新同步」。\n\n"
        "3   在对话里点名\n点击「复制指令」粘贴到 Codex，或直接说“用小蓝只读分析这个项目”。明确要求修改文件时可在项目内写入。\n\n"
        "请只接入你信任的服务。调用时，任务及相关项目内容会发往该服务。密钥由当前 Windows 账户加密保存。")


class Editor(Dialog):
    def __init__(self,app,agent=None):
        self.app=app
        self.agent=a=agent or {}
        self.aid=a.get("id")
        title="编辑子代理" if a else "添加子代理"
        super().__init__(app,title,510,"连接支持 Responses 接口的模型")
        self.busy=False
        self.queue=SimpleQueue()
        self.inputs={}
        for key,title,hint in (
            ("name","昵称","例如  小蓝"),
            ("base_url","接口地址","https://api.example.com/v1"),
            ("key","API Key","留空沿用已保存的密钥" if a else "粘贴服务商提供的密钥"),
            ("model","模型","选择或输入模型名称"),
        ):
            label(self.body,title,14,INK,True).pack(anchor="w",pady=(0,px(6)))
            row=frame(self.body)
            row.pack(fill="x",pady=(0,px(13) if key!="model" else 0))
            if key=="model":
                self.fetch=Button(row,"获取模型",lambda:self.start("fetch"),"soft","sync",112,40)
                self.fetch.pack(side="right",padx=(px(10),0))
            field=Field(row,hint,a.get(key,""),secret=key=="key",choice=key=="model")
            self.inputs[key]=field
            field.pack(side="left",fill="x",expand=True)
            field.entry.bind("<Return>",lambda e:self.start("save"))
        self.inputs["model"].on_empty=lambda:self.start("fetch")
        for n in ("base_url","key"):
            self.inputs[n].var.trace_add("write",lambda *_:self.reset_models())
        status=frame(self.body,height=px(53))
        status.pack(fill="x")
        status.pack_propagate(False)
        self.hint=label(status,"测试会发送简短请求，服务商可能计费。",13,SUB,justify="left",wraplength=px(450))
        self.hint.pack(anchor="w",pady=(px(9),0))
        self.test=Button(self.footer,"测试连接",lambda:self.start("test"),"flat","pulse",105)
        self.test.pack(side="left")
        self.save=Button(self.footer,"保存修改" if a else "测试并保存",lambda:self.start("save"),"main",w=111,h=38)
        self.save.pack(side="right")
        Button(self.footer,"取消",self.close,w=78,h=38).pack(side="right",padx=px(10))
        self.show()
        self.inputs["name"].entry.focus_set()

    def reset_models(self):
        self.inputs["model"].values=[]
        self.hint.config(text="测试会发送简短请求，服务商可能计费。",fg=SUB)

    def lock(self,flag):
        self.busy=flag
        for field in [*self.inputs.values(),self.fetch,self.save,self.test]:
            field.lock(flag)

    def start(self,action):
        if self.busy:return
        values={k:f.var.get().strip() for k,f in self.inputs.items()}
        new_key=values.pop("key")
        agent=self.agent
        try:
            if action=="save":
                validate_name(values["name"],self.app.store.agents,self.aid)
            base=values["base_url"]=normalize_base_url(values["base_url"])
            if not new_key and agent and urlsplit(base).netloc!=urlsplit(agent["base_url"]).netloc:
                raise ValueError("服务地址已更换，请为新服务重新填写密钥。")
            key=new_key or (self.app.store.read_key(agent) if agent else "")
            if not key:raise ValueError("请填写 API Key。")
            if action!="fetch" and not values["model"]:raise ValueError("请选择或输入模型名称。")
            if action=="save" and agent and not new_key and all(agent[k]==values[k] for k in ("model","base_url")):
                self.finish(values,"")
                return
        except ValueError as e:
            self.hint.config(text=friendly(e),fg=RED)
            return
        self.lock(True)
        self.hint.config(text="正在获取模型列表…" if action=="fetch" else "正在测试模型连接…",fg=BLUE)
        def worker():
            try:
                result=request(base,key,None if action=="fetch" else values["model"])
                self.queue.put((result,None))
            except Exception as exc:
                self.queue.put((None,friendly(exc)))
        def poll():
            if self.queue.empty():
                self.after(65,poll)
                return
            result,error=self.queue.get()
            self.lock(False)
            if error:
                self.hint.config(text=error,fg=RED)
                return
            if action=="fetch":
                effective,models=result
                self.inputs["base_url"].var.set(effective)
                model=self.inputs["model"]
                model.values=models
                self.hint.config(text=f"已获取 {len(models)} 个模型，也可直接输入模型名称。",fg=GREEN)
                model.select()
            else:
                values["base_url"]=result
                self.inputs["base_url"].var.set(result)
                self.hint.config(text="连接成功，模型已响应。",fg=GREEN)
                if action=="save":self.finish(values,new_key)
        threading.Thread(target=worker,daemon=True).start()
        self.after(65,poll)

    def finish(self,values,new_key):
        message="已保存，请重启 Codex 并新建对话" if values["name"]!=self.agent.get("name") else "修改已保存，下次调用时生效"
        if self.app.save(self,message,fields=values,aid=self.aid,key=new_key):
            self.close()
