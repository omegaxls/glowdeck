"""GlowDeck — Windows genel kısayolları (RegisterHotKey) arka plan iş parçacığı.

Kullanım:
    hk = GlobalHotkeys([("guc", MOD_CONTROL | MOD_ALT, 0x4C), ...], callback=..., log_cb=...)
    hk.start()
    ...
    hk.durdur()

Kayıt başarısız olan kısayollar (başka bir uygulama kullanıyorsa) sessizce atlanır ve
log_cb ile bildirilir; uygulamanın geri kalanı etkilenmez.
"""
from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32

_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
_user32.UnregisterHotKey.restype = wintypes.BOOL
_user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
_user32.GetMessageW.restype = ctypes.c_int
_user32.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_user32.PostThreadMessageW.restype = wintypes.BOOL
_kernel32.GetCurrentThreadId.restype = wintypes.DWORD


class GlobalHotkeys(threading.Thread):
    """Kendi mesaj döngüsünde WM_HOTKEY bekleyen hafif iş parçacığı."""

    def __init__(self, tanimlar: list[tuple[str, int, int]], callback=None, log_cb=None):
        super().__init__(daemon=True, name="mrstar-kisayol")
        self.tanimlar = list(tanimlar)  # [(ad, modifiers, vk)]
        self._cb = callback
        self._log = log_cb or (lambda _m: None)
        self._tid: int | None = None
        self._dur = threading.Event()

    def run(self) -> None:
        try:
            self._tid = int(_kernel32.GetCurrentThreadId())
        except Exception:
            return
        kayitli: dict[int, str] = {}
        for i, (ad, mod, vk) in enumerate(self.tanimlar, start=1):
            try:
                if _user32.RegisterHotKey(None, i, int(mod) | MOD_NOREPEAT, int(vk)):
                    kayitli[i] = ad
                else:
                    self._log(f"hotkey-fail:{ad}")
            except Exception:
                self._log(f"hotkey-fail:{ad}")
        if not kayitli or self._dur.is_set():
            for i in kayitli:
                try:
                    _user32.UnregisterHotKey(None, i)
                except Exception:
                    pass
            return
        try:
            msg = wintypes.MSG()
            while not self._dur.is_set():
                r = _user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r <= 0:
                    break
                if msg.message == WM_HOTKEY:
                    ad = kayitli.get(int(msg.wParam))
                    if ad and self._cb is not None:
                        try:
                            self._cb(ad)
                        except Exception:
                            pass
        finally:
            for i in kayitli:
                try:
                    _user32.UnregisterHotKey(None, i)
                except Exception:
                    pass

    def durdur(self) -> None:
        self._dur.set()
        tid = self._tid
        if tid:
            try:
                _user32.PostThreadMessageW(tid, WM_QUIT, 0, 0)
            except Exception:
                pass
