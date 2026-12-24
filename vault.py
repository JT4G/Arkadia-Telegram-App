"""Windows current-user DPAPI encrypted bot vault. No plaintext disk fallback."""
import ctypes
import json
import os
import sys
from ctypes import wintypes
from pathlib import Path


class VaultError(Exception):
    pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data, protect):
    if sys.platform != "win32":
        raise VaultError("Secure token storage is available only on Windows.")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    blob_ptr = ctypes.POINTER(DATA_BLOB)
    crypt.CryptProtectData.argtypes = [blob_ptr,wintypes.LPCWSTR,blob_ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,blob_ptr]
    crypt.CryptProtectData.restype = wintypes.BOOL
    crypt.CryptUnprotectData.argtypes = [blob_ptr,ctypes.c_void_p,blob_ptr,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,blob_ptr]
    crypt.CryptUnprotectData.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    inp = DATA_BLOB(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)))
    out = DATA_BLOB()
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    label = "Arkadia Telegram App" if protect else None
    if not fn(ctypes.byref(inp),label,None,None,None,1,ctypes.byref(out)):
        raise VaultError(f"Windows credential encryption failed (error {ctypes.get_last_error()}).")
    try:
        return ctypes.string_at(out.pbData,out.cbData)
    finally:
        kernel.LocalFree(ctypes.cast(out.pbData,ctypes.c_void_p))


def protect(data):
    return _dpapi(data,True)


def unprotect(data):
    return _dpapi(data,False)


class BotVault:
    def __init__(self, path=None, encrypt=protect, decrypt=unprotect):
        self.path = Path(path) if path else Path(os.environ.get("LOCALAPPDATA",Path.home()))/"Arkadia"/"TelegramApp"/"bots.dat"
        self.encrypt = encrypt
        self.decrypt = decrypt

    def load(self):
        if not self.path.exists():
            return []
        try:
            data=json.loads(self.decrypt(self.path.read_bytes()))
            if data.get("version")!=1 or not isinstance(data.get("bots"),list):
                raise ValueError("Invalid vault")
            for bot in data["bots"]:
                if not isinstance(bot,dict) or not isinstance(bot.get("token"),str) or not isinstance(bot.get("info"),dict):
                    raise ValueError("Invalid bot record")
            return data["bots"]
        except Exception:
            raise VaultError("The saved bot vault could not be unlocked. It has not been modified.") from None

    def save(self, bots):
        try:
            data=json.dumps({"version":1,"bots":bots},ensure_ascii=False,allow_nan=False).encode("utf-8")
            encrypted=self.encrypt(data)
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix(".tmp")
            with tmp.open("wb") as f:
                f.write(encrypted)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp,self.path)
        except VaultError:
            raise
        except Exception:
            raise VaultError("Could not save the encrypted bot vault.") from None
