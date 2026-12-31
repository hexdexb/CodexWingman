"""Release check against the stand-alone binary, with only an isolated data directory."""
import ctypes as c
from ctypes import wintypes as w
import subprocess, sys, time, shutil
from pathlib import Path
from unittest.mock import patch
from verify import BASE, AgentStore, isolated, KEY
from PIL import ImageGrab
import pefile
from PyInstaller.archive.readers import CArchiveReader

u,k=c.windll.user32,c.windll.kernel32
u.SetProcessDPIAware()
k.OpenProcess.restype=w.HANDLE
k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
k.CloseHandle.argtypes=[w.HANDLE]
screens=BASE/'screens'
screens.mkdir(exist_ok=True)

def find(path,title,wait=15):
    found=[]
    @c.WINFUNCTYPE(w.BOOL, w.HWND,w.LPARAM)
    def match(handle,_):
        if not u.IsWindowVisible(handle):return True
        name=c.create_unicode_buffer(256)
        u.GetWindowTextW(handle,name,len(name))
        if name.value!=title:return True
        pid=w.DWORD()
        u.GetWindowThreadProcessId(handle,c.byref(pid))
        h=k.OpenProcess(0x1000,False,pid)
        if h:
            buf=c.create_unicode_buffer(2048)
            n=w.DWORD(len(buf))
            if k.QueryFullProcessImageNameW(h,0,buf,c.byref(n)) and Path(buf.value)==path:
                found.append(handle)
            k.CloseHandle(h)
        return True
    end=time.time()+wait
    while time.time()<end:
        u.EnumWindows(match,0)
        if found:
            time.sleep(.55)
            return found[0]
        time.sleep(.13)
    raise RuntimeError("did not see window "+title)


def capture(win,name):
    rect=w.RECT()
    u.GetClientRect(win,c.byref(rect))
    p=w.POINT(0,0)
    u.ClientToScreen(win,c.byref(p))
    outer=w.RECT()
    u.GetWindowRect(win,c.byref(outer))
    img=ImageGrab.grab(window=win)
    if img.width>rect.right:
        x,y=p.x-outer.left,p.y-outer.top
        img=img.crop((x,y,x+rect.right,y+rect.bottom))
    print('captured',name,img.size,flush=True)
    img.save(screens/(name+'.png'))
    assert img.width>=400 and len(img.getcolors(1000000))>100
    return rect.right,rect.bottom

def key(win,vk):
    # Direct keyboard messages only to our isolated test process. No global input.
    cpress=1 | (u.MapVirtualKeyW(vk,0)<<16)
    u.PostMessageW(win,0x100,vk,cpress)
    time.sleep(.075)
    u.PostMessageW(win,0x101,vk,cpress|0xc0000000)
    time.sleep(.13)


def invoke(win,x,y):
    base=u.GetWindow(win,5) # GW_CHILD, Tk main widget
    u.PostMessageW(base,7,0,0)
    time.sleep(.1)
    for i in range(11):
        key(base,9)
        shot=ImageGrab.grab(window=base)
        mask=shot.convert("RGB")
        startx=max(0,int(x-92))
        starty=max(0,int(y-35))
        target=mask.crop((startx,starty,int(x+92),int(y+35)))
        marks=sum(n for n,color in target.getcolors(999999) if color==(124,173,255))
        print('tab',i+1,'target focus pixels',marks,flush=True)
        if i==0:shot.save(screens/("kbd-focus-"+str(y)+".png"))
        if marks>140:
            key(base,13)
            return True
    return False

def close(win):
    if win and u.IsWindow(win):
        u.PostMessageW(win,0x10,0,0)
        time.sleep(.27)

def run(program,filled):
    proc=subprocess.Popen([str(program)],cwd=program.parent)
    win=dlg=None
    try:
        win=find(program,"CodexWingman",30)
        width,height=capture(win,"exe-main" if filled else "exe-empty")
        dpi=u.GetDpiForWindow(win)/96
        x,y=(width-166*dpi,213*dpi) if filled else (width-101*dpi,40*dpi)
        if invoke(win,x,y):
            try:dlg=find(program,'编辑子代理' if filled else '添加子代理',3)
            except RuntimeError:pass
        if dlg:
            capture(dlg,'exe-edit' if filled else 'exe-add')
        else:
            print("Could not focus the target button",filled,flush=True)
        return bool(dlg)
    finally:
        close(dlg)
        close(win)
        proc.wait(12)
        assert proc.returncode==0

def verify_gui(exe):
    with pefile.PE(str(exe)) as pe:
        assert pe.FILE_HEADER.Machine==0x8664 and pe.OPTIONAL_HEADER.Subsystem==2
        assert {3,14,16} <= {x.id for x in pe.DIRECTORY_ENTRY_RESOURCE.entries}
    files=CArchiveReader(str(exe)).toc
    assert any('tk86t.dll' in f for f in files)
    assert any('python313.dll' in f for f in files)
    assert not any('keyfile_reader' in f or 'agents.json' in f for f in files)
    print('PASS amd64 Windows GUI, Python, Tk, version, icon. Size:',exe.stat().st_size,flush=True)
    with isolated() as (root,url,seen):
        program=root/'中文 应用'/'CodexWingman.exe'
        program.parent.mkdir()
        shutil.copy2(exe,program)
        add=run(program,False)
        assert not AgentStore().path.exists() and not AgentStore().cfg.exists()
        examples=[('代码助手','gpt-5.2-codex','https://api.example.com/v1'),('文档小帮手','deepseek-chat','https://models.example.com/v1'),('架构顾问','qwen3-coder','https://models.example.com/v1'),('测试工程师','gpt-5-mini','https://api.example.com/v1')]
        with patch.object(sys,'executable',str(program)),patch.object(sys,'frozen',True,create=True):
            st=AgentStore()
            for name,model,base in examples:
                st.commit(fields=dict(name=name,model=model,base_url=base),key=KEY,consent=True)
            assert st.synced()
        edit=run(program,True)
        assert not seen
        assert add and edit
    print("PASS EXE isolated clean start, main list, add and edit dialogs",flush=True)

if __name__=="__main__":
    verify_gui(Path(sys.argv[1]).resolve())
