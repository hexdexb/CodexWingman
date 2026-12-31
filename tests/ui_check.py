import sys
import subprocess
import traceback
import time
from verify import isolated,BASE,KEY,MOCK_NAMES,AgentStore
import gui,dialogs
from PIL import ImageGrab
import tkinter as tk
from widgets import Button

def scan(w):
    for x in w.winfo_children():
        yield x
        yield from scan(x)

def check(scale):
    shots=BASE/"screens"
    shots.mkdir(exist_ok=True)
    with isolated() as (root,url,seen):
        app=gui.App(scale)
        errors=[]
        def onerror(t,v,tb):
            traceback.print_exception(t,v,tb)
            errors.append(str(v))
        app.report_callback_exception=onerror
        def wait(cond=lambda: True,delay=.13):
            deadline=time.time()+8
            start=time.time()
            while True:
                app.update()
                if errors: raise AssertionError(errors)
                if time.time()-start>delay and cond(): return
                if time.time()>deadline:raise TimeoutError()
                time.sleep(.02)
        def shot(w,name):
            wait()
            print(name,w.winfo_width(),w.winfo_height(),flush=True)
            p=w.winfo_id()
            img=ImageGrab.grab(window=p)
            img.save(shots/f'{int(100*scale)}-{name}.png')
        def click_modal(title):
            for item in scan(app):
                if isinstance(item,Button) and item.title==title and type(item.winfo_toplevel())==dialogs.Dialog and item.winfo_toplevel().winfo_ismapped():
                    item.invoke()
                    return
            app.after(75,click_modal,title)
        try:
            shot(app,'empty')
            app.add.event_generate("<ButtonPress-1>",x=10,y=10)
            app.add.event_generate("<ButtonRelease-1>",x=10,y=10)
            d=app.dialog
            shot(d,'add')
            assert d.winfo_rooty()+d.winfo_height()<=app.work.bottom
            d.inputs["name"].var.set("代码助手")
            d.inputs["base_url"].var.set(url)
            d.inputs["key"].var.set("bad")
            d.fetch.invoke()
            wait(lambda:not d.busy)
            assert '401' in d.hint['text']
            d.inputs["key"].var.set(KEY)
            d.inputs["key"].side.invoke()
            assert d.inputs["key"].entry["show"]==""
            d.inputs["key"].side.invoke()
            d.fetch.invoke()
            wait(lambda:not d.busy)
            field=d.inputs['model']
            assert field.values==MOCK_NAMES and field.popup.winfo_exists()
            box=next(w for w in scan(field.popup) if isinstance(w,tk.Listbox))
            box.event_generate('<Return>')
            wait()
            assert field.var.get()==MOCK_NAMES[0] and d.inputs["base_url"].var.get()==url+'/v1'
            app.after(200,click_modal,'取消')
            d.save.invoke()
            wait(lambda:not d.busy)
            assert d.winfo_exists() and not AgentStore().list_agents()
            app.after(200,click_modal,'允许并保存')
            d.save.invoke()
            wait(lambda:not d.winfo_exists())
            assert app.store.synced()
            app.add.invoke()
            d=app.dialog
            d.inputs["name"].var.set("代码助手")
            d.save.invoke()
            assert '同名' in d.hint['text']
            d.close()
            edit=next(b for b in scan(app.rows) if isinstance(b,Button) and b.title=="编辑")
            edit.event_generate("<ButtonPress-1>",x=12,y=12)
            edit.event_generate("<ButtonRelease-1>",x=12,y=12)
            d=app.dialog
            shot(d,"edit")
            d.inputs['model'].var.set("failed")
            d.save.invoke()
            wait(lambda:not d.busy)
            assert d.winfo_exists() and app.store.agents[0]['model']==MOCK_NAMES[0]
            d.inputs['model'].var.set(MOCK_NAMES[1])
            d.save.invoke()
            wait(lambda:not d.winfo_exists())
            assert app.store.read_key(app.store.agents[0])==KEY
            assert AgentStore().agents[0]["model"]==MOCK_NAMES[1]
            app.after(125,click_modal,"删除")
            app.remove(app.store.agents[0])
            assert not AgentStore().agents
            print('PASS controls, auth cancel, add, duplicate, edit, delete',flush=True)
            examples=[('代码助手','gpt-5.2-codex','https://api.example.com/v1'),('文档小帮手','deepseek-chat','https://models.example.com/v1'),('架构顾问','qwen3-coder','https://models.example.com/v1'),('测试工程师','gpt-5-mini','https://api.example.com/v1')]
            for name,model,base in examples:
                app.store.commit(fields=dict(name=name,model=model,base_url=base),key=KEY)
            if app.toast_job:
                app.after_cancel(app.toast_job)
                app.toast_job=None
                app.message.destroy()
            app.refresh()
            wait()
            app.search.var.set("deepseek")
            wait()
            assert len(app.rows.winfo_children())==1
            app.search.var.set("")
            shot(app,'list')
            app.edit(app.store.agents[0])
            shot(app.dialog,'example')
            app.dialog.close()
            if scale==1:
                app.geometry('720x450')
                wait()
                assert app.bar.winfo_ismapped()
                shot(app,'small')
                app.geometry('956x660')
                wait()
                assert not app.bar.winfo_ismapped()
            print("PASS scale",scale,'search and rendering',flush=True)
        finally:app.destroy()

if __name__=='__main__':
    if len(sys.argv)>1:check(float(sys.argv[1]))
    else:
        for s in ('1','1.25','1.5'):
            subprocess.run([sys.executable,'-B','-X','utf8',__file__,s],timeout=45,check=True)
