"""API keys are bound to the current Windows account, never to the executable."""
import ctypes as ct
from ctypes import wintypes as wt


class Blob(ct.Structure):
    _fields_ = [("size", wt.DWORD), ("data", ct.c_void_p)]


def protect(data: bytes, decrypt=False) -> bytes:
    buf = ct.create_string_buffer(data)
    src = Blob(len(data), ct.addressof(buf))
    dst = Blob()
    api = ct.windll.crypt32
    transform = api.CryptUnprotectData if decrypt else api.CryptProtectData
    if not transform(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
        raise ValueError("无法读取密钥，请在当前 Windows 账户重新填写。" if decrypt else "Windows 加密失败，未保存密钥。")
    try:
        return ct.string_at(dst.data, dst.size)
    finally:
        ct.memset(dst.data, 0, dst.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(dst.data))
