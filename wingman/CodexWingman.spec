# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.win32.versioninfo import (VSVersionInfo, FixedFileInfo, StringFileInfo, StringTable,
    StringStruct, VarFileInfo, VarStruct)
info = {"ProductName":"CodexWingman","FileDescription":"CodexWingman 子代理管理器",
        "ProductVersion":"3.0.0","FileVersion":"3.0.0","OriginalFilename":"CodexWingman.exe",
        "InternalName":"CodexWingman"}
version=VSVersionInfo(ffi=FixedFileInfo(filevers=(3,0,0,0),prodvers=(3,0,0,0),flags=0,OS=0x40004,fileType=1),
                      kids=[StringFileInfo([StringTable("080404B0",[StringStruct(k,v) for k,v in info.items()])]),
                            VarFileInfo([VarStruct("Translation",[2052,1200])])])
a=Analysis(["gui.py"], datas=[("wing.ico",".")], excludes=["numpy","matplotlib","pandas","scipy","unittest"])
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name="CodexWingman",console=False,
        icon="wing.ico",version=version,upx=False,strip=False,debug=False)
