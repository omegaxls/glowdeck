# -*- coding: utf-8 -*-
"""GlowDeck görsel stil durumu: renkler, fontlar, ölçek (OLCEK) ve yazı boyutları.

`control.py` ve `control_widgets.py` aynı canlı durumu paylaşır: `S()`, `f_g()` gibi
fonksiyonlar her çağrıda bu modülün güncel `OLCEK` / font ailelerini okur. Renk
sabitleri değişmez. Tk import etmez.
"""
from __future__ import annotations

BG = "#07090f"
CARD = "#10131c"
CARD2 = "#171c29"
CARD3 = "#1f2636"
CARD_HOVER = "#222a3c"
BORDER = "#232b3d"
BORDER_HOVER = "#3a4560"
TRACK = "#1b2232"
ACCENT = "#7c6cff"
ACCENT_HOVER = "#9488ff"
ACCENT_DIM = "#2b2a63"
ACCENT_DIM_HOVER = "#37357a"
ACCENT_YAZI = "#0b0a1e"
ACCENT2 = "#22d3ee"
TITLE = "#a9a4ff"
FG = "#eef2fb"
MUTED = "#96a3bb"
DIM = "#63708a"
OK = "#34d399"
WARN = "#fbbf24"
ERR = "#f87171"
DESTEK_FG = "#ff8fb8"  # "♥ Destek Ol" bağlantısı

DANGER_BG = "#3b1d26"
DANGER_HOVER = "#4d2431"
DANGER_FG = "#ffb3bc"
DANGER_KENAR = "#6b3040"
SUCCESS_BG = "#123a2c"
SUCCESS_HOVER = "#19503c"
SUCCESS_FG = "#8df0bd"
SUCCESS_KENAR = "#2c6a52"

# font aileleri (root oluşturulunca _fontlari_sec ile seçilir)
F_BASLIK = "Segoe UI"
F_GOVDE = "Segoe UI"
F_MONO = "Consolas"

OLCEK = 1.0       # toplam arayüz ölçeği (DPI × ekrana sığdırma)
_DPI_OLCEK = 1.0  # yalnızca DPI ölçeği (sığdırma öncesi taban)

_AYNI = object()  # "değiştirme" işareti


def _fontlari_sec(kok: tk.Misc) -> None:
    global F_BASLIK, F_GOVDE, F_MONO
    try:
        from tkinter import font as tkfont
        mevcut = set(tkfont.families(kok))
    except Exception:
        mevcut = set()
    for aday in ("Segoe UI Variable Display", "Segoe UI"):
        if aday in mevcut:
            F_BASLIK = aday
            break
    for aday in ("Segoe UI Variable Text", "Segoe UI"):
        if aday in mevcut:
            F_GOVDE = aday
            break
    for aday in ("Cascadia Mono", "Consolas"):
        if aday in mevcut:
            F_MONO = aday
            break


def _font_boyut(boyut: int) -> int:
    """Punto boyutunu OLCEK ile ölçeklenmiş piksel boyutuna çevirir.

    Tk'de pozitif değer punto, negatif değer pikseldir. Piksel kullanınca
    ekrana sığdırma ölçeği (OLCEK) yazı boyutlarına da tam yansır.
    """
    return -max(6, int(round(boyut * (96.0 / 72.0) * OLCEK)))


def f_b(boyut: int, kalin: bool = True):
    """Başlık fontu."""
    px = _font_boyut(boyut)
    return (F_BASLIK, px, "bold") if kalin else (F_BASLIK, px)


def f_g(boyut: int, kalin: bool = False):
    """Gövde fontu."""
    px = _font_boyut(boyut)
    return (F_GOVDE, px, "bold") if kalin else (F_GOVDE, px)


def f_m(boyut: int, kalin: bool = False):
    """Eş aralıklı (sayısal) font."""
    px = _font_boyut(boyut)
    return (F_MONO, px, "bold") if kalin else (F_MONO, px)


def S(deger: float) -> int:
    """DPI ve ekrana sığdırma ölçeğine göre piksel."""
    return max(1, int(round(deger * OLCEK)))
