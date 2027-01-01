"""GlowDeck — PC'den BLE LED şeridi ve çevre birim ışığı kontrol merkezi.

Tek pencerede:
  - Işık aç/kapat + parlaklık
  - Renk (RGB kaydıraklar, hazır renk paleti)
  - Cihazın kendi efektleri (1-117) + hız + yön
  - PC taraflı animasyonlu temalar (Dune, Matrix, Synthwave, Kor, Okyanus, Aurora)
  - Ekran ambiyansı modları (window, game, movie, music, dune, ...) başlat/durdur

Arka plandaki ambiyans çalışırken kontrol uygulaması açılınca şeridi devralır;
"Başlat" ile ekran ambiyansına geri verilebilir. Bir renge/temaya dokununca
uygulama şeridi yeniden devralır.
"""
from __future__ import annotations

import asyncio
import colorsys
import ctypes
import json
import os
import queue
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from strip import (Strip, build_brightness, build_color_hs, build_direction,
                    build_mode, build_speed, build_static)
import themes as temalar
import languages as diller
from languages import T
from settings_schema import ayar_duzelt, mod_duzelt
import case_lights as kasa_mod
import peripheral_lights as cevre_mod
import hotkeys as kisayol_mod
import updater

# PyInstaller ile paketlendiğinde ayar/log dosyaları exe'nin yanında tutulur
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
AYAR_DOSYA = ROOT / "settings.json"
KONTROL_AYAR = ROOT / "control-settings.json"
PID_DOSYA = ROOT / "ambience.pid"
VBS_DOSYA = ROOT / "start-hidden.vbs"
LOG_DOSYA = ROOT / "control.log"
IKON_DOSYA = ROOT / "glowdeck.ico"

CREATE_NO_WINDOW = 0x08000000
STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

# --- görsel dil -------------------------------------------------------------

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

# destek bağlantısı (GitHub Sponsors)
DESTEK_URL = "https://github.com/sponsors/omegaxls"
# güncelleme denetimi (GitHub Releases)
SURUM_URL = updater.SURUM_SAYFASI

# global kısayollar (Ctrl+Alt+...) — ad, değiştiriciler, sanal tuş kodu
KISAYOL_TANIM = [
    ("guc", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x4C),          # L
    ("tema", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x4E),         # N
    ("parlak_arti", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x26),  # ↑
    ("parlak_eksi", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x28),  # ↓
    ("sahne_1", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x31),      # 1
    ("sahne_2", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x32),      # 2
    ("sahne_3", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x33),      # 3
    ("sahne_4", kisayol_mod.MOD_CONTROL | kisayol_mod.MOD_ALT, 0x34),      # 4
]
KISAYOL_ADLARI = {
    "guc": "Ctrl+Alt+L", "tema": "Ctrl+Alt+N", "parlak_arti": "Ctrl+Alt+↑",
    "parlak_eksi": "Ctrl+Alt+↓", "sahne_1": "Ctrl+Alt+1", "sahne_2": "Ctrl+Alt+2",
    "sahne_3": "Ctrl+Alt+3", "sahne_4": "Ctrl+Alt+4",
}
DANGER_BG = "#3b1d26"
DANGER_HOVER = "#4d2431"
DANGER_FG = "#ffb3bc"
DANGER_KENAR = "#6b3040"
SUCCESS_BG = "#123a2c"
SUCCESS_HOVER = "#19503c"
SUCCESS_FG = "#8df0bd"
SUCCESS_KENAR = "#2c6a52"

# pencereler arası "pencereyi göster / çıkış" sinyalleri (ikinci örnek birinciye iletir)
GOSTER_OLAYI = "Local\\GlowDeckGoster"
CIKIS_OLAYI = "Local\\GlowDeckCikis"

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


def _ekran_work_alani(yedek_w: int, yedek_h: int) -> tuple[int, int]:
    """Tüm monitörlerin çalışma alanlarının (görev çubuğu hariç) en küçüğü.

    Pencere küçük bir ekrana (ör. 1920x1080 yan ekran) taşındığında da sığsın
    diye arayüz ölçeği bu en küçük alana göre seçilir.
    """
    try:
        from ctypes import wintypes
        user32 = ctypes.windll.user32

        class _RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                        ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class _MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", _RECT),
                        ("rcWork", _RECT), ("dwFlags", wintypes.DWORD)]

        _PROC = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.POINTER(_RECT), ctypes.c_void_p)
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        user32.GetMonitorInfoW.restype = wintypes.BOOL
        user32.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p,
                                               _PROC, ctypes.c_void_p]
        user32.EnumDisplayMonitors.restype = wintypes.BOOL
        alanlar: list[tuple[int, int]] = []

        def _geri(hmon, hdc, lprc, lp):
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                w = int(mi.rcWork.right - mi.rcWork.left)
                h = int(mi.rcWork.bottom - mi.rcWork.top)
                if w > 0 and h > 0:
                    alanlar.append((w, h))
            return 1

        user32.EnumDisplayMonitors(ctypes.c_void_p(0), ctypes.c_void_p(0),
                                   _PROC(_geri), ctypes.c_void_p(0))
        if alanlar:
            return min(w for w, _ in alanlar), min(h for _, h in alanlar)
    except Exception:
        pass
    return yedek_w, yedek_h


# --- renk yardımcıları ------------------------------------------------------

def hex_rgb(rgb) -> str:
    r, g, b = (max(0, min(255, int(x))) for x in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def rgb_hex(metin: str) -> tuple[int, int, int]:
    metin = metin.lstrip("#")
    return int(metin[0:2], 16), int(metin[2:4], 16), int(metin[4:6], 16)


def hsv_den_rgb(h: float, s: float, v: float = 100.0) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0,
                                  max(0.0, min(1000.0, s)) / 1000.0,
                                  max(0.0, min(100.0, v)) / 100.0)
    return int(round(r * 255)), int(round(g * 255)), int(round(b * 255))


def rgb_den_hs(r: int, g: int, b: int) -> tuple[float, float]:
    h, s, _ = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return h * 360.0, s * 1000.0


def yazi_rengi(rgb) -> str:
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return "#0b0a1e" if lum > 145 else "#f2f7fc"


def _kisa(metin, uzunluk: int = 48) -> str:
    metin = str(metin).strip().replace("\n", " ")
    return metin if len(metin) <= uzunluk else metin[:uzunluk - 1] + "…"


def _log_dondur(dosya: Path, en_buyuk: int = 1_000_000, yedek: int = 2) -> None:
    """Log dosyası 1 MB'ı geçince .1, .2 ... olarak döndürür."""
    try:
        if not dosya.exists() or dosya.stat().st_size <= en_buyuk:
            return
        for i in range(yedek - 1, 0, -1):
            eski = dosya.with_name(f"{dosya.name}.{i}")
            yeni = dosya.with_name(f"{dosya.name}.{i + 1}")
            if eski.exists():
                os.replace(eski, yeni)
        os.replace(dosya, dosya.with_name(dosya.name + ".1"))
    except Exception:
        pass


def _kapatma_cercevesi() -> bytes:
    """Görünürde kapalı: parlaklık 1/1000. Cihazın power off kuralı nedeniyle güç komutu kullanılmaz."""
    return bytes([0xBC, 0x05, 0x06, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x55])


def _hs_fark(a: tuple[float, float], b: tuple[float, float]) -> float:
    dh = abs(a[0] - b[0]) % 360.0
    dh = min(dh, 360.0 - dh)
    return dh * 0.8 + abs(a[1] - b[1]) / 25.0


# --- cihaz efektleri (BLE LED şerit protokolü) ------------------------------

EFEKT_ADLARI: dict[int, str] = {
    1: "Otomatik döngü", 2: "Senfoni", 3: "Renkli enerji", 4: "Renkli zıplama",
    7: "Gökkuşağı flaş", 9: "Sarı-mor-mavi flaş", 10: "Gökkuşağı geçişi",
    26: "Renkli dalgalanma", 27: "RGB dalgalanma", 28: "YCP dalgalanma",
    29: "Renkli süpürme", 30: "RGB süpürme", 31: "YCP süpürme",
    32: "Renk süpürme (kapan-aç)",
    35: "Gökkuşağı aç-kapa", 36: "RGB aç-kapa", 37: "YCP aç-kapa",
    38: "Kırmızı aç-kapa", 39: "Yeşil aç-kapa", 40: "Mavi aç-kapa",
    41: "Sarı aç-kapa", 42: "Cyan aç-kapa", 43: "Mor aç-kapa", 44: "Beyaz aç-kapa",
    45: "Gökkuşağı ışık-karanlık", 46: "RGB ışık-karanlık", 47: "Mor-yeşil-sarı ışık-karanlık",
    48: "Kırmızı ışık-karanlık", 49: "Yeşil ışık-karanlık", 50: "Mavi ışık-karanlık",
    51: "Cyan ışık-karanlık", 52: "Sarı ışık-karanlık", 53: "Mor ışık-karanlık",
    54: "Beyaz ışık-karanlık",
    55: "Gökkuşağı akan su", 56: "RGB akan su", 57: "Mor-sarı akan su",
    58: "Kırmızı-yeşil akan su", 59: "Yeşil-mavi akan su", 60: "Sarı-mavi akan su",
    61: "Sarı-cyan akan su", 62: "Yeşil-mor akan su",
    76: "Gökkuşağı iz bırakma", 77: "Kırmızı iz", 78: "Yeşil iz", 79: "Mavi iz",
    80: "Sarı iz", 81: "Cyan iz", 82: "Mor iz", 83: "Beyaz iz",
    84: "Kırmızı koşu", 85: "Yeşil koşu", 86: "Mavi koşu", 87: "Sarı koşu",
    88: "Cyan koşu", 89: "Mor koşu", 90: "Beyaz koşu", 91: "Gökkuşağı koşu",
    92: "Mavi-yeşil-kırmızı koşu", 93: "Mor-cyan-sarı koşu",
    94: "Mavi-mor-cyan-sarı koşu", 95: "Mavi-yeşil-cyan-sarı koşu",
}

# Aynı efektlerin İngilizce adları (uygulama dili English iken kullanılır)
EFEKT_ADLARI_EN: dict[int, str] = {
    1: "Auto cycle", 2: "Symphony", 3: "Colorful energy", 4: "Colorful bounce",
    7: "Rainbow flash", 9: "Yellow-purple-blue flash", 10: "Rainbow transition",
    26: "Colorful wave", 27: "RGB wave", 28: "YCP wave",
    29: "Colorful sweep", 30: "RGB sweep", 31: "YCP sweep",
    32: "Color sweep (on-off)",
    35: "Rainbow on-off", 36: "RGB on-off", 37: "YCP on-off",
    38: "Red on-off", 39: "Green on-off", 40: "Blue on-off",
    41: "Yellow on-off", 42: "Cyan on-off", 43: "Purple on-off", 44: "White on-off",
    45: "Rainbow light-dark", 46: "RGB light-dark", 47: "Purple-green-yellow light-dark",
    48: "Red light-dark", 49: "Green light-dark", 50: "Blue light-dark",
    51: "Cyan light-dark", 52: "Yellow light-dark", 53: "Purple light-dark",
    54: "White light-dark",
    55: "Rainbow flowing water", 56: "RGB flowing water", 57: "Purple-yellow flowing water",
    58: "Red-green flowing water", 59: "Green-blue flowing water", 60: "Yellow-blue flowing water",
    61: "Yellow-cyan flowing water", 62: "Green-purple flowing water",
    76: "Rainbow trail", 77: "Red trail", 78: "Green trail", 79: "Blue trail",
    80: "Yellow trail", 81: "Cyan trail", 82: "Purple trail", 83: "White trail",
    84: "Red chase", 85: "Green chase", 86: "Blue chase", 87: "Yellow chase",
    88: "Cyan chase", 89: "Purple chase", 90: "White chase", 91: "Rainbow chase",
    92: "Blue-green-red chase", 93: "Purple-cyan-yellow chase",
    94: "Blue-purple-cyan-yellow chase", 95: "Blue-green-cyan-yellow chase",
}

EFEKT_YOK = "Yok — sabit renk"


def efekt_adi(idx: int | None) -> str:
    """Efektin aktif dile göre adı."""
    if idx is None:
        return T(EFEKT_YOK, "None — solid color")
    if diller.dil_secili() == "en":
        return EFEKT_ADLARI_EN.get(idx, "unnamed effect")
    return EFEKT_ADLARI.get(idx, "isimsiz efekt")


def efekt_listesi() -> tuple[list[str], dict[str, int | None]]:
    """Yalnızca adı bilinen / çalışan efektler listelenir (boş 1-117 aralıkları atlanır)."""
    yok = T(EFEKT_YOK, "None — solid color")
    etiketler = [yok]
    esle: dict[str, int | None] = {yok: None}
    for i in sorted(EFEKT_ADLARI):
        et = f"{i:03d} · {efekt_adi(i)}"
        etiketler.append(et)
        esle[et] = i
    return etiketler, esle


# --- ekran ambiyansı modları (ambience.py) ----------------------------------

# (anahtar, Türkçe ad, Türkçe açıklama, English name, English description)
AMBIYANS_MODLAR = [
    ("window", "Pencere", "Ön plandaki pencerenin baskın rengi",
     "Window", "Dominant color of the foreground window"),
    ("game", "Oyun", "Hızlı ve canlı ön plan rengi",
     "Game", "Fast, vivid foreground color"),
    ("movie", "Film", "Kenar çerçeve + baskın renk harmanı",
     "Movie", "Edge frame + dominant color blend"),
    ("music", "Müzik", "Çalan sese göre tepki (bas/orta/tiz)",
     "Music", "Reacts to the playing audio (bass/mid/treble)"),
    ("dune", "Dune", "Dune teması sıcak kum paleti; yavaş döngü, ekran parlaklığına göre",
     "Dune", "Dune theme warm sand palette; slow loop, follows screen brightness"),
    ("average", "Ortalama", "Tüm ekranın ortalama rengi",
     "Average", "Average color of the whole screen"),
    ("dominant", "Baskın", "Ekrandaki en baskın canlı renk",
     "Dominant", "Most dominant vivid color on screen"),
    ("edge", "Kenar", "Ekranın dış %18 çerçevesi",
     "Edge", "Outer 18% frame of the screen"),
]
AMB_ETIKET = {m[0]: m[1] for m in AMBIYANS_MODLAR}
AMB_ETIKET_EN = {m[0]: m[3] for m in AMBIYANS_MODLAR}
AMB_ACIKLAMA_EN = {m[0]: m[4] for m in AMBIYANS_MODLAR}


def amb_etiketi(mod: str) -> str:
    if diller.dil_secili() == "en":
        return AMB_ETIKET_EN.get(mod, mod)
    return AMB_ETIKET.get(mod, mod)


RENK_ADLARI_EN = {
    "Kırmızı": "Red", "Turuncu": "Orange", "Amber": "Amber", "Sarı": "Yellow",
    "Lime": "Lime", "Yeşil": "Green", "Turkuaz": "Turquoise", "Cyan": "Cyan",
    "Mavi": "Blue", "Çivit": "Indigo", "Mor": "Purple", "Pembe": "Pink",
    "Beyaz": "White", "Sıcak beyaz": "Warm white", "Gün ışığı": "Daylight",
}

# İngilizce arayüzde BLE durum metinlerinin karşılıkları
DURUM_EN = {
    "Başlatılıyor…": "Starting…",
    "Ambiyans çalışıyor": "Ambience running",
    "Bağlanıyor…": "Connecting…",
    "Bağlantı bekleniyor…": "Waiting for connection…",
    "Bağlandı": "Connected",
    "Bağlantı koptu, yeniden bağlanıyor…": "Connection lost, reconnecting…",
    "Tüm ekran": "Full screen",
}


def durum_cevir(metin: str | None) -> str:
    if not metin:
        return T("Bağlanıyor…", "Connecting…")
    if diller.dil_secili() == "en":
        return DURUM_EN.get(str(metin), str(metin))
    return str(metin)


# Kasa (OpenRGB) durum metinlerinin İngilizce karşılıkları
KASA_DURUM_EN = {
    "Bağlı": "connected",
    "Kasa aranıyor…": "searching…",
    "Kasa başlatılıyor…": "starting…",
    "OpenRGB yok": "OpenRGB not found",
    "Kontrolcü yok": "no controller (MonsterTuning?)",
    "Bağlantı koptu": "connection lost",
}

HAZIR_RENKLER = [
    ("Kırmızı", (255, 0, 0)), ("Turuncu", (255, 110, 20)), ("Amber", (255, 160, 0)),
    ("Sarı", (255, 255, 0)), ("Lime", (150, 255, 64)), ("Yeşil", (48, 230, 100)),
    ("Turkuaz", (64, 224, 208)), ("Cyan", (0, 220, 255)), ("Mavi", (40, 120, 255)),
    ("Çivit", (92, 72, 255)), ("Mor", (172, 64, 255)), ("Pembe", (255, 64, 172)),
    ("Beyaz", (255, 255, 255)), ("Sıcak beyaz", (255, 214, 160)), ("Gün ışığı", (255, 236, 214)),
]

KONTROL_VARSAYILAN = {
    "tur": "static",
    "rgb": [255, 190, 110],
    "parlaklik": 100,
    "tema": "dune",
    "tema_hiz": 1.0,
    "efekt": None,
    "efekt_hiz": 50,
    "yon_ileri": True,
    "ekran_kaynak": "pencere",
    "ambiyans_mod": "dune",
    "anim": None,
    # OpenRGB cihaz seçimleri: "" = otomatik, "*" (kasa) = tüm cihazlar, ya da cihaz adı parçası
    "openrgb_case_device": "",
    "openrgb_keyboard_device": "",
    "openrgb_mouse_device": "",
}

# Zamanlama / gece modu varsayılanları (control-settings.json içinde saklanır)
VARSAYILAN_ZAMANLAMA = {
    "acik": False,            # zamanlanmış aç/kapat
    "kapat": "23:30",
    "ac": "08:00",
    "gece": False,            # gece modu (sıcak, loş ışık)
    "gece_bas": "21:00",
    "gece_bitis": "07:00",
    "gece_rgb": [255, 150, 60],
    "gece_parlaklik": 35,
}

# Hazır sahneler: her zaman sahne çubuğunun başında yer alır (silinemez)
HAZIR_SAHNELER = [
    {"id": "hazir_oyun", "ad": "Oyun", "ad_en": "Game",
     "tur": "tema", "tema": "synthwave", "tema_hiz": 1.0, "rgb": [40, 120, 255],
     "parlaklik": 100, "efekt": None, "efekt_hiz": 50, "yon_ileri": True,
     "ekran_kaynak": "pencere", "acik": True, "kasa_senkron": True, "kasa_acik": True},
    {"id": "hazir_film", "ad": "Film", "ad_en": "Movie",
     "tur": "static", "tema": None, "tema_hiz": 1.0, "rgb": [255, 150, 60],
     "parlaklik": 55, "efekt": None, "efekt_hiz": 50, "yon_ileri": True,
     "ekran_kaynak": "pencere", "acik": True, "kasa_senkron": True, "kasa_acik": True},
    {"id": "hazir_gece", "ad": "Gece", "ad_en": "Night",
     "tur": "static", "tema": None, "tema_hiz": 1.0, "rgb": [255, 110, 30],
     "parlaklik": 18, "efekt": None, "efekt_hiz": 50, "yon_ileri": True,
     "ekran_kaynak": "pencere", "acik": True, "kasa_senkron": True, "kasa_acik": True},
    {"id": "hazir_rahatla", "ad": "Rahatla", "ad_en": "Chill",
     "tur": "tema", "tema": "aurora", "tema_hiz": 0.8, "rgb": [90, 200, 170],
     "parlaklik": 70, "efekt": None, "efekt_hiz": 50, "yon_ileri": True,
     "ekran_kaynak": "pencere", "acik": True, "kasa_senkron": True, "kasa_acik": True},
]
SAHNE_EN_FAZLA = 4          # kullanıcı tarafından kaydedilebilecek en fazla sahne


def _hhmm_coz(metin) -> str | None:
    """'9:5', '21.30', '2100' gibi girişleri 'HH:MM' biçimine çevirir; geçersizse None."""
    s = str(metin or "").strip().replace(".", ":").replace(";", ":")
    if not s:
        return None
    if ":" in s:
        parca = s.split(":")
        if len(parca) != 2:
            return None
        try:
            saat, dakika = int(parca[0]), int(parca[1])
        except Exception:
            return None
    elif s.isdigit() and len(s) in (3, 4):
        saat, dakika = int(s[:-2]), int(s[-2:])
    else:
        return None
    if not (0 <= saat <= 23 and 0 <= dakika <= 59):
        return None
    return f"{saat:02d}:{dakika:02d}"


def _hhmm_dakika(metin, varsayilan: int) -> int:
    coz = _hhmm_coz(metin)
    if coz is None:
        return varsayilan
    saat, dakika = coz.split(":")
    return int(saat) * 60 + int(dakika)


def _zaman_icinde(dakika: int, bas: int, bit: int) -> bool:
    """[bas, bit) aralığında mı? Gece yarısını aşan aralıkları da destekler."""
    if bas == bit:
        return False
    if bas < bit:
        return bas <= dakika < bit
    return dakika >= bas or dakika < bit


def _sahne_temizle(ham, ad: str | None = None, ad_en: str | None = None,
                   sid: str | None = None) -> dict | None:
    """Bir sahne / durum sözlüğünü güvenli biçime getirir; geçersizse None."""
    if not isinstance(ham, dict):
        return None
    ad = str(ad if ad is not None else (ham.get("ad") or "")).strip()[:24]
    if not ad:
        return None
    ad_en = str(ad_en if ad_en is not None else (ham.get("ad_en") or ad)).strip()[:24] or ad
    try:
        rgb = [max(0, min(255, int(c))) for c in (ham.get("rgb") or [255, 190, 110])][:3]
        if len(rgb) != 3:
            rgb = [255, 190, 110]
    except Exception:
        rgb = [255, 190, 110]
    try:
        parlaklik = max(1, min(100, int(ham.get("parlaklik", 100) or 100)))
    except Exception:
        parlaklik = 100
    tema = ham.get("tema") if ham.get("tema") in temalar.TEMA_FONK else None
    try:
        tema_hiz = max(0.25, min(3.0, float(ham.get("tema_hiz", 1.0) or 1.0)))
    except Exception:
        tema_hiz = 1.0
    efekt = ham.get("efekt")
    try:
        efekt = int(efekt) if efekt is not None else None
    except Exception:
        efekt = None
    if efekt is not None and not (1 <= efekt <= 117):
        efekt = None
    try:
        efekt_hiz = max(0, min(100, int(ham.get("efekt_hiz", 50) or 0)))
    except Exception:
        efekt_hiz = 50
    anim = ham.get("anim") if ham.get("anim") in temalar.ANIM_FONK else None
    tur = str(ham.get("tur") or "static")
    if tur not in ("static", "tema", "efekt", "ekran", "anim"):
        tur = "static"
    if tur == "tema" and tema is None:
        tur = "static"
    if tur == "efekt" and efekt is None:
        tur = "static"
    if tur == "anim" and anim is None:
        tur = "static"
    return {
        "id": str(sid if sid is not None else (ham.get("id") or f"k{int(time.time() * 1000)}")),
        "ad": ad, "ad_en": ad_en,
        "tur": tur, "rgb": rgb, "parlaklik": parlaklik,
        "tema": tema, "tema_hiz": tema_hiz,
        "efekt": efekt, "efekt_hiz": efekt_hiz,
        "anim": anim,
        "yon_ileri": bool(ham.get("yon_ileri", True)),
        "ekran_kaynak": "tum" if str(ham.get("ekran_kaynak") or "") == "tum" else "pencere",
        "acik": bool(ham.get("acik", True)),
        "kasa_senkron": bool(ham.get("kasa_senkron", True)),
        "kasa_acik": bool(ham.get("kasa_acik", True)),
    }


def sahneleri_oku(ham) -> list[dict]:
    """control-settings.json içindeki kullanıcı sahnelerini doğrular."""
    sonuc: list[dict] = []
    if not isinstance(ham, list):
        return sonuc
    for i, s in enumerate(ham):
        t = _sahne_temizle(s, sid=str(s.get("id") or f"k{i + 1}") if isinstance(s, dict) else None)
        if t is not None:
            sonuc.append(t)
        if len(sonuc) >= SAHNE_EN_FAZLA:
            break
    return sonuc


# --- arka plan ambiyans süreç yardımcıları ----------------------------------

def pid_yasiyor(pid: int) -> bool:
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not h:
            return False
        try:
            kod = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(h, ctypes.byref(kod)):
                return False
            return kod.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    except Exception:
        return False


def _pid_oku() -> int:
    try:
        return int(PID_DOSYA.read_text(encoding="utf-8").strip())
    except Exception:
        return 0


def ambiyans_calisiyor() -> tuple[bool, int, str]:
    pid = _pid_oku()
    if pid and pid_yasiyor(pid):
        mod = ""
        try:
            a = ayar_duzelt(json.loads(AYAR_DOSYA.read_text(encoding="utf-8")))
            mod = str(a.get("mode") or "")
        except Exception:
            pass
        return True, pid, mod
    return False, pid, ""


def ambiyans_durdur() -> None:
    pid = _pid_oku()
    if pid and pid_yasiyor(pid):
        try:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           creationflags=CREATE_NO_WINDOW, timeout=5)
        except Exception:
            pass
        for _ in range(25):
            if not pid_yasiyor(pid):
                break
            time.sleep(0.05)
    try:
        if PID_DOSYA.exists():
            PID_DOSYA.unlink()
    except Exception:
        pass


def ambiyans_baslat(mod: str) -> bool:
    """settings.json modunu yazıp arka plan ambiyansını başlatır; çalıştığını doğrular."""
    mod = mod_duzelt(mod)
    try:
        a = {}
        if AYAR_DOSYA.exists():
            a = ayar_duzelt(json.loads(AYAR_DOSYA.read_text(encoding="utf-8")))
        a["mode"] = mod
        a["autostart_mode"] = mod
        AYAR_DOSYA.write_text(json.dumps(a, indent=4, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    try:
        if getattr(sys, "frozen", False):
            # Paketlenmiş exe kendini arka planda ambiyans modunda başlatır (konsol penceresi yok)
            subprocess.Popen([sys.executable, "--ambiyans", "--mod", mod], cwd=str(ROOT),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             stdin=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW)
        else:
            subprocess.Popen(["wscript.exe", str(VBS_DOSYA), "--mod", mod], cwd=str(ROOT),
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=CREATE_NO_WINDOW)
    except Exception:
        return False
    for _ in range(80):
        ok, _pid, _m = ambiyans_calisiyor()
        if ok:
            return True
        time.sleep(0.1)
    return False


# --- ambiyans canlı renk köprüsü (UDP 127.0.0.1:47650) -----------------------

class AmbiyansRenkDinleyici(threading.Thread):
    """Arka plan ambiyans sürecinin yayınladığı canlı rengi dinler.

    Ambiyans çalışırken şeridi o sürer; kontrol uygulaması bu renkleri kasa,
    klavye ve fare sürücülerine iletir (hepsi şeridi takip eder).
    """

    def __init__(self, port: int = 47650):
        super().__init__(daemon=True, name="glowdeck-amb-renk")
        self.port = port
        self._son_rgb: tuple[int, int, int] | None = None
        self._son_zaman = 0.0
        self._kilit = threading.Lock()
        self._soket: socket.socket | None = None
        self._dur = False

    def son(self) -> tuple[tuple[int, int, int] | None, float]:
        with self._kilit:
            return self._son_rgb, self._son_zaman

    def durdur(self) -> None:
        self._dur = True
        try:
            if self._soket is not None:
                self._soket.close()
        except Exception:
            pass

    def run(self) -> None:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("127.0.0.1", self.port))
            s.settimeout(0.5)
            self._soket = s
            while not self._dur:
                try:
                    veri, _adres = s.recvfrom(16)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if len(veri) >= 3:
                    with self._kilit:
                        self._son_rgb = (veri[0], veri[1], veri[2])
                        self._son_zaman = time.monotonic()
            try:
                s.close()
            except Exception:
                pass
        except Exception:
            pass


# --- BLE işçisi --------------------------------------------------------------

class BleKontrol(threading.Thread):
    """Arka plan iş parçacığında BLE bağlantısı + tema animasyonu."""

    def __init__(self, mac: str | None, baslangic: dict, log_cb=None, kasa=None, cevre=None):
        super().__init__(daemon=True, name="glowdeck-ble")
        self.mac = mac or None
        self._log = log_cb or (lambda m: None)
        self.kasa = kasa  # KasaIsik: canlı renk kasa ışıklarına da iletilir
        self.cevre = cevre  # CevreIsik: klavye + fare ışıklarına da iletilir
        # Cihaz efekt modundaysa True: sabit renge dönerken build_static() gerekir.
        # Gereksiz build_static() cihazın kayıtlı rengini bir an gösterip pembe/flaş yapabiliyor.
        self._cihaz_efekt = False

        self._kilit = threading.Lock()
        self._kuyruk: list[tuple] = []
        self._dur = False
        self._birak = False
        self._ilk_baglanti = True  # ilk denemede "Bağlanıyor…", sonraki tekrarlarda "Bağlantı bekleniyor…" kalır
        self._kapat_istegi = False
        self._kapat_olayi = threading.Event()
        self._sistem_kapat_olayi = threading.Event()
        self._uyku_kapat_olayi = threading.Event()

        # paylaşılan durum (arayüz okur)
        self.paylasim = {"bagli": False, "metin": "Başlatılıyor…",
                         "son_rgb": (255, 190, 110), "yazim": 0, "ekran_takip": ""}

        # kalıcı durum
        self.tur = str(baslangic.get("tur") or "static")
        if self.tur not in ("static", "tema", "efekt", "ekran", "anim"):
            self.tur = "static"
        self.ekran_kaynak = "tum" if str(baslangic.get("ekran_kaynak") or "") == "tum" else "pencere"
        rgb = baslangic.get("rgb") or KONTROL_VARSAYILAN["rgb"]
        try:
            self.statik_rgb = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        except Exception:
            self.statik_rgb = (255, 190, 110)
        self.h, self.s = rgb_den_hs(*self.statik_rgb)
        self.parlaklik = max(1, min(100, int(baslangic.get("parlaklik", 100) or 100)))
        self.kapali = False
        self.tema_ad = baslangic.get("tema") if baslangic.get("tema") in temalar.TEMA_FONK else None
        if self.tema_ad is None and self.tur == "tema":
            self.tema_ad = "dune"
        self.tema_hiz = max(0.25, min(3.0, float(baslangic.get("tema_hiz", 1.0) or 1.0)))
        self.anim_ad = (baslangic.get("anim")
                        if baslangic.get("anim") in temalar.ANIM_FONK else None)
        if self.tur == "anim" and self.anim_ad is None:
            self.tur = "static"
        try:
            self.efekt = int(baslangic["efekt"]) if baslangic.get("efekt") is not None else None
        except Exception:
            self.efekt = None
        if self.efekt is not None and not (1 <= self.efekt <= 117):
            self.efekt = None
        if self.tur == "efekt" and self.efekt is None:
            self.tur = "static"
        if self.tur == "tema" and self.tema_ad is None:
            self.tur = "static"
        self.efekt_hiz = max(0, min(100, int(baslangic.get("efekt_hiz", 50) or 50)))
        self.yon_ileri = bool(baslangic.get("yon_ileri", True))

        # çalışma zamanı
        self._tema_t = 0.0
        self._son_t: float | None = None
        self._son_tema_hs: tuple[float, float] | None = None
        self._son_tema_par: int | None = None
        self._yazim = 0
        # ekran takibi (ambience.py'nin yakalama + baskın renk kodu yeniden kullanılır)
        self._yak = None
        self._ekran_sm: list[float] | None = None
        self._ekran_hs: tuple[int, int] | None = None
        self._ekran_hwnd: int | None = None
        self._ekran_son_hs: tuple[int, int] | None = None
        self._ekran_son_par: int | None = None
        self._ekran_takip_adi = ""

    # --- arayüz tarafı API --------------------------------------------------

    def komut_gonder(self, *komut) -> None:
        if self._kapat_istegi or self._dur:
            return
        with self._kilit:
            self._kuyruk.append(komut)

    def birak(self) -> None:
        with self._kilit:
            self._birak = True
            self._kuyruk.clear()

    def birak_mi(self) -> bool:
        return bool(self._birak)

    def devral(self) -> None:
        with self._kilit:
            self._birak = False

    def birak_bekle(self, sure: float = 2.5) -> bool:
        son = time.time() + sure
        while time.time() < son:
            with self._kilit:
                if not self.paylasim["bagli"]:
                    return True
            if self._dur:
                return True
            time.sleep(0.04)
        return False

    def durdur(self) -> None:
        self._dur = True
        try:
            self.join(timeout=2.5)
        except Exception:
            pass

    def kapat_ve_dur(self, bekle: float = 6.0) -> None:
        """Şeridi görünürde kapatıp (parlaklık 1/1000) bağlantıyı sonlandırır."""
        self._kapat_istegi = True
        with self._kilit:
            self._kuyruk.append(("kapat",))
        self._kapat_olayi.wait(bekle)
        self._dur = True
        try:
            self.join(timeout=2.5)
        except Exception:
            pass

    def sistem_kapat(self, zaman_asimi: float = 2.0) -> None:
        """Windows kapanma bildiriminde: şeridi hemen söndürür ve döngüyü durdurur.

        Kapanma izleyicisinin iş parçacığından çağrılır; yazma tamamlanana kadar
        (en fazla `zaman_asimi`) senkron bekler.
        """
        self._kapat_istegi = True
        self._sistem_kapat_olayi.clear()
        with self._kilit:
            self._kuyruk.append(("sistem_kapat",))
        self._sistem_kapat_olayi.wait(zaman_asimi)

    def uyku_kapat(self, zaman_asimi: float = 1.5) -> None:
        """Sistem uykuya girerken şeridi söndürür; uyanınca 'ac' komutuyla geri açılır."""
        self._uyku_kapat_olayi.clear()
        with self._kilit:
            self._kuyruk.append(("uyku_kapat",))
        self._uyku_kapat_olayi.wait(zaman_asimi)

    def paylasim_kopya(self) -> dict:
        with self._kilit:
            return dict(self.paylasim)

    def snapshot(self) -> dict:
        with self._kilit:
            return {
                "tur": self.tur, "rgb": list(self.statik_rgb),
                "parlaklik": self.parlaklik, "tema": self.tema_ad,
                "tema_hiz": self.tema_hiz, "efekt": self.efekt,
                "efekt_hiz": self.efekt_hiz, "anim": self.anim_ad,
                "yon_ileri": self.yon_ileri,
                "ekran_kaynak": self.ekran_kaynak,
            }

    # --- iç yardımcılar -----------------------------------------------------

    def _durum_yaz(self, bagli: bool | None = None, metin: str | None = None) -> None:
        with self._kilit:
            if bagli is not None:
                self.paylasim["bagli"] = bool(bagli)
            if metin is not None:
                self.paylasim["metin"] = metin

    def _yayin_rgb(self, rgb: tuple[int, int, int]) -> None:
        renk = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        with self._kilit:
            self.paylasim["son_rgb"] = renk
            self.paylasim["yazim"] = self._yazim
        if self.kasa is not None:
            try:
                self.kasa.renk_gonder(renk)
            except Exception:
                pass
        if self.cevre is not None:
            try:
                self.cevre.renk_gonder(renk)
            except Exception:
                pass

    # --- ekran takibi (ambience.py'deki yakalama + baskın renk kodu) --------

    def _ekran_kapat(self) -> None:
        if self._yak is not None:
            try:
                self._yak.kapat()
            except Exception:
                pass
        self._yak = None
        self._ekran_sm = None
        self._ekran_hs = None
        self._ekran_hwnd = None
        self._ekran_son_hs = None
        self._ekran_son_par = None
        self._ekran_takip_adi = ""
        with self._kilit:
            self.paylasim["ekran_takip"] = ""

    def _ekran_hazirla(self) -> None:
        if self._yak is not None:
            return
        import ambience as ambiyans
        monitor = 1
        try:
            a = json.loads(AYAR_DOSYA.read_text(encoding="utf-8"))
            monitor = int(a.get("monitor", 1) or 0)
        except Exception:
            pass
        self._yak = ambiyans.yakalayici_olustur(monitor)
        self._ekran_sm = None
        self._ekran_hs = None
        self._ekran_hwnd = None
        self._ekran_son_hs = None
        self._ekran_son_par = None
        self._log(T(f"Ekran yakalama hazır: {self._yak.bilgi}",
                    f"Screen capture ready: {self._yak.bilgi}"))

    async def _ekran_kare(self, dev: Strip, zorla: bool = False) -> None:
        import ambience as ambiyans
        try:
            self._ekran_hazirla()
            yak = self._yak
            if yak is None:
                raise RuntimeError("Ekran yakalayıcı yok")
            if self.ekran_kaynak == "pencere":
                region, ad, hwnd = ambiyans.onplan_pencere(yak.monitor)
            else:
                region, ad, hwnd = None, "Tüm ekran", -2
            if hwnd != self._ekran_hwnd:
                self._ekran_hwnd = hwnd
                self._ekran_sm = None
                self._ekran_hs = None
                zorla = True
                if ad != self._ekran_takip_adi:
                    self._ekran_takip_adi = ad
                    with self._kilit:
                        self.paylasim["ekran_takip"] = ad
                    self._log(T(f"Ekran takibi: {ad}", f"Screen tracking: {durum_cevir(ad)}"))
            pix = yak.al(region)
            if pix is None:
                return
            mod = "window" if self.ekran_kaynak == "pencere" else "dominant"
            r, g, b = ambiyans.renk_hesapla(pix, 64, 36, mod)
            if self._ekran_sm is None:
                self._ekran_sm = [float(r), float(g), float(b)]
            else:
                a = 0.45
                self._ekran_sm[0] += (r - self._ekran_sm[0]) * a
                self._ekran_sm[1] += (g - self._ekran_sm[1]) * a
                self._ekran_sm[2] += (b - self._ekran_sm[2]) * a
            sr, sg, sb = (int(round(v)) for v in self._ekran_sm)
            hue, sat, _par = ambiyans.rgb_to_frame(sr, sg, sb, 1.6, 4, True, self.parlaklik)
            if sat == 0:
                if self._ekran_hs is None:
                    hue, sat = 35, 360
                else:
                    hue, sat = self._ekran_hs
            else:
                self._ekran_hs = (hue, sat)
        except Exception as e:
            self._log(T(f"Ekran takibi hatası: {_kisa(e, 70)}",
                        f"Screen tracking error: {_kisa(e, 70)}"))
            self._ekran_kapat()
            self.tur = "static"
            await self._statik_yaz(dev)
            return

        par_top = max(1, min(100, int(self.parlaklik)))
        hs = (float(hue), float(sat))
        if (zorla or self._ekran_son_hs is None
                or _hs_fark((float(self._ekran_son_hs[0]), float(self._ekran_son_hs[1])), hs) >= 2.0):
            await dev._write(build_color_hs(hue, sat), response=False)
            self._ekran_son_hs = (hue, sat)
            self._yazim += 1
        if zorla or self._ekran_son_par != par_top:
            await dev._write(build_brightness(par_top), response=False)
            self._ekran_son_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(hue, sat, par_top))

    # --- asyncio gövdesi ----------------------------------------------------

    async def _calis(self) -> None:
        dev = Strip(self.mac)
        try:
            while not self._dur:
                if self._birak:
                    self._ekran_kapat()
                    if self.tur == "ekran":
                        self.tur = "static"
                    if dev.connected:
                        try:
                            await dev.disconnect()
                        except Exception:
                            pass
                    self._durum_yaz(bagli=False, metin="Ambiyans çalışıyor")
                    await asyncio.sleep(0.08)
                    continue

                if not dev.connected:
                    # Tekrar denemelerde durum metni "Bağlanıyor…" ↔ "Bağlantı bekleniyor…"
                    # arasında gidip gelmesin: "Bağlanıyor…" yalnızca ilk denemede görünür.
                    if self._ilk_baglanti:
                        self._durum_yaz(bagli=False, metin="Bağlanıyor…")
                    try:
                        # Tarama/bağlanma Windows BLE yığınında takılırsa işçi sonsuza
                        # dek beklemesin: tüm deneme 25 sn ile sınırlı.
                        await asyncio.wait_for(dev.connect(timeout=5.0), timeout=25.0)
                    except Exception as e:
                        self._ilk_baglanti = False
                        self._durum_yaz(bagli=False, metin="Bağlantı bekleniyor…")
                        self._log(T(f"Bağlanamadı: {_kisa(e, 70)}",
                                    f"Could not connect: {_kisa(e, 70)}"))
                        for _ in range(25):
                            if self._dur or self._birak:
                                break
                            await asyncio.sleep(0.1)
                        continue
                    if self._birak:
                        continue
                    self._ilk_baglanti = True
                    self._durum_yaz(bagli=True, metin="Bağlandı")
                    self._log(T(f"Bağlandı: {dev.address}", f"Connected: {dev.address}"))
                    try:
                        await self._tam_uygula(dev)
                    except Exception as e:
                        self._log(T(f"İlk uygulama hatası: {_kisa(e, 70)}",
                                    f"Initial apply error: {_kisa(e, 70)}"))
                        try:
                            await dev.disconnect()
                        except Exception:
                            pass
                        await asyncio.sleep(0.3)
                        continue
                    self._son_t = time.perf_counter()

                with self._kilit:
                    komutlar, self._kuyruk = self._kuyruk, []
                if self._birak:
                    continue
                try:
                    # Hızlı art arda renk tıklamalarında aradaki renkleri atla:
                    # yalnızca en son istenen renk uygulanır (gecikme birikmesin).
                    renk_indisleri = [i for i, k in enumerate(komutlar) if k and k[0] == "renk"]
                    if len(renk_indisleri) > 1:
                        atla = set(renk_indisleri[:-1])
                        komutlar = [k for i, k in enumerate(komutlar) if i not in atla]
                    for k in komutlar:
                        await self._komut(dev, k)
                    if self.tur == "tema" and self.tema_ad and not self.kapali:
                        await self._tema_kare(dev)
                    elif self.tur == "anim" and self.anim_ad and not self.kapali:
                        await self._anim_kare(dev)
                    elif self.tur == "ekran" and not self.kapali and not self._birak:
                        await self._ekran_kare(dev)
                except Exception as e:
                    self._log(T(f"BLE hatası: {_kisa(e, 70)}", f"BLE error: {_kisa(e, 70)}"))
                    self._durum_yaz(bagli=False, metin="Bağlantı koptu, yeniden bağlanıyor…")
                    try:
                        await dev.disconnect()
                    except Exception:
                        pass
                    await asyncio.sleep(0.3)
                    continue

                tema_aksin = self.tur == "tema" and bool(self.tema_ad) and not self.kapali
                anim_aksin = self.tur == "anim" and bool(self.anim_ad) and not self.kapali
                ekran_aksin = self.tur == "ekran" and not self.kapali
                await asyncio.sleep(1 / 30 if (tema_aksin or anim_aksin or ekran_aksin) else 0.025)
        finally:
            self._kapat_olayi.set()
            self._ekran_kapat()
            try:
                if dev.connected:
                    await dev.disconnect()
            except Exception:
                pass

    def run(self) -> None:
        try:
            asyncio.run(self._calis())
        except Exception as e:
            self._log(T(f"BLE işçisi durdu: {_kisa(e, 70)}", f"BLE worker stopped: {_kisa(e, 70)}"))

    # --- çerçeve gönderimleri ----------------------------------------------

    async def _yaz(self, dev: Strip, *cerceveler: bytes, tekrar: int = 2,
                   ara: float = 0.06) -> None:
        """Komut çerçevelerini güvenilir biçimde gönderir.

        Şeridin BLE modülü tek çerçeveleri ara sıra sessizce düşürebiliyor
        (yanıtsız yazmada daha sık). Bu yüzden statik/efekt/parlaklık gibi komut
        çerçeveleri kısa arayla birkaç kez tekrarlanır; aynı çerçevenin tekrarı
        zararsızdır. Tema/ekran animasyon kareleri hız için bunu kullanmaz.
        """
        son = len(cerceveler) - 1
        for fi, fr in enumerate(cerceveler):
            for i in range(max(1, tekrar)):
                await dev._write(fr)
                if i < tekrar - 1 or fi < son:
                    await asyncio.sleep(ara)

    async def _renk_moduna_gec(self, dev: Strip, zorla: bool = False) -> None:
        """Cihazı sabit renk moduna alır.

        Bağlantı kurulunca `zorla=True` ile çağrılır: uygulama kapalıyken ya da bağlantı
        düşüp yeniden kurulduğunda cihazın hangi modda olduğu bilinmez; efekt/müzik modunda
        kalmışsa renk çerçeveleri yok sayılır. Bu yüzden ilk bağlantıda statik mod çerçevesi
        her zaman gönderilir.
        """
        if zorla or self._cihaz_efekt:
            await self._yaz(dev, build_static())
            self._cihaz_efekt = False

    async def _statik_yaz(self, dev: Strip) -> None:
        # Rengi önce yaz: mod geçişi sırasında cihazın kayıtlı (pembe olabilen)
        # varsayılan rengi bir an görünmesin.
        cerceveler = [build_color_hs(self.h, self.s)]
        if self._cihaz_efekt:
            cerceveler += [build_static(), build_color_hs(self.h, self.s)]
            self._cihaz_efekt = False
        cerceveler.append(build_brightness(self.parlaklik))
        await self._yaz(dev, *cerceveler)
        self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))

    async def _efekt_yaz(self, dev: Strip) -> None:
        await self._yaz(dev, build_mode(int(self.efekt)),
                        build_speed(self.efekt_hiz),
                        build_direction(self.yon_ileri),
                        build_color_hs(self.h, self.s),
                        build_brightness(self.parlaklik))
        self._cihaz_efekt = True
        self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))

    async def _tema_kare(self, dev: Strip, zorla: bool = False) -> None:
        simdi = time.perf_counter()
        if self._son_t is None:
            self._son_t = simdi
        dt = min(0.25, max(0.0, simdi - self._son_t))
        self._son_t = simdi
        self._tema_t += dt * self.tema_hiz
        h, s, par = temalar.hesapla(self.tema_ad or "dune", self._tema_t)
        par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
        if zorla or self._son_tema_hs is None or _hs_fark(self._son_tema_hs, (h, s)) >= 1.0:
            await dev._write(build_color_hs(h, s), response=False)
            self._son_tema_hs = (h, s)
            self._yazim += 1
        if zorla or self._son_tema_par is None or self._son_tema_par != par_top:
            await dev._write(build_brightness(par_top), response=False)
            self._son_tema_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(h, s, par_top))

    async def _anim_kare(self, dev: Strip, zorla: bool = False) -> None:
        """Sabit renk hareketi (nefes/nabız/mum...): seçili rengin parlaklığını oynatır."""
        simdi = time.perf_counter()
        if self._son_t is None:
            self._son_t = simdi
        dt = min(0.25, max(0.0, simdi - self._son_t))
        self._son_t = simdi
        self._tema_t += dt * self.tema_hiz
        h, s, par = temalar.anim_hesapla(self.anim_ad or "breath", self._tema_t, self.h, self.s)
        par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
        if zorla or self._son_tema_hs is None or _hs_fark(self._son_tema_hs, (h, s)) >= 1.0:
            await dev._write(build_color_hs(h, s), response=False)
            self._son_tema_hs = (h, s)
            self._yazim += 1
        if zorla or self._son_tema_par is None or self._son_tema_par != par_top:
            await dev._write(build_brightness(par_top), response=False)
            self._son_tema_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(h, s, par_top))

    async def _tam_uygula(self, dev: Strip) -> None:
        if self.kapali:
            await self._yaz(dev, _kapatma_cercevesi())
            self._yayin_rgb((0, 0, 0))
            return
        if self.tur == "anim" and self.anim_ad:
            self._ekran_kapat()
            await self._renk_moduna_gec(dev, zorla=True)
            self._son_tema_hs = None
            self._son_tema_par = None
            self._son_t = time.perf_counter()
            await self._anim_kare(dev, zorla=True)
        elif self.tur == "tema" and self.tema_ad:
            self._ekran_kapat()
            await self._renk_moduna_gec(dev, zorla=True)
            self._son_tema_hs = None
            self._son_tema_par = None
            self._son_t = time.perf_counter()
            await self._tema_kare(dev, zorla=True)
        elif self.tur == "efekt" and self.efekt is not None:
            self._ekran_kapat()
            await self._efekt_yaz(dev)
        elif self.tur == "ekran":
            self._ekran_kapat()
            try:
                self._ekran_hazirla()
            except Exception as e:
                self._log(T(f"Ekran takibi başlatılamadı: {_kisa(e, 60)}",
                            f"Could not start screen tracking: {_kisa(e, 60)}"))
                self._ekran_kapat()
                self.tur = "static"
                await self._renk_moduna_gec(dev, zorla=True)
                await self._statik_yaz(dev)
                return
            await self._renk_moduna_gec(dev, zorla=True)
            await self._ekran_kare(dev, zorla=True)
        else:
            self._ekran_kapat()
            self.tur = "static"
            await self._renk_moduna_gec(dev, zorla=True)
            await self._statik_yaz(dev)

    async def _komut(self, dev: Strip, k: tuple) -> None:
        ad = k[0]
        if ad == "renk":
            r, g, b = int(k[1]), int(k[2]), int(k[3])
            self._ekran_kapat()
            animda = self.tur == "anim" and bool(self.anim_ad)
            self.tur = "anim" if animda else "static"
            self.statik_rgb = (r, g, b)
            self.h, self.s = rgb_den_hs(r, g, b)
            self.kapali = False
            if animda:
                # Renk hareketi sürerken yeni renk seçilirse hareket yeni renkle devam eder
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._anim_kare(dev, zorla=True)
            else:
                await self._statik_yaz(dev)
        elif ad == "parlaklik":
            pct = max(1, min(100, int(round(float(k[1])))))
            self.parlaklik = pct
            if self.kapali and pct > 1:
                self.kapali = False
                await self._tam_uygula(dev)
            elif self.kapali:
                pass
            elif self.tur == "tema" and self.tema_ad:
                # bir sonraki tema karesi yeni tavanla yazacak; hemen de yansıt
                if self._son_tema_hs is not None:
                    h, s, par = temalar.hesapla(self.tema_ad, self._tema_t)
                    par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
                    await dev._write(build_brightness(par_top), response=False)
                    self._son_tema_par = par_top
                    self._yayin_rgb(hsv_den_rgb(h, s, par_top))
            elif self.tur == "anim" and self.anim_ad:
                h, s, par = temalar.anim_hesapla(self.anim_ad, self._tema_t, self.h, self.s)
                par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
                await dev._write(build_brightness(par_top), response=False)
                self._son_tema_par = par_top
                self._yayin_rgb(hsv_den_rgb(h, s, par_top))
            elif self.tur == "ekran":
                await self._yaz(dev, build_brightness(self.parlaklik))
                self._ekran_son_par = self.parlaklik
                if self._ekran_hs is not None:
                    self._yayin_rgb(hsv_den_rgb(self._ekran_hs[0], self._ekran_hs[1], self.parlaklik))
            else:
                await self._yaz(dev, build_brightness(self.parlaklik))
                self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))
        elif ad == "kapat":
            self.kapali = True
            await self._yaz(dev, _kapatma_cercevesi())
            self._yazim += 1
            self._yayin_rgb((0, 0, 0))
            self._kapat_olayi.set()
        elif ad in ("sistem_kapat", "uyku_kapat"):
            # Windows kapanma/uyku: ışığı söndür; kapanmada döngüyü de bitir.
            self.kapali = True
            self._ekran_kapat()
            try:
                await self._yaz(dev, _kapatma_cercevesi())
            except Exception:
                pass
            self._yazim += 1
            self._yayin_rgb((0, 0, 0))
            if ad == "sistem_kapat":
                self._dur = True
                self._sistem_kapat_olayi.set()
            else:
                self._uyku_kapat_olayi.set()
        elif ad == "ac":
            self.kapali = False
            await self._tam_uygula(dev)
        elif ad == "tema":
            tema_id = k[1]
            if not tema_id:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "tema"
                self.tema_ad = str(tema_id)
                self.kapali = False
                self._tema_t = 0.0
                self._son_t = time.perf_counter()
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._renk_moduna_gec(dev)
                await self._tema_kare(dev, zorla=True)
        elif ad == "anim":
            anim_id = k[1]
            if not anim_id or anim_id not in temalar.ANIM_FONK:
                self._ekran_kapat()
                self.tur = "static"
                self.anim_ad = None
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "anim"
                self.anim_ad = str(anim_id)
                self.kapali = False
                self._tema_t = 0.0
                self._son_t = time.perf_counter()
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._renk_moduna_gec(dev)
                await self._anim_kare(dev, zorla=True)
        elif ad == "efekt":
            idx = k[1]
            if idx is None:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "efekt"
                self.efekt = int(idx)
                self.kapali = False
                await self._efekt_yaz(dev)
        elif ad == "ekran":
            kaynak = k[1] if len(k) > 1 else None
            if kaynak is None:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self.ekran_kaynak = "tum" if str(kaynak) == "tum" else "pencere"
                self._ekran_kapat()
                self.tur = "ekran"
                self.kapali = False
                try:
                    self._ekran_hazirla()
                except Exception as e:
                    self._log(T(f"Ekran takibi başlatılamadı: {_kisa(e, 60)}",
                                f"Could not start screen tracking: {_kisa(e, 60)}"))
                    self._ekran_kapat()
                    self.tur = "static"
                    await self._statik_yaz(dev)
                    return
                await self._renk_moduna_gec(dev)
                await self._ekran_kare(dev, zorla=True)
        elif ad == "ekran_kaynak":
            self.ekran_kaynak = "tum" if str(k[1]) == "tum" else "pencere"
            if self.tur == "ekran" and not self.kapali:
                self._ekran_hwnd = None
                self._ekran_sm = None
                self._ekran_hs = None
                self._ekran_son_hs = None
                self._ekran_son_par = None
                await self._ekran_kare(dev, zorla=True)
        elif ad == "efekt_hiz":
            self.efekt_hiz = max(0, min(100, int(round(float(k[1])))))
            if self.tur == "efekt" and not self.kapali:
                await self._yaz(dev, build_speed(self.efekt_hiz))
        elif ad == "tema_hiz":
            self.tema_hiz = max(0.25, min(3.0, float(k[1])))
        elif ad == "yon":
            self.yon_ileri = bool(k[1])
            if self.tur == "efekt" and not self.kapali:
                await self._yaz(dev, build_direction(self.yon_ileri))
        elif ad == "yeniden":
            await self._tam_uygula(dev)


# --- özel arayüz bileşenleri -------------------------------------------------

def _karistir(renk1, renk2, oran: float) -> tuple[int, int, int]:
    return tuple(int(round(a + (b - a) * oran)) for a, b in zip(renk1, renk2))


def _yuvarlak_yol(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                  r: float, renk: str) -> None:
    """Yuvarlak köşeli dikdörtgeni tek renkle doldurur."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r <= 0.5:
        cv.create_rectangle(x0, y0, x1, y1, fill=renk, outline="")
        return
    cv.create_rectangle(x0 + r, y0, x1 - r, y1, fill=renk, outline="")
    cv.create_rectangle(x0, y0 + r, x1, y1 - r, fill=renk, outline="")
    cv.create_oval(x0, y0, x0 + 2 * r, y0 + 2 * r, fill=renk, outline="")
    cv.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=renk, outline="")
    cv.create_oval(x0, y1 - 2 * r, x0 + 2 * r, y1, fill=renk, outline="")
    cv.create_oval(x1 - 2 * r, y1 - 2 * r, x1, y1, fill=renk, outline="")


def _yuvarlak_ciz(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                  r: float, fill: str, outline: str | None = None,
                  kalinlik: int = 1) -> None:
    """Yuvarlak köşeli dikdörtgen; istenirse ince çerçeveli."""
    if outline:
        k = max(1, int(kalinlik))
        for i in range(k):
            _yuvarlak_yol(cv, x0 + i, y0 + i, x1 - i, y1 - i, max(0.0, r - i), outline)
        _yuvarlak_yol(cv, x0 + k, y0 + k, x1 - k, y1 - k, max(0.0, r - k), fill)
    else:
        _yuvarlak_yol(cv, x0, y0, x1, y1, r, fill)


def _font_olcusu(font, metin: str) -> int:
    try:
        from tkinter import font as tkfont
        return tkfont.Font(font=font).measure(metin)
    except Exception:
        return len(metin) * 7


# Titreşimsiz (anti-aliased) yuvarlak biçimler: Tk Canvas çizimleri kenarları testere dişi
# gibi bırakıyordu; PIL ile büyük çizip küçülterek pürüzsüz görüntü üretiyoruz.
_FOTO_CACHE: dict = {}
_FOTO_MODUL = None


def _foto_modulu():
    global _FOTO_MODUL
    if _FOTO_MODUL is None:
        try:
            from PIL import Image, ImageDraw, ImageTk
            _FOTO_MODUL = (Image, ImageDraw, ImageTk)
        except Exception:
            _FOTO_MODUL = False
    return _FOTO_MODUL or None


def _yuvarlak_foto(w, h, r, dolgu: str, bg: str, kenar: str | None = None,
                   kalinlik: int = 1):
    """Köşeleri yumuşatılmış yuvarlak dikdörtgen görüntüsü (yoksa None)."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    r = max(0.0, min(float(r), w / 2.0, h / 2.0))
    kalinlik = max(1, int(kalinlik))
    anahtar = ("yuvarlak", w, h, round(r, 2), dolgu, bg, kenar, kalinlik)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    if len(_FOTO_CACHE) > 600:
        _FOTO_CACHE.clear()
    olcek = 4 if max(w, h) <= 240 else (3 if max(w, h) <= 720 else 2)
    W, H, R = w * olcek, h * olcek, r * olcek
    try:
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        if kenar:
            k = max(1, int(round(kalinlik * olcek)))
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=R, fill=kenar)
            d.rounded_rectangle((k, k, W - 1 - k, H - 1 - k),
                                radius=max(0.0, R - k), fill=dolgu)
        else:
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=R, fill=dolgu)
        img = img.resize((w, h), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


def _daire_foto(cap: int, renk: str):
    """Köşeleri yumuşatılmış küçük daire (saydam zeminli)."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    cap = max(1, int(cap))
    anahtar = ("daire", cap, renk)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    olcek = 4
    B = cap * olcek
    try:
        img = Image.new("RGBA", (B, B), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse((0, 0, B - 1, B - 1), fill=renk)
        img = img.resize((cap, cap), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


def _logo_foto(boyut: int):
    """Başlıktaki marka simgesi: yuvarlak koyu kare + ışıyan üç renkli nokta."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    boyut = max(8, int(boyut))
    anahtar = ("logo", boyut)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    olcek = 4
    B = boyut * olcek
    try:
        img = Image.new("RGB", (B, B), BG)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, B - 1, B - 1), radius=int(14 * olcek),
                            fill="#12152a", outline="#3b3f7a", width=olcek)
        zemin = (18, 21, 42)
        r = 5 * olcek
        for i, rk in enumerate(((255, 180, 84), (255, 92, 168), (124, 108, 255))):
            cx = B * (0.26 + i * 0.24)
            cy = B * 0.5
            hal = _karistir(zemin, rk, 0.30)
            d.ellipse((cx - r * 1.8, cy - r * 1.8, cx + r * 1.8, cy + r * 1.8), fill=hal)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=rk)
        img = img.resize((boyut, boyut), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


class YuvarlakKart(tk.Frame):
    """Yuvarlak köşeli, ince çerçeveli kart. İçerik çerçevesi: `.ic`."""

    def __init__(self, master, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                 ic_bosluk=(16, 13), **kw):
        super().__init__(master, bg=bg, **kw)
        self._bg = bg
        self._dolgu = dolgu
        self._cizgi = cizgi
        self._r = yaricap
        self._cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, takefocus=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self.ic = tk.Frame(self, bg=dolgu)
        px, py = ic_bosluk
        self.ic.pack(fill="both", expand=True, padx=S(px), pady=S(py))
        self.bind("<Configure>", self._ciz)

    def _ciz(self, _olay=None) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        self._cv.delete("all")
        foto = _yuvarlak_foto(w, h, S(self._r), self._dolgu, self._bg, self._cizgi, 1)
        if foto is not None:
            self._kart_foto = foto
            self._cv.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self._cv, 0, 0, w - 1, h - 1, S(self._r),
                          fill=self._dolgu, outline=self._cizgi)

    def kenar_ayarla(self, cizgi: str | None) -> None:
        if cizgi != self._cizgi:
            self._cizgi = cizgi
            self._ciz()


class Dugme(tk.Canvas):
    """Yuvarlak köşeli düz düğme (hover, seçili ve devre dışı durumları)."""

    def __init__(self, master, metin: str = "", komut=None, bg=CARD, renk=CARD3,
                 hover=CARD_HOVER, yazi=FG, kenar: str | None = BORDER, font=None,
                 yukseklik: int = 34, genislik: int | None = None,
                 yaricap: int | None = None, px: int = 16):
        self._font = font or f_g(10, True)
        self._px = S(px)
        self._otomatik = genislik is None
        gen = S(genislik) if genislik is not None else _font_olcusu(self._font, metin) + 2 * self._px
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, width=gen,
                         height=S(yukseklik), cursor="hand2", takefocus=0)
        self._bg = bg
        self._metin = metin
        self._komut = komut
        self._renk = renk
        self._hover = hover or renk
        self._yazi = yazi
        self._kenar = kenar
        self._yetkisiz = False
        self._hoverda = False
        self._basili = False
        self._yaricap = yaricap if yaricap is not None else int(yukseklik / 2)
        self._yukseklik = yukseklik
        self.bind("<Configure>", lambda e: self._ciz())
        self.bind("<Enter>", self._gir)
        self.bind("<Leave>", self._cik)
        self.bind("<Button-1>", self._bas)
        self.bind("<ButtonRelease-1>", self._birak)
        self._ciz()

    def _ciz(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1:
            w = int(self["width"])
        if h <= 1:
            h = int(self["height"])
        self.delete("all")
        if self._yetkisiz:
            renk, yazi, kenar = CARD2, DIM, None
        else:
            renk = self._hover if (self._hoverda or self._basili) else self._renk
            yazi, kenar = self._yazi, self._kenar
        r = min(S(self._yaricap), h / 2.0)
        foto = _yuvarlak_foto(w, h, r, renk, self._bg, kenar, S(1))
        if foto is not None:
            self._dugme_foto = foto
            self.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self, 0, 0, w - 1, h - 1, r, fill=renk, outline=kenar)
        self.create_text(w / 2.0, h / 2.0, text=self._metin, fill=yazi, font=self._font)

    def _gir(self, _olay=None) -> None:
        if self._yetkisiz:
            return
        self._hoverda = True
        self._ciz()

    def _cik(self, _olay=None) -> None:
        self._hoverda = False
        self._basili = False
        self._ciz()

    def _bas(self, _olay=None) -> None:
        if self._yetkisiz:
            return
        self._basili = True
        self._ciz()

    def _birak(self, olay=None) -> None:
        if self._yetkisiz:
            return
        basiliydi = self._basili
        self._basili = False
        self._ciz()
        if basiliydi and olay is not None:
            if 0 <= olay.x <= self.winfo_width() and 0 <= olay.y <= self.winfo_height():
                if self._komut is not None:
                    self._komut()

    def ayarla(self, metin=_AYNI, renk=_AYNI, hover=_AYNI, yazi=_AYNI, kenar=_AYNI,
               yetkisiz=_AYNI, komut=_AYNI) -> None:
        if metin is not _AYNI and metin != self._metin:
            self._metin = str(metin)
            if self._otomatik:
                self.configure(width=_font_olcusu(self._font, self._metin) + 2 * self._px)
        if renk is not _AYNI:
            self._renk = renk
            if hover is _AYNI:
                self._hover = renk
        if hover is not _AYNI:
            self._hover = hover or self._renk
        if yazi is not _AYNI:
            self._yazi = yazi
        if kenar is not _AYNI:
            self._kenar = kenar
        if yetkisiz is not _AYNI:
            self._yetkisiz = bool(yetkisiz)
            if self._yetkisiz:
                self._hoverda = False
                self._basili = False
        if komut is not _AYNI:
            self._komut = komut
        try:
            self.configure(cursor="arrow" if self._yetkisiz else "hand2")
        except Exception:
            pass
        self._ciz()

    def sec(self, secili: bool, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
            yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2, hover=CARD3,
            yazi=MUTED, kenar=BORDER) -> None:
        """Seçili / seçili değil görünümünü tek çağrıda uygular."""
        if secili:
            self.ayarla(renk=renk_sec, hover=hover_sec, yazi=yazi_sec, kenar=kenar_sec)
        else:
            self.ayarla(renk=renk, hover=hover, yazi=yazi, kenar=kenar)


class Pil(tk.Canvas):
    """Başlıktaki hap biçimli durum / canlı renk rozeti."""

    def __init__(self, master, bg=BG, yukseklik: int = 34, genislik: int | None = None,
                 nokta: bool = False, font=None, dolgu=CARD, yazi=FG,
                 kenar=BORDER, metin: str = ""):
        self._otomatik = genislik is None
        self._font = font or f_g(9, True)
        self._nokta = nokta
        self._yukseklik_px = S(yukseklik)
        self._genislik_px = S(genislik) if genislik is not None else S(140)
        super().__init__(master, bg=bg, highlightthickness=0, bd=0,
                         width=self._genislik_px, height=self._yukseklik_px, takefocus=0)
        self._bg = bg
        self._dolgu, self._yazi, self._kenar = dolgu, yazi, kenar
        self._nokta_renk = WARN
        self._metin = metin
        self.bind("<Configure>", lambda e: self._ciz())

    def _gerekli_genislik(self) -> int:
        gen = _font_olcusu(self._font, self._metin) + S(30)
        if self._nokta:
            gen += S(15)
        return gen

    def ayarla(self, metin: str, dolgu=_AYNI, yazi=_AYNI, kenar=_AYNI,
               nokta_renk=_AYNI) -> None:
        self._metin = str(metin)
        if dolgu is not _AYNI:
            self._dolgu = dolgu
        if yazi is not _AYNI:
            self._yazi = yazi
        if kenar is not _AYNI:
            self._kenar = kenar
        if nokta_renk is not _AYNI:
            self._nokta_renk = nokta_renk
        if self._otomatik:
            gen = self._gerekli_genislik()
            if gen != self._genislik_px:
                self._genislik_px = gen
                self.configure(width=gen)
        self._ciz()
        if self._otomatik:
            try:
                self.after_idle(self._genislik_duzelt)
            except Exception:
                pass

    def _genislik_duzelt(self) -> None:
        """Gerçek çizilmiş yazı kutusuna göre hap genişliğini gerekiyorsa büyütür.

        tkfont ölçümü bazı DPI/font ortamlarında çizimden dar kalabiliyor; bu
        yüzden nihai genişlik canvas'taki gerçek metin bbox'ından alınır.
        """
        if not self._otomatik:
            return
        try:
            tid = None
            for i in self.find_all():
                if self.type(i) == "text":
                    tid = i
            if tid is None:
                return
            bb = self.bbox(tid)
            if not bb:
                return
            x = S(15) + (S(15) if self._nokta else 0)
            gerekli = int(bb[2] + x)
            if gerekli > self._genislik_px:
                self._genislik_px = gerekli
                self.configure(width=gerekli)
                self._ciz()
        except Exception:
            pass

    def _ciz(self) -> None:
        gercek_w = self.winfo_width()
        w = gercek_w if gercek_w > 1 else self._genislik_px
        h = self.winfo_height()
        if h <= 1:
            h = self._yukseklik_px
        self.delete("all")
        foto = _yuvarlak_foto(w, h, h / 2.0, self._dolgu, self._bg, self._kenar, 1)
        if foto is not None:
            self._pil_foto = foto
            self.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self, 0, 0, w - 1, h - 1, h / 2.0, fill=self._dolgu,
                          outline=self._kenar)
        x = S(15)
        if self._nokta:
            cy = h / 2.0
            daire = _daire_foto(S(8), self._nokta_renk)
            if daire is not None:
                self._nokta_foto = daire
                self.create_image(x - S(4), cy - S(4), image=daire, anchor="nw")
            else:
                self.create_oval(x - S(4), cy - S(4), x + S(4), cy + S(4),
                                 fill=self._nokta_renk, outline="")
            x += S(15)
        tid = self.create_text(x, h / 2.0, text=self._metin, fill=self._yazi,
                               font=self._font, anchor="w")
        # Bazı DPI/font ortamlarında tkfont ölçümü çizimden dar kalabiliyor;
        # gerçek çizim kutusuna (bbox) göre genişliği büyüt ya da yazıyı sığdır.
        try:
            bb = self.bbox(tid)
        except Exception:
            bb = None
        if bb and self._otomatik:
            # Canvas pack tarafından sıkıştırıldıysa yazı taşmasın: sığacak kadar küçült.
            kullanilabilir = max(1, w - 2 * x)
            metin_w = max(1, bb[2] - bb[0])
            if metin_w > kullanilabilir and isinstance(self._font, tuple) and len(self._font) >= 2:
                boyut = self._font[1]
                if isinstance(boyut, int):
                    k = max(0.5, kullanilabilir / metin_w)
                    yeni = max(6, int(round(abs(boyut) * k)))
                    if yeni < abs(boyut):
                        self.itemconfigure(tid, font=(self._font[0], -yeni) + tuple(self._font[2:]))


class Kaydirak(tk.Canvas):
    """İnce, yuvarlak, koyu temalı sürgü; isteğe bağlı renk gradyanı."""

    def __init__(self, master, alt=0.0, ust=100.0, deger=50.0, adim=1.0,
                 komut=None, renk=ACCENT, bg=CARD, genislik=200, yukseklik=28,
                 gradyan=None):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, relief="flat",
                         width=S(genislik), height=S(yukseklik), cursor="hand2", takefocus=0)
        self.alt, self.ust, self.adim = float(alt), float(ust), float(adim)
        self.komut = komut
        self.renk = renk
        self.gradyan = gradyan
        self._bg = bg
        self.deger = self._sinirla(deger)
        self._suruyor = False
        self._hoverda = False
        self.bind("<Configure>", lambda e: self._ciz())
        self.bind("<Button-1>", self._bas)
        self.bind("<B1-Motion>", self._surukle)
        self.bind("<ButtonRelease-1>", self._birak)
        self.bind("<Enter>", self._gir)
        self.bind("<Leave>", self._cik)
        self._ciz()

    def _gir(self, _olay=None) -> None:
        self._hoverda = True
        self._ciz()

    def _cik(self, _olay=None) -> None:
        self._hoverda = False
        self._ciz()

    def _sinirla(self, d: float) -> float:
        d = max(self.alt, min(self.ust, float(d)))
        if self.adim > 0:
            d = self.alt + round((d - self.alt) / self.adim) * self.adim
            d = max(self.alt, min(self.ust, d))
        return d

    def _oran(self) -> float:
        aralik = self.ust - self.alt
        return 0.0 if aralik <= 0 else (self.deger - self.alt) / aralik

    def _olcu(self) -> tuple[int, int]:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = int(self["width"])
        if h <= 1:
            h = int(self["height"])
        return w, h

    def _ciz_foto(self, w: int, h: int) -> bool:
        """Sürgüyü PIL ile titreşimsiz çizer (ince ray, yumuşak topuz, hâle)."""
        mod = _foto_modulu()
        if not mod:
            return False
        Image, ImageDraw, ImageTk = mod
        ss = 4 if w <= 260 else 3
        W, H = w * ss, h * ss
        pad = S(10) * ss
        cy = H / 2.0
        kal = S(5) * ss
        x = pad + (W - 2 * pad) * self._oran()
        try:
            img = Image.new("RGB", (W, H), self._bg)
            d = ImageDraw.Draw(img)
            y0, y1 = cy - kal / 2.0, cy + kal / 2.0
            if self.gradyan:
                x0 = float(pad)
                x1 = float(W - pad)
                gw = max(1, int(round(x1 - x0)))
                c0, c1 = rgb_hex(self.gradyan[0]), rgb_hex(self.gradyan[1])
                serit = Image.new("RGB", (gw, 1))
                serit.putdata([_karistir(c0, c1, i / max(1, gw - 1)) for i in range(gw)])
                kh = max(1, int(round(kal)))
                serit = serit.resize((gw, kh), Image.NEAREST)
                maske = Image.new("L", (gw, kh), 0)
                ImageDraw.Draw(maske).rounded_rectangle(
                    (0, 0, gw - 1, kh - 1), radius=min(kh, gw) / 2.0, fill=255)
                img.paste(serit, (int(round(x0)), int(round(y0))), maske)
            else:
                rr = kal / 2.0
                d.rounded_rectangle((pad, y0, W - pad, y1), radius=rr, fill=TRACK)
                if x > pad + kal / 2.0:
                    d.rounded_rectangle((pad, y0, x, y1),
                                        radius=min(rr, max(1.0, (x - pad) / 2.0)),
                                        fill=self.renk)
            d = ImageDraw.Draw(img)
            r = (S(7) if not self._suruyor else S(8)) * ss
            r = min(r, H / 2.0 - S(2) * ss)
            zemin = rgb_hex(self._bg)
            renk = rgb_hex(self.renk)
            if self._suruyor or self._hoverda:
                r2 = r + S(6) * ss
                d.ellipse((x - r2, cy - r2, x + r2, cy + r2),
                          fill=hex_rgb(_karistir(zemin, renk, 0.38)))
            halka = r + max(1, S(2)) * ss
            d.ellipse((x - halka, cy - halka, x + halka, cy + halka), fill=self.renk)
            d.ellipse((x - r, cy - r, x + r, cy + r), fill="#ffffff")
            foto = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
        except Exception:
            return False
        self._kay_foto = foto
        self.delete("all")
        self.create_image(0, 0, image=foto, anchor="nw")
        return True

    def _ciz(self) -> None:
        w, h = self._olcu()
        w, h = max(1, int(w)), max(1, int(h))
        if self._ciz_foto(w, h):
            return
        self.delete("all")
        pad = S(10)
        cy = h / 2.0
        kal = S(5)
        x = pad + (w - 2 * pad) * self._oran()
        if self.gradyan:
            c0 = rgb_hex(self.gradyan[0])
            c1 = rgb_hex(self.gradyan[1])
            x0, x1 = float(pad), float(w - pad)
            for i in range(int(x0), int(x1) + 1):
                t = (i - x0) / max(1.0, x1 - x0)
                self.create_line(i, cy - kal / 2.0, i, cy + kal / 2.0,
                                 fill=hex_rgb(_karistir(c0, c1, t)), width=1)
            rr = kal / 2.0
            self.create_oval(x0 - rr, cy - rr, x0 + rr, cy + rr, fill=hex_rgb(c0), outline="")
            self.create_oval(x1 - rr, cy - rr, x1 + rr, cy + rr, fill=hex_rgb(c1), outline="")
        else:
            self.create_line(pad, cy, w - pad, cy, width=kal, fill=TRACK, capstyle=tk.ROUND)
            if x > pad + 1:
                self.create_line(pad, cy, x, cy, width=kal, fill=self.renk, capstyle=tk.ROUND)
        r = S(8) if not self._suruyor else S(9)
        if self._suruyor or self._hoverda:
            self.create_oval(x - r - S(4), cy - r - S(4), x + r + S(4), cy + r + S(4),
                             fill=self.renk, outline="")
        self.create_oval(x - r, cy - r, x + r, cy + r, fill="#ffffff", outline="#ffffff",
                         width=S(2))

    def _deger_hesapla(self, x: int) -> float:
        w, _h = self._olcu()
        pad = S(10)
        oran = 0.0 if w - 2 * pad <= 0 else (x - pad) / (w - 2 * pad)
        oran = max(0.0, min(1.0, oran))
        return self._sinirla(self.alt + oran * (self.ust - self.alt))

    def _uygula(self, x: int) -> None:
        yeni = self._deger_hesapla(x)
        if abs(yeni - self.deger) > 1e-9:
            self.deger = yeni
            self._ciz()
            if self.komut is not None:
                self.komut(self.deger)

    def _bas(self, olay) -> None:
        self._suruyor = True
        self._uygula(olay.x)
        self._ciz()

    def _surukle(self, olay) -> None:
        self._uygula(olay.x)

    def _birak(self, olay) -> None:
        self._suruyor = False
        self._uygula(olay.x)
        self._ciz()

    def ayarla(self, deger: float, tetikle: bool = False) -> None:
        yeni = self._sinirla(deger)
        self.deger = yeni
        self._ciz()
        if tetikle and self.komut is not None:
            self.komut(self.deger)


# --- uygulama ----------------------------------------------------------------

class SistemKapanmaIzleyici:
    """Gizli üst düzey pencere: Windows kapanırken/uyurken/uyanırken haber verir.

    - WM_ENDSESSION (bilgisayarı kapatma / oturumu kapatma) -> cb("kapanma")
    - PBT_APMSUSPEND (uyku)                                 -> cb("uyku")
    - PBT_APMRESUMEAUTOMATIC / PBT_APMRESUMESUSPEND         -> cb("uyanis")
    """

    WM_CLOSE = 0x0010
    WM_DESTROY = 0x0002
    WM_QUERYENDSESSION = 0x0011
    WM_ENDSESSION = 0x0016
    WM_DISPLAYCHANGE = 0x007E
    WM_POWERBROADCAST = 0x0218
    PBT_APMSUSPEND = 0x0004
    PBT_APMRESUMESUSPEND = 0x0007
    PBT_APMRESUMEAUTOMATIC = 0x0012

    def __init__(self, cb, log):
        self.cb = cb
        self._log = log
        self._hwnd = None
        self._wndproc = None
        self._thread = None

    def basla(self) -> None:
        self._thread = threading.Thread(target=self._calis, name="glowdeck-kapanma", daemon=True)
        self._thread.start()

    def durdur(self) -> None:
        try:
            if self._hwnd:
                ctypes.windll.user32.PostMessageW(self._hwnd, self.WM_CLOSE, 0, 0)
        except Exception:
            pass

    def _calis(self) -> None:
        try:
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_longlong, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
            )

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [
                    ("style", wintypes.UINT),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", wintypes.HINSTANCE),
                    ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE),
                    ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR),
                    ("lpszClassName", wintypes.LPCWSTR),
                ]

            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.DefWindowProcW.restype = ctypes.c_longlong
            user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
            ]
            user32.CreateWindowExW.restype = wintypes.HWND
            user32.RegisterClassW.argtypes = [ctypes.c_void_p]
            user32.DestroyWindow.argtypes = [wintypes.HWND]
            user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
            user32.PostQuitMessage.argtypes = [ctypes.c_int]
            user32.GetMessageW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT]
            user32.GetMessageW.restype = ctypes.c_int
            user32.TranslateMessage.argtypes = [ctypes.c_void_p]
            user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
            user32.DispatchMessageW.restype = ctypes.c_longlong
            kernel32.GetModuleHandleW.restype = wintypes.HMODULE

            def wndproc(hwnd, msg, wp, lp):
                try:
                    if msg == self.WM_QUERYENDSESSION:
                        # Kapanma/session kapanışı onaylanmadan hemen önce söndür:
                        # BLE radyosu ve süreç hâlâ ayakta, ~5 sn süre var.
                        self.cb("kapanma")
                        return 1
                    if msg == self.WM_ENDSESSION:
                        if wp:
                            self.cb("kapanma")  # yedek (idempotent)
                        return 0
                    if msg == self.WM_DISPLAYCHANGE:
                        # Monitör çözünürlüğü/yerleşimi değişti: arayüzü yeniden sığdır.
                        self.cb("ekran")
                        return 0
                    if msg == self.WM_POWERBROADCAST:
                        if wp == self.PBT_APMSUSPEND:
                            self.cb("uyku")
                            return 1
                        if wp in (self.PBT_APMRESUMEAUTOMATIC, self.PBT_APMRESUMESUSPEND):
                            self.cb("uyanis")
                            return 1
                    if msg == self.WM_CLOSE:
                        user32.DestroyWindow(hwnd)
                        return 0
                    if msg == self.WM_DESTROY:
                        user32.PostQuitMessage(0)
                        return 0
                except Exception:
                    pass
                return user32.DefWindowProcW(hwnd, msg, wp, lp)

            self._wndproc = WNDPROC(wndproc)
            hinst = kernel32.GetModuleHandleW(None)
            sinif = f"GlowDeckKapanma_{os.getpid()}"
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = sinif
            user32.RegisterClassW(ctypes.byref(wc))
            hwnd = user32.CreateWindowExW(0, sinif, "GlowDeckKapanma", 0, 0, 0, 0, 0,
                                          None, None, hinst, None)
            if not hwnd:
                self._log(T("Kapanma izleyicisi kurulamadı", "Could not start shutdown watcher"))
                return
            self._hwnd = hwnd
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            self._log(T(f"Kapanma izleyici hatası: {_kisa(e, 60)}",
                        f"Shutdown watcher error: {_kisa(e, 60)}"))


class KontrolUygulamasi:
    def __init__(self, root: tk.Tk, gizli: bool = False):
        self.root = root
        self._gizli_baslangic = bool(gizli)
        self.root.withdraw()
        self.root.title(T("GlowDeck", "GlowDeck"))
        self.root.configure(bg=BG)
        _ikon_hazirla()
        try:
            if IKON_DOSYA.exists():
                self.root.iconbitmap(default=str(IKON_DOSYA))
        except Exception:
            pass
        _fontlari_sec(self.root)
        self._stil_kur()

        # arka plan / tepsi durumu
        self._arka_planda = False
        self._cikis_yapiliyor = False
        self._cikis_bitti = False
        self._tepsi = None
        self._tepsi_bildirdi = False
        self._ui_kuyruk: queue.Queue = queue.Queue()
        self._goster_olayi = _olay_olustur(GOSTER_OLAYI)
        self._cikis_olayi = _olay_olustur(CIKIS_OLAYI)

        self._log_kilit = threading.Lock()
        self._son_mesaj = T("Hazır", "Ready")
        self.ayar = self._ayar_yukle()

        # sahneler / zamanlama / kısayollar / güncelleme durumu
        self._sahneler = sahneleri_oku(self.ayar.get("sahneler"))
        self._playlist_aktif = bool(self.ayar.get("playlist", False))
        self._playlist_sira = -1
        self._playlist_sonraki = 0.0
        self._zaman_son_durum: str | None = "normal"
        self._zaman_yedek: dict | None = None
        self._zaman_kapatti = False
        self._zaman_son_kontrol = 0.0
        self._son_sahne_metni: str | None = None
        self._guncelleme_surum: str | None = None
        self._guncelleme_job = None
        self._kisayol_thread = None
        self._ayar_penceresi = None

        # açılışta arka plan ambiyansı varsa: gizli (tepsi) başlangıçta onu koru, normal açılışta devral
        ok, pid, mod = ambiyans_calisiyor()
        self._arka_ambiyans_korundu = bool(ok and gizli)
        if ok and not self._arka_ambiyans_korundu:
            self._log_yaz(T(f"Arka plan ambiyansı devralındı (pid {pid}, mod {mod})",
                            f"Background ambience taken over (pid {pid}, mode {mod})"))
            ambiyans_durdur()
            time.sleep(0.45)  # cihazın yeniden reklam vermesi için kısa bekleme

        self.ambiyans_aktif = False
        self.ambiyans_mod = self.ayar.get("ambiyans_mod") or "dune"
        if self.ambiyans_mod not in AMB_ETIKET:
            self.ambiyans_mod = "dune"
        self._amb_islemi_suruyor = False
        self._amb_kuyruk: queue.Queue = queue.Queue()
        self._islem_kilit = threading.Lock()

        # arayüz durumu
        rgb = self.ayar.get("rgb") or KONTROL_VARSAYILAN["rgb"]
        try:
            self._rgb = [max(0, min(255, int(rgb[0]))), max(0, min(255, int(rgb[1]))), max(0, min(255, int(rgb[2])))]
        except Exception:
            self._rgb = list(KONTROL_VARSAYILAN["rgb"])
        self.parlaklik = max(1, min(100, int(self.ayar.get("parlaklik", 100) or 100)))
        self.acik = True
        self.tema_hiz = max(0.25, min(3.0, float(self.ayar.get("tema_hiz", 1.0) or 1.0)))
        self.efekt_hiz = max(0, min(100, int(self.ayar.get("efekt_hiz", 50) or 50)))
        self.yon_ileri = bool(self.ayar.get("yon_ileri", True))
        self._tema_aktif = self.ayar.get("tema") if self.ayar.get("tema") in temalar.TEMA_FONK else None
        self._efekt_aktif = self.ayar.get("efekt")
        if self._efekt_aktif is not None:
            try:
                self._efekt_aktif = int(self._efekt_aktif)
            except Exception:
                self._efekt_aktif = None
            if self._efekt_aktif is not None and not (1 <= self._efekt_aktif <= 117):
                self._efekt_aktif = None
        self._anim_aktif = self.ayar.get("anim") if self.ayar.get("anim") in temalar.ANIM_FONK else None
        tur = self.ayar.get("tur") or "static"
        if tur not in ("static", "tema", "efekt", "ekran", "anim"):
            tur = "static"
        if tur == "tema" and self._tema_aktif is None:
            tur = "static"
        if tur == "efekt" and self._efekt_aktif is None:
            tur = "static"
        if tur == "anim" and self._anim_aktif is None:
            tur = "static"
        if tur != "tema":
            self._tema_aktif = self._tema_aktif if tur == "tema" else None
        if tur != "efekt":
            self._efekt_aktif = None
        if tur != "anim":
            self._anim_aktif = None
        self._ilk_tur = tur
        self.ekran_kaynak = "tum" if str(self.ayar.get("ekran_kaynak") or "") == "tum" else "pencere"
        self.ekran_aktif = (tur == "ekran")

        # debounce durumları
        self._renk_job = None
        self._parlak_job = None
        self._efekt_hiz_job = None
        self._bekleyen_renk = None
        self._bekleyen_parlak = None
        self._bekleyen_efekt_hiz = None
        self._son_canli = None
        self._son_canli_mod: tuple | None = None
        self._son_baglanti_metni = None
        self._son_baglanti_rengi = None
        self._son_amb_metni = None
        self._son_ekran_metni = None
        self._son_kasa_metin = None
        self._son_kasa_nokta = None
        self._amb_yeniden_job = None

        # kasa ışıkları (OpenRGB) ayarları
        self.kasa_senkron = bool(self.ayar.get("kasa_senkron", True))
        self.kasa_acik = bool(self.ayar.get("kasa_acik", True))
        # çevre birimi ışıkları (klavye + fare) ayarları
        self.klavye_senkron = bool(self.ayar.get("klavye_senkron", True))
        self.fare_senkron = bool(self.ayar.get("fare_senkron", True))
        self._son_cevre_metin = None
        self._son_cevre_nokta = None

        self._efekt_etiketleri, self._efekt_esle = efekt_listesi()
        self._kur_arayuz()
        self._ekrana_sigdir()

        # kasa (OpenRGB) + çevre birimleri (yerel HID + OpenRGB) sürücüleri
        self.kasa = None
        self.cevre = None
        self.ble = None
        self._isik_suruculerini_baslat()

        self.ble = BleKontrol(self._mac_oku(), self._ble_baslangic(), log_cb=self._log_yaz,
                              kasa=self.kasa, cevre=self.cevre)
        if self._arka_ambiyans_korundu:
            # Arka plan ambiyansı şeridi sürmeye devam eder; uygulama şeride bağlanmaz,
            # renkleri UDP köprüsüyle alıp kasa/klavye/fareye iletir.
            self.ble.birak()
            self._log_yaz(T(f"Arka plan ambiyansı korunuyor (pid {pid}, mod {mod}) — "
                            "kasa/klavye/fare şeridi takip eder",
                            f"Background ambience kept (pid {pid}, mode {mod}) — "
                            "case/keyboard/mouse follow the strip"))
        self.ble.start()
        # Ambiyans canlı renk köprüsü (kasa/klavye/fare takibi için)
        self._amb_renk_dinleyici = AmbiyansRenkDinleyici()
        self._amb_renk_dinleyici.start()
        self._amb_renk_son_iletilen: tuple[int, int, int] | None = None

        # Windows kapanma / uyku / uyanma / ekran değişimi bildirimleri
        self._sistem_kilit = threading.Lock()
        self._sistem_kapaniyor = False
        self._uyku_on_kapali = False
        self._uyku_kasa_kapali = False
        self._uyku_cevre_kapali = False
        self._uyku_son_rgb = (0, 0, 0)
        self._kapanma_izleyici = SistemKapanmaIzleyici(self._sistem_olayi, self._log_yaz)
        self._kapanma_izleyici.basla()

        # X düğmesi uygulamayı kapatmaz: pencere tepsiye küçülür, LED kontrolü arka planda sürer
        self.root.protocol("WM_DELETE_WINDOW", self.pencereyi_gizle)
        self.root.after(60, self._periyodik)
        self.root.after(700, self._ambiyans_yokla)
        if self._gizli_baslangic:
            self.root.withdraw()  # tepside başla; simgeye tıklayınca pencere açılır
        else:
            self.root.deiconify()
        try:
            self.root.update_idletasks()
        except Exception:
            pass
        self._koyu_baslik_cubugu()
        self._tepsi_baslat()
        self._kisayollari_baslat()
        if self.ayar.get("guncelleme_kontrol", True):
            self._guncelleme_job = self.root.after(6000, lambda: self._guncelleme_denetle(elle=False))

    # --- dosyalar -----------------------------------------------------------

    def _ayar_yukle(self) -> dict:
        a = dict(KONTROL_VARSAYILAN)
        try:
            if KONTROL_AYAR.exists():
                veri = json.loads(KONTROL_AYAR.read_text(encoding="utf-8"))
                if isinstance(veri, dict):
                    a.update(veri)
        except Exception:
            pass
        a["ambiyans_mod"] = mod_duzelt(a.get("ambiyans_mod") or "dune", "dune")
        return a

    def _ble_baslangic(self) -> dict:
        b = dict(self.ayar)
        b["tur"] = self._ilk_tur
        b["tema"] = self._tema_aktif or self.ayar.get("tema") or "dune"
        b["efekt"] = self._efekt_aktif
        b["anim"] = self._anim_aktif
        b["rgb"] = list(self._rgb)
        b["parlaklik"] = self.parlaklik
        b["tema_hiz"] = self.tema_hiz
        b["efekt_hiz"] = self.efekt_hiz
        b["yon_ileri"] = self.yon_ileri
        b["ekran_kaynak"] = self.ekran_kaynak
        return b

    def _mac_oku(self) -> str | None:
        try:
            a = json.loads(AYAR_DOSYA.read_text(encoding="utf-8"))
            mac = str(a.get("mac") or "").strip()
            return mac or None
        except Exception:
            return None

    def _ayar_kaydet(self) -> None:
        try:
            snap = self.ble.snapshot()
            # Gece modu / zamanlanmış kapatma sırasında canlı durum yerine kullanıcının
            # gündüz durumu kaydedilir; böylece yeniden açılışta da doğru hâl korunur.
            kaynak = self._zaman_yedek if isinstance(self._zaman_yedek, dict) else snap
            a = dict(self.ayar)
            a.update({
                "tur": kaynak.get("tur", snap["tur"]), "rgb": list(kaynak.get("rgb", snap["rgb"])),
                "parlaklik": kaynak.get("parlaklik", snap["parlaklik"]),
                "tema": kaynak.get("tema", snap["tema"]),
                "tema_hiz": kaynak.get("tema_hiz", snap["tema_hiz"]),
                "efekt": kaynak.get("efekt", snap["efekt"]),
                "efekt_hiz": kaynak.get("efekt_hiz", snap["efekt_hiz"]),
                "anim": kaynak.get("anim", snap.get("anim")),
                "yon_ileri": kaynak.get("yon_ileri", snap["yon_ileri"]),
                "ekran_kaynak": kaynak.get("ekran_kaynak", snap["ekran_kaynak"]),
                "ambiyans_mod": self.ambiyans_mod,
                "zamanlama": self.ayar.get("zamanlama", dict(VARSAYILAN_ZAMANLAMA)),
                "kisayol_acik": bool(self.ayar.get("kisayol_acik", True)),
                "guncelleme_kontrol": bool(self.ayar.get("guncelleme_kontrol", True)),
                "sahneler": [dict(s) for s in self._sahneler],
                "playlist": bool(self._playlist_aktif),
                "playlist_sn": int(self.ayar.get("playlist_sn", 30) or 30),
            })
            try:
                ka = self.kasa.ayarlar()
                a.update({"kasa_senkron": ka["kasa_senkron"], "kasa_acik": ka["kasa_acik"],
                          "kasa_renk": ka["kasa_renk"]})
            except Exception:
                pass
            if isinstance(self._zaman_yedek, dict):
                a["kasa_senkron"] = bool(self._zaman_yedek.get("kasa_senkron", True))
                a["kasa_acik"] = bool(self._zaman_yedek.get("kasa_acik", True))
            try:
                ca = self.cevre.ayarlar()
                a.update({"klavye_senkron": ca["klavye_senkron"], "klavye_renk": ca["klavye_renk"],
                          "fare_senkron": ca["fare_senkron"], "fare_renk": ca["fare_renk"]})
            except Exception:
                pass
            gecici = KONTROL_AYAR.with_suffix(".json.tmp")
            gecici.write_text(json.dumps(a, indent=4, ensure_ascii=False), encoding="utf-8")
            os.replace(gecici, KONTROL_AYAR)
        except Exception as e:
            self._log_yaz(T(f"Ayar kaydedilemedi: {_kisa(e, 50)}",
                            f"Could not save settings: {_kisa(e, 50)}"))

    # --- ışık sürücüleri (OpenRGB kasa + yerel HID / OpenRGB çevre birimleri) ---

    def _openrgb_secimleri(self) -> dict:
        return {
            "case": str(self.ayar.get("openrgb_case_device") or "").strip(),
            "keyboard": str(self.ayar.get("openrgb_keyboard_device") or "").strip(),
            "mouse": str(self.ayar.get("openrgb_mouse_device") or "").strip(),
        }

    def _isik_suruculerini_baslat(self) -> None:
        sec = self._openrgb_secimleri()
        ortak = {
            "kasa_senkron": bool(self.kasa_senkron), "kasa_acik": bool(self.kasa_acik),
            "kasa_renk": tuple(self._rgb),
            "klavye_senkron": bool(self.klavye_senkron),
            "fare_senkron": bool(self.fare_senkron),
            "renk": tuple(self._rgb),
            "openrgb_case_device": sec["case"],
            "openrgb_keyboard_device": sec["keyboard"],
            "openrgb_mouse_device": sec["mouse"],
            "openrgb_secimler": sec,
        }
        # kasa (OpenRGB: otomatik Monster/ASRock ya da seçilen cihaz(lar))
        self.kasa = kasa_mod.KasaIsik(log_cb=self._log_yaz, baslangic=ortak)
        self.kasa.start()
        # çevre birimleri: yerel HID (AJAZZ/Pusat) + OpenRGB klavye/fare
        self.cevre = cevre_mod.CevreIsik(log_cb=self._log_yaz, baslangic=ortak)
        self.cevre.start()
        if getattr(self, "ble", None) is not None:
            self.ble.kasa = self.kasa
            self.ble.cevre = self.cevre

    def _isik_suruculerini_yeniden_baslat(self) -> None:
        eski_cevre = getattr(self, "cevre", None)
        eski_kasa = getattr(self, "kasa", None)
        for eski in (eski_cevre, eski_kasa):
            if eski is None:
                continue
            try:
                eski.durdur(kapat=False, bekle=1.2)
            except Exception:
                pass
        self._son_kasa_metin = None
        self._son_kasa_nokta = None
        self._son_cevre_metin = None
        self._son_cevre_nokta = None
        self._isik_suruculerini_baslat()
        self._log_yaz(T("Işık sürücüleri yeni cihaz seçimiyle yeniden başlatıldı",
                        "Light drivers restarted with the new device selection"))

    def _log_yaz(self, mesaj: str) -> None:
        try:
            with self._log_kilit:
                self._son_mesaj = str(mesaj)
                _log_dondur(LOG_DOSYA)
            with open(LOG_DOSYA, "a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {mesaj}\n")
        except Exception:
            pass

    # --- stil / arayüz kurulumu --------------------------------------------

    def _stil_kur(self) -> None:
        stil = ttk.Style(self.root)
        try:
            stil.theme_use("clam")
        except Exception:
            pass
        stil.configure("GlowDeck.TCombobox",
                       fieldbackground=CARD2, background=CARD3, foreground=FG,
                       arrowcolor=MUTED, bordercolor=BORDER, lightcolor=BORDER,
                       darkcolor=BORDER, padding=S(7), arrowsize=S(11))
        stil.map("GlowDeck.TCombobox",
                 fieldbackground=[("readonly", CARD2), ("disabled", CARD)],
                 foreground=[("readonly", FG)],
                 selectbackground=[("readonly", CARD2)],
                 selectforeground=[("readonly", FG)],
                 background=[("active", CARD_HOVER), ("readonly", CARD3)],
                 arrowcolor=[("active", FG)],
                 bordercolor=[("focus", ACCENT), ("!focus", BORDER)])
        self.root.option_add("*TCombobox*Listbox.background", CARD2)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_DIM)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
        self.root.option_add("*TCombobox*Listbox.font", f_g(10))

    def _kart(self, ebeveyn, baslik: str, sag: str | None = None):
        dis = YuvarlakKart(ebeveyn, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                           ic_bosluk=(15, 10))
        ic = dis.ic
        ust = tk.Frame(ic, bg=CARD)
        ust.pack(fill="x", pady=(0, S(6)))
        tk.Label(ust, text=baslik.upper(), bg=CARD, fg=TITLE,
                 font=f_g(9, True)).pack(side="left")
        if sag:
            tk.Label(ust, text=sag, bg=CARD, fg=DIM,
                     font=f_g(8)).pack(side="right")
        return dis, ic

    def _dugme(self, ebeveyn, metin: str, komut, birincil: bool = False,
               genislik: int | None = None, yukseklik: int = 34, px: int = 16):
        if birincil:
            return Dugme(ebeveyn, metin=metin, komut=komut, bg=CARD, renk=ACCENT,
                         hover=ACCENT_HOVER, yazi=ACCENT_YAZI, kenar=None,
                         font=f_g(10, True), yukseklik=yukseklik, genislik=genislik, px=px)
        return Dugme(ebeveyn, metin=metin, komut=komut, bg=CARD, renk=CARD2,
                     hover=CARD3, yazi=FG, kenar=BORDER, font=f_g(10, True),
                     yukseklik=yukseklik, genislik=genislik, px=px)

    def _logo_ciz(self, cv: tk.Canvas) -> None:
        w = h = S(46)
        foto = _logo_foto(w)
        if foto is not None:
            self._logo_foto_ref = foto
            cv.create_image(0, 0, image=foto, anchor="nw")
            return
        _yuvarlak_ciz(cv, 0, 0, w - 1, h - 1, S(14), fill="#12152a", outline="#3b3f7a")
        zemin = (18, 21, 42)
        for i, rk in enumerate(("#ffb454", "#ff5ca8", "#7c6cff")):
            cx = w * (0.26 + i * 0.24)
            cy = h * 0.5
            rr = S(5)
            cv.create_oval(cx - rr - S(4), cy - rr - S(4), cx + rr + S(4), cy + rr + S(4),
                           fill=hex_rgb(_karistir(zemin, rgb_hex(rk), 0.3)), outline="")
            cv.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, fill=rk, outline="")

    def _kur_arayuz(self) -> None:
        kok = self.root
        # ---- başlık
        ust = tk.Frame(kok, bg=BG)
        ust.pack(fill="x", padx=S(20), pady=(S(14), S(12)))
        sol = tk.Frame(ust, bg=BG)
        sol.pack(side="left")
        logo = tk.Canvas(sol, width=S(46), height=S(46), bg=BG, highlightthickness=0, bd=0)
        logo.pack(side="left", padx=(0, S(12)))
        self._logo_ciz(logo)
        baslik_kutu = tk.Frame(sol, bg=BG)
        baslik_kutu.pack(side="left")
        tk.Label(baslik_kutu, text="GlowDeck", bg=BG, fg=FG,
                 font=f_b(21, True)).pack(anchor="w")
        tk.Label(baslik_kutu,
                 text=T("Kontrol Merkezi  ·  ışık, renk, tema ve ekran ambiyansı",
                        "Control Center  ·  light, color, themes & screen ambience"),
                 bg=BG, fg=MUTED, font=f_g(9)).pack(anchor="w", pady=(S(1), 0))

        sag = tk.Frame(ust, bg=BG)
        sag.pack(side="right")

        # çıkış (tamamen kapatır; X düğmesi tepsiye küçültür)
        self.btn_cikis = Dugme(sag, metin=T("Çıkış", "Exit"), komut=self._cikis_sor, bg=BG,
                               renk=CARD, hover=CARD2, yazi=MUTED, kenar=BORDER,
                               font=f_g(9, True), yukseklik=34, px=14)
        self.btn_cikis.pack(side="right")
        _ipucu_ekle(self.btn_cikis,
                    T("Uygulamayı tamamen kapatır; şeridi, kasa, klavye ve fare ışıklarını söndürür.\n"
                      "Pencereyi kapatmak (X) için arka planda çalışmaya devam eder.",
                      "Fully closes the app; turns off the strip, case, keyboard and mouse lights.\n"
                      "Closing the window (X) keeps it running in the background."))

        # dil değiştirme düğmesi (TR ↔ EN)
        self.btn_dil = Dugme(sag, metin=diller.dil_secili().upper(), komut=self._dili_degistir,
                             bg=BG, renk=CARD, hover=CARD2, yazi=MUTED, kenar=BORDER,
                             font=f_g(9, True), yukseklik=34, px=11)
        self.btn_dil.pack(side="right", padx=(0, S(8)))
        _ipucu_ekle(self.btn_dil,
                    T("Uygulama dili: Türkçe — tıkla: English",
                      "App language: English — click: Türkçe"))

        # ayarlar: zamanlama, gece modu, kısayollar, güncelleme denetimi
        self.btn_ayar = Dugme(sag, metin=T("⚙ Ayarlar", "⚙ Settings"),
                              komut=self._ayarlar_penceresi, bg=BG, renk=CARD, hover=CARD2,
                              yazi=MUTED, kenar=BORDER, font=f_g(9, True),
                              yukseklik=34, px=11)
        self.btn_ayar.pack(side="right", padx=(0, S(8)))
        _ipucu_ekle(self.btn_ayar,
                    T("Zamanlama, gece modu, global kısayollar ve güncelleme denetimi",
                      "Schedule, night mode, global hotkeys and update check"))

        # canlı renk / ambiyans önizlemesi
        self.canli_tuval = Pil(sag, bg=BG, yukseklik=34, genislik=None, font=f_m(9, True),
                               dolgu="#ffbe6e", yazi="#0b0a1e", kenar=BORDER,
                               metin=f"{T('CANLI', 'LIVE')}  #FFBE6E")
        self.canli_tuval.pack(side="right", padx=(0, S(8)))

        # bağlantı rozeti
        self.baglanti_pil = Pil(sag, bg=BG, yukseklik=34, genislik=None, nokta=True,
                                font=f_g(9, True), dolgu=CARD, yazi=FG, kenar=BORDER,
                                metin=T("Bağlanıyor…", "Connecting…"))
        self.baglanti_pil.pack(side="right", padx=(0, S(8)))

        # ---- sahne çubuğu (hazır + kayıtlı sahneler, playlist)
        self._kur_sahne_cubugu(kok)

        # ---- güç + parlaklık şeridi (her zaman görünür)
        self._kur_guc_karti(kok)

        # ---- sekmeler: Renk · Temalar & Efektler · Ekran & Ambiyans
        self._kur_sekme_cubugu(kok)

        # ---- sekme içerikleri (aynı hücrede yığılır; etkin olan öne alınır)
        govde = tk.Frame(kok, bg=BG)
        govde.pack(fill="both", expand=True, padx=S(20), pady=(0, S(4)))
        govde.rowconfigure(0, weight=1)
        govde.columnconfigure(0, weight=1)
        self._govde = govde
        if getattr(self, "_aktif_sekme", "renk") not in ("renk", "temalar", "ekran"):
            self._aktif_sekme = "renk"

        # 1) Renk sekmesi: sol renk kartı, sağ cihazlar kartı
        s_renk = tk.Frame(govde, bg=BG)
        s_renk.grid(row=0, column=0, sticky="nsew")
        s_renk.columnconfigure(0, weight=1, uniform="skol1")
        s_renk.columnconfigure(1, weight=1, uniform="skol1")
        s_renk.rowconfigure(0, weight=1)
        renk_sol = tk.Frame(s_renk, bg=BG)
        renk_sol.grid(row=0, column=0, sticky="nsew", padx=(0, S(10)))
        renk_sag = tk.Frame(s_renk, bg=BG)
        renk_sag.grid(row=0, column=1, sticky="nsew", padx=(S(10), 0))
        self._kur_renk_karti(renk_sol)
        self._kur_cihaz_karti(renk_sag)

        # 2) Temalar & Efektler sekmesi
        s_tema = tk.Frame(govde, bg=BG)
        s_tema.grid(row=0, column=0, sticky="nsew")
        s_tema.columnconfigure(0, weight=6, uniform="skol2")
        s_tema.columnconfigure(1, weight=5, uniform="skol2")
        s_tema.rowconfigure(0, weight=1)
        tema_sol = tk.Frame(s_tema, bg=BG)
        tema_sol.grid(row=0, column=0, sticky="nsew", padx=(0, S(10)))
        tema_sag = tk.Frame(s_tema, bg=BG)
        tema_sag.grid(row=0, column=1, sticky="nsew", padx=(S(10), 0))
        self._kur_tema_karti(tema_sol)
        self._kur_efekt_karti(tema_sag)

        # 3) Ekran & Ambiyans sekmesi
        s_ekran = tk.Frame(govde, bg=BG)
        s_ekran.grid(row=0, column=0, sticky="nsew")
        s_ekran.columnconfigure(0, weight=1, uniform="skol3")
        s_ekran.columnconfigure(1, weight=1, uniform="skol3")
        s_ekran.rowconfigure(0, weight=1)
        ekran_sol = tk.Frame(s_ekran, bg=BG)
        ekran_sol.grid(row=0, column=0, sticky="nsew", padx=(0, S(10)))
        ekran_sag = tk.Frame(s_ekran, bg=BG)
        ekran_sag.grid(row=0, column=1, sticky="nsew", padx=(S(10), 0))
        self._kur_ekran_karti(ekran_sol)
        self._kur_ambiyans_karti(ekran_sag)

        self._sekme_cerceveleri = {"renk": s_renk, "temalar": s_tema, "ekran": s_ekran}
        self._sekme_guncelle()

        # ---- alt bilgi çubuğu
        alt = tk.Frame(kok, bg=BG)
        alt.pack(fill="x", padx=S(22), pady=(S(2), S(12)))
        self.lbl_son = tk.Label(alt, text=T("Hazır", "Ready"), bg=BG, fg=MUTED,
                                font=f_g(8), anchor="w")
        self.lbl_son.pack(side="left")
        tk.Label(alt,
                 text=T("Pencereyi kapatınca arka planda çalışır  ·  tepsi simgesi",
                        "Keeps running in the background when closed  ·  tray icon"),
                 bg=BG, fg=DIM, font=f_g(8)).pack(side="right")
        tk.Label(alt, text="  ·  ", bg=BG, fg=DIM, font=f_g(8)).pack(side="right")
        self.lbl_destek = tk.Label(alt, text=T("♥ Destek Ol", "♥ Support"), bg=BG,
                                   fg=DESTEK_FG, font=f_g(8, True), cursor="hand2")
        self.lbl_destek.pack(side="right")
        self.lbl_destek.bind("<Button-1>", lambda _e: self._destek_ac())
        self.lbl_destek.bind("<Enter>", lambda _e: self.lbl_destek.config(fg=FG))
        self.lbl_destek.bind("<Leave>", lambda _e: self.lbl_destek.config(fg=DESTEK_FG))
        _ipucu_ekle(self.lbl_destek, T(
            "GitHub Sponsors sayfasını tarayıcıda açar — projeye destek olabilirsin.",
            "Opens the GitHub Sponsors page in your browser — you can support the project."))
        # yeni sürüm bağlantısı (güncelleme bulununca görünür)
        self.lbl_guncelle = tk.Label(alt, text="", bg=BG, fg=ACCENT2, font=f_g(8, True),
                                     cursor="hand2")
        self.lbl_guncelle.bind("<Button-1>", lambda _e: self._guncelleme_ac())
        _ipucu_ekle(self.lbl_guncelle, T("Yeni sürümü GitHub'dan indir",
                                         "Download the new version from GitHub"))

        # pencere boyutu
        self.root.update_idletasks()
        gen = self.root.winfo_reqwidth() + S(6)
        yuk = self.root.winfo_reqheight() + S(6)
        ekran_w = self.root.winfo_screenwidth()
        ekran_h = self.root.winfo_screenheight()
        gen = min(gen, ekran_w - S(40))
        yuk = min(yuk, ekran_h - S(80))
        x = (ekran_w - gen) // 2
        y = max(0, (ekran_h - yuk) // 2 - S(12))
        self.root.geometry(f"{gen}x{yuk}+{x}+{y}")
        # ÖNEMLİ: resizable(False, False) yerine açık min/max boyut kullanılıyor.
        # Tk'de resizable(False, False) + simge durumu → görev çubuğundan geri açınca
        # pencere 16x28 gibi minik bir kutuya çöküyordu; min/max boyut bunu önlüyor.
        self.root.minsize(gen, yuk)
        self.root.maxsize(gen, yuk)
        self._pencere_gen = gen
        self._pencere_yuk = yuk

    def _durum_dugmelerini_yenile(self) -> None:
        """Arayüz yeniden kurulduktan sonra durum düğmelerini günceller."""
        self._guc_butonu_guncelle()
        self._kasa_butonlari_guncelle()
        self._cevre_butonlari_guncelle()
        if getattr(self, "ble", None) is not None:
            self._ekran_arayuz_guncelle()
        self._yon_dugmelerini_guncelle()
        self._tema_secimi_guncelle()
        self._amb_dugmelerini_guncelle()
        self._amb_arayuz_guncelle()
        self._playlist_dugmesini_guncelle()
        self._guncelleme_arayuz_guncelle()
        self._sekme_guncelle()
        try:
            self.lbl_efekt_hiz.config(text=str(self.efekt_hiz))
            self.lbl_tema_hiz.config(text=f"{self.tema_hiz:.2f}×")
        except Exception:
            pass

    def _ekrana_sigdir(self) -> None:
        """Pencere en küçük ekranın çalışma alanına sığmıyorsa arayüzü orantılı küçültür.

        Önce normal ölçekle kurulur, gerekli boyut ölçülür; en küçük monitörün
        çalışma alanına sığmıyorsa OLCEK (piksel + yazı boyutları) düşürülüp
        arayüz yeniden kurulur. Böylece 1920x1080 gibi ekranlarda da taşmaz.
        """
        global OLCEK
        w, h = _ekran_work_alani(self.root.winfo_screenwidth(),
                                 self.root.winfo_screenheight())
        for _tur in range(3):
            try:
                self.root.update_idletasks()
                req_w = self.root.winfo_reqwidth() + S(6)
                req_h = self.root.winfo_reqheight() + S(6)
                # Kompakt hedef: 1080p ekranda bile pencere çalışma alanının
                # en fazla ~%80'i kadar yüksek olsun (neredeyse tam ekran olmasın).
                hedef_h = min(h - 20, int(h * 0.80))
                fit = min(1.0, (w - 24) / max(1, req_w), hedef_h / max(1, req_h))
                if fit >= 0.985:
                    return
                yeni = max(0.50, OLCEK * fit)
                if yeni >= OLCEK * 0.999:
                    return
                OLCEK = yeni
            except Exception:
                return
            self._arayuzu_yeniden_kur()
            self._log_yaz(T(f"Arayüz ekrana sığdırıldı: %{int(round(OLCEK * 100))}",
                            f"UI fitted to screen: {int(round(OLCEK * 100))}%"))

    def _arayuzu_yeniden_kur(self) -> None:
        """Arayüzü mevcut OLCEK ölçeğiyle baştan kurar (dil değişimi / ekrana sığdırma)."""
        try:
            for eski in self.root.winfo_children():
                try:
                    eski.destroy()
                except Exception:
                    pass
            self._efekt_etiketleri, self._efekt_esle = efekt_listesi()
            self._son_mesaj = T("Hazır", "Ready")
            self._son_canli = None
            self._son_canli_mod = None
            self._son_baglanti_metni = None
            self._son_baglanti_rengi = None
            self._son_amb_metni = None
            self._son_ekran_metni = None
            self._son_kasa_metin = None
            self._son_kasa_nokta = None
            self._son_cevre_metin = None
            self._son_cevre_nokta = None
            self.root.minsize(1, 1)
            self.root.maxsize(self.root.winfo_screenwidth(), self.root.winfo_screenheight())
            self._stil_kur()
            self._kur_arayuz()
            self._durum_dugmelerini_yenile()
            self.root.update_idletasks()
        except Exception:
            pass

    # --- sahne çubuğu -------------------------------------------------------

    def _kur_sahne_cubugu(self, ebeveyn) -> None:
        """Başlığın altında tek satır: hazır + kayıtlı sahne düğmeleri, kaydet ve liste."""
        dis = YuvarlakKart(ebeveyn, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                           ic_bosluk=(16, 9))
        dis.pack(fill="x", padx=S(20), pady=(0, S(8)))
        ic = dis.ic
        tk.Label(ic, text=T("SAHNELER", "SCENES"), bg=CARD, fg=TITLE,
                 font=f_g(9, True)).pack(side="left", padx=(0, S(10)))
        self._sahne_kutu = tk.Frame(ic, bg=CARD)
        self._sahne_kutu.pack(side="left")
        self.btn_playlist = Dugme(ic, metin="", komut=self._playlist_degistir, bg=CARD,
                                  renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                                  font=f_g(9, True), yukseklik=30, px=11, yaricap=10)
        self.btn_playlist.pack(side="right")
        _ipucu_ekle(self.btn_playlist,
                    T("Sahne listesi: sahneler seçilen aralıkla sırayla uygulanır (aralık: Ayarlar)",
                      "Scene playlist: applies scenes in turn at the chosen interval (interval: Settings)"))
        self.btn_sahne_kaydet = Dugme(ic, metin=T("＋ Kaydet", "＋ Save"),
                                      komut=self._sahne_kaydet_sor, bg=CARD, renk=CARD2,
                                      hover=CARD3, yazi=FG, kenar=BORDER, font=f_g(9, True),
                                      yukseklik=30, px=11, yaricap=10)
        self.btn_sahne_kaydet.pack(side="right", padx=(0, S(6)))
        _ipucu_ekle(self.btn_sahne_kaydet,
                    T("Şu anki ışık, renk, tema/efekt, parlaklık ve kasa durumunu sahne olarak kaydet",
                      "Save the current light, color, theme/effect, brightness and case state as a scene"))
        self._sahne_dugmelerini_yenile()
        self._playlist_dugmesini_guncelle()

    # --- Güç + parlaklık şeridi --------------------------------------------

    def _kur_guc_karti(self, ebeveyn) -> None:
        dis = YuvarlakKart(ebeveyn, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                           ic_bosluk=(16, 8))
        dis.pack(fill="x", padx=S(20), pady=(0, S(8)))
        ic = dis.ic
        self.btn_guc = Dugme(ic, metin=T("Işıkları Kapat", "Turn Lights Off"),
                             komut=self._guc_degistir, bg=CARD,
                             renk="#262e40", hover="#323c54", yazi=FG, kenar=BORDER,
                             font=f_g(10, True), yukseklik=34, genislik=140)
        self.btn_guc.pack(side="left")
        par = tk.Frame(ic, bg=CARD)
        par.pack(side="left", fill="x", expand=True, padx=(S(14), 0))
        ust = tk.Frame(par, bg=CARD)
        ust.pack(fill="x")
        tk.Label(ust, text=T("Parlaklık", "Brightness"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left")
        self.lbl_parlaklik = tk.Label(ust, text=f"%{self.parlaklik}", bg=CARD, fg=TITLE,
                                      font=f_m(11, True))
        self.lbl_parlaklik.pack(side="right")
        self.kay_parlaklik = Kaydirak(par, 1, 100, self.parlaklik, 1,
                                      komut=self._parlaklik_degisti, renk=ACCENT,
                                      bg=CARD, genislik=180)
        self.kay_parlaklik.pack(fill="x", pady=(S(1), 0))

    # --- Sekme çubuğu -------------------------------------------------------

    def _kur_sekme_cubugu(self, ebeveyn) -> None:
        dis = YuvarlakKart(ebeveyn, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                           ic_bosluk=(10, 8))
        dis.pack(fill="x", padx=S(20), pady=(0, S(8)))
        ic = dis.ic
        self._sekme_dugmeleri: dict[str, Dugme] = {}
        sekmeler = (
            ("renk", T("Renk", "Color")),
            ("temalar", T("Temalar & Efektler", "Themes & Effects")),
            ("ekran", T("Ekran & Ambiyans", "Screen & Ambience")),
        )
        for sid, ad in sekmeler:
            b = Dugme(ic, metin=ad, komut=lambda s=sid: self._sekme_sec(s),
                      bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                      font=f_g(9, True), yukseklik=32, px=16, yaricap=10)
            b.pack(side="left", padx=(0, S(6)))
            self._sekme_dugmeleri[sid] = b

    def _sekme_sec(self, sid: str) -> None:
        if sid not in ("renk", "temalar", "ekran"):
            return
        if getattr(self, "_aktif_sekme", "renk") == sid:
            return
        self._aktif_sekme = sid
        self._sekme_guncelle()

    def _sekme_guncelle(self, yukselt: bool = True) -> None:
        aktif = getattr(self, "_aktif_sekme", "renk")
        for sid, b in getattr(self, "_sekme_dugmeleri", {}).items():
            try:
                if sid == aktif:
                    b.sec(True, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
                          yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2,
                          hover=CARD3, yazi=MUTED, kenar=BORDER)
                else:
                    b.sec(False, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
                          yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2,
                          hover=CARD3, yazi=MUTED, kenar=BORDER)
            except Exception:
                pass
        if yukselt:
            cerceve = getattr(self, "_sekme_cerceveleri", {}).get(aktif)
            if cerceve is not None:
                try:
                    cerceve.tkraise()
                except Exception:
                    pass

    # --- Cihazlar kartı (kasa · klavye · fare) ------------------------------

    def _kur_cihaz_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Cihazlar", "Devices"),
                             T("kasa · klavye · fare RGB",
                               "case · keyboard · mouse RGB"))
        dis.pack(fill="x", pady=(0, S(8)))

        # kasa ışıkları (OpenRGB): durum + aç/kapat + şeridi takip et
        kasa_satir = tk.Frame(ic, bg=CARD)
        kasa_satir.pack(fill="x", pady=(S(8), 0))
        self.kasa_pil = Pil(kasa_satir, bg=CARD, yukseklik=30, genislik=None, nokta=True,
                            font=f_g(8, True), dolgu=CARD2, yazi=FG, kenar=BORDER,
                            metin=T("Kasa · Aranıyor…", "Case · Searching…"))
        self.kasa_pil.pack(side="left")
        self.btn_kasa_guc = Dugme(kasa_satir, metin=T("Kasa Kapat", "Case Off"),
                                  komut=self._kasa_guc_degistir, bg=CARD,
                                  renk="#262e40", hover="#323c54", yazi=FG, kenar=BORDER,
                                  font=f_g(9, True), yukseklik=30, px=12)
        self.btn_kasa_guc.pack(side="right")
        _ipucu_ekle(self.btn_kasa_guc,
                    T("Kasa ışıklarını açar / kapatır (OpenRGB · cihaz Ayarlar → Cihazlar'dan seçilir)",
                      "Turns the case lights on / off (OpenRGB · device chosen in Settings → Devices)"))
        self.btn_kasa_takip = Dugme(kasa_satir, metin=T("Takip: Açık", "Sync: On"),
                                    komut=self._kasa_takip_degistir, bg=CARD,
                                    renk=ACCENT_DIM, hover=ACCENT_DIM_HOVER,
                                    yazi="#dcd9ff", kenar=ACCENT,
                                    font=f_g(9, True), yukseklik=30, px=12)
        self.btn_kasa_takip.pack(side="right", padx=(0, S(6)))
        _ipucu_ekle(self.btn_kasa_takip,
                    T("Kasa ışıkları şeridin canlı rengini ve açık/kapalı durumunu anlık takip eder",
                      "Case lights mirror the strip's live color and on/off state in real time"))
        self._kasa_butonlari_guncelle()

        # çevre birimleri (AJAZZ AK820 Pro klavye + Pusat Ghost Pro fare)
        cevre_satir = tk.Frame(ic, bg=CARD)
        cevre_satir.pack(fill="x", pady=(S(6), 0))
        self.cevre_pil = Pil(cevre_satir, bg=CARD, yukseklik=30, genislik=None, nokta=True,
                             font=f_g(8, True), dolgu=CARD2, yazi=FG, kenar=BORDER,
                             metin=T("Klavye + Fare · Aranıyor…", "Keyboard + Mouse · Searching…"))
        self.cevre_pil.pack(side="left")
        _ipucu_ekle(self.cevre_pil,
                    T("Klavye ve fare ışıkları: AJAZZ AK820 Pro (2.4G/kablo) ve Pusat Ghost Pro (USB) "
                      "yerel HID ile; OpenRGB'nin tanıdığı popüler klavye/fareler (Corsair, Razer, "
                      "Logitech, SteelSeries, HyperX, ASUS ROG, MSI, Gigabyte...) OpenRGB ile otomatik "
                      "ya da Ayarlar → Cihazlar'dan seçilerek bağlanır.",
                      "Keyboard and mouse lights: AJAZZ AK820 Pro (2.4G/cable) and Pusat Ghost Pro (USB) "
                      "via native HID; popular keyboards/mice supported by OpenRGB (Corsair, Razer, "
                      "Logitech, SteelSeries, HyperX, ASUS ROG, MSI, Gigabyte...) connect via OpenRGB "
                      "automatically or when picked in Settings → Devices."))
        self.btn_fare_takip = Dugme(cevre_satir, metin=T("Fare: Açık", "Mouse: On"),
                                    komut=self._fare_takip_degistir, bg=CARD,
                                    renk=ACCENT_DIM, hover=ACCENT_DIM_HOVER,
                                    yazi="#dcd9ff", kenar=ACCENT,
                                    font=f_g(9, True), yukseklik=30, px=12)
        self.btn_fare_takip.pack(side="right")
        _ipucu_ekle(self.btn_fare_takip,
                    T("Fare LED'i şeridin rengini takip eder. Fare ayarları kalıcı bellekte tutulduğu için "
                      "renk en fazla birkaç saniyede bir yazılır.",
                      "Mouse LED follows the strip color. Mouse settings live in persistent memory, so "
                      "the color is written at most once every few seconds."))
        self.btn_klavye_takip = Dugme(cevre_satir, metin=T("Klavye: Açık", "Keyboard: On"),
                                      komut=self._klavye_takip_degistir, bg=CARD,
                                      renk=ACCENT_DIM, hover=ACCENT_DIM_HOVER,
                                      yazi="#dcd9ff", kenar=ACCENT,
                                      font=f_g(9, True), yukseklik=30, px=12)
        self.btn_klavye_takip.pack(side="right", padx=(0, S(6)))
        _ipucu_ekle(self.btn_klavye_takip,
                    T("Klavye tuş ışıkları şeridin canlı rengini takip eder (sabit renk modu)",
                      "Keyboard backlight follows the strip's live color (solid color mode)"))
        self._cevre_butonlari_guncelle()
        tk.Label(ic, text=T("OpenRGB cihaz eşlemesi: Ayarlar → Cihazlar",
                            "OpenRGB device mapping: Settings → Devices"),
                 bg=CARD, fg=DIM, font=f_g(8), anchor="w").pack(fill="x", pady=(S(8), 0))

    # --- Renk kartı ---------------------------------------------------------

    def _kur_renk_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Renk", "Color"),
                             T("RGB 0-255 · hazır palet", "RGB 0-255 · quick palette"))
        dis.pack(fill="x", pady=(0, S(8)))

        ust = tk.Frame(ic, bg=CARD)
        ust.pack(fill="x", pady=(0, S(6)))
        self.statik_tuval = tk.Canvas(ust, width=S(74), height=S(50), bg=CARD,
                                      highlightthickness=0, bd=0)
        self.statik_tuval.pack(side="left")
        self.statik_tuval.bind("<Configure>", lambda e: self._statik_onizleme_guncelle())
        bilgi = tk.Frame(ust, bg=CARD)
        bilgi.pack(side="left", padx=(S(14), 0))
        self.lbl_statik_hex = tk.Label(bilgi, text="#FFBE6E", bg=CARD, fg=FG,
                                       font=f_m(15, True), anchor="w")
        self.lbl_statik_hex.pack(anchor="w")
        tk.Label(bilgi, text=T("seçili sabit renk", "selected solid color"), bg=CARD, fg=MUTED,
                 font=f_g(8)).pack(anchor="w", pady=(S(1), 0))

        # RGB kaydıraklar (renk gradyanlı şerit)
        self._rgb_kaydiranlar = []
        self._rgb_etiketler = []
        rgb_stil = (
            ("R", "#ff5c6a", ["#3b1c24", "#ff5c6a"]),
            ("G", "#3ee08a", ["#16382a", "#3ee08a"]),
            ("B", "#5aa2ff", ["#172a45", "#5aa2ff"]),
        )
        for i, (ad, renk, gradyan) in enumerate(rgb_stil):
            satir = tk.Frame(ic, bg=CARD)
            satir.pack(fill="x", pady=(S(1), 0))
            tk.Label(satir, text=ad, bg=CARD, fg=renk, width=2, anchor="w",
                     font=f_m(11, True)).pack(side="left")
            kay = Kaydirak(satir, 0, 255, self._rgb[i], 1,
                           komut=lambda v, idx=i: self._rgb_degisti(idx, v),
                           renk=renk, bg=CARD, genislik=170, gradyan=gradyan)
            kay.pack(side="left", fill="x", expand=True, padx=(S(6), S(8)), pady=S(1))
            lbl = tk.Label(satir, text=str(self._rgb[i]), bg=CARD, fg=FG, width=3,
                           anchor="e", font=f_m(10))
            lbl.pack(side="right")
            self._rgb_kaydiranlar.append(kay)
            self._rgb_etiketler.append(lbl)

        # hazır renkler (yuvarlak köşeli kartlar)
        palet = tk.Frame(ic, bg=CARD)
        palet.pack(fill="x", pady=(S(8), 0))
        for i, (ad, renk) in enumerate(HAZIR_RENKLER):
            r, c = divmod(i, 5)
            palet.columnconfigure(c, weight=1, uniform="palet")
            cv = tk.Canvas(palet, width=S(40), height=S(28), bg=CARD, highlightthickness=0,
                           bd=0, cursor="hand2")
            cv.grid(row=r, column=c, sticky="ew", padx=S(3), pady=S(3))
            hx = hex_rgb(renk)
            ad = T(ad, RENK_ADLARI_EN.get(ad, ad))

            def _sw_ciz(_e=None, c_=cv, hx_=hx, hov=False, ad_=ad, col_=renk):
                w = c_.winfo_width()
                h = c_.winfo_height()
                if w <= 1:
                    w = S(60)
                if h <= 1:
                    h = S(28)
                c_.delete("all")
                foto = _yuvarlak_foto(w, h, S(8), hx_, CARD, FG if hov else None,
                                      S(2) if hov else 1)
                if foto is not None:
                    c_._sw_foto = foto
                    c_.create_image(0, 0, image=foto, anchor="nw")
                else:
                    _yuvarlak_ciz(c_, 0, 0, w - 1, h - 1, S(8), fill=hx_,
                                  outline=FG if hov else None, kalinlik=S(2) if hov else 1)
                if hov and ad_:
                    # Üzerine gelince rengin adı doğrudan kutunun içinde yazar.
                    parlak = 0.299 * col_[0] + 0.587 * col_[1] + 0.114 * col_[2]
                    yazi = "#12101f" if parlak >= 150 else "#ffffff"
                    if len(ad_) <= 6:
                        pt = 8
                    elif len(ad_) <= 9:
                        pt = 7
                    else:
                        pt = 6
                    c_.create_text(w / 2.0, h / 2.0 + S(0.5), text=ad_, fill=yazi,
                                   font=f_g(pt), anchor="center")

            cv.bind("<Configure>", lambda e, f_=_sw_ciz: f_(e))
            cv.bind("<Button-1>", lambda e, col=renk: self._renk_sec(col))
            cv.bind("<Enter>", lambda e, f_=_sw_ciz: f_(e, hov=True))
            cv.bind("<Leave>", lambda e, f_=_sw_ciz: f_(e, hov=False))

        # sabit renk hareketleri (nefes, nabız, mum...)
        tk.Label(ic, text=T("Sabit renk hareketi", "Solid color motion"), bg=CARD, fg=MUTED,
                 font=f_g(8), anchor="w").pack(fill="x", pady=(S(8), S(2)))
        self._anim_dugmeleri: dict[str, Dugme] = {}
        anim_satir = tk.Frame(ic, bg=CARD)
        anim_satir.pack(fill="x")
        for a in temalar.ANIMASYONLAR:
            ad = T(a["ad"], a.get("ad_en", a["ad"]))
            btn = Dugme(anim_satir, metin=ad, komut=lambda aid=a["id"]: self._anim_sec(aid),
                        bg=CARD, renk=CARD2, hover=CARD3, yazi=FG, kenar=BORDER,
                        font=f_g(9, True), yukseklik=28, px=10, yaricap=9)
            btn.pack(side="left", padx=(0, S(4)))
            self._anim_dugmeleri[a["id"]] = btn
            _ipucu_ekle(btn, T(a.get("aciklama", ""), a.get("aciklama_en", "")))
        self._anim_secimi_guncelle()
        self._statik_onizleme_guncelle()

    # --- Cihaz efektleri kartı ---------------------------------------------

    def _kur_efekt_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Cihaz efektleri", "Device effects"),
                             T(f"şeridin kendi modları · {len(EFEKT_ADLARI)} çalışan",
                               f"strip's built-in modes · {len(EFEKT_ADLARI)} working"))
        dis.pack(fill="x", pady=(0, S(8)))

        satir = tk.Frame(ic, bg=CARD)
        satir.pack(fill="x")
        self.cmb_efekt = ttk.Combobox(satir, state="readonly", style="GlowDeck.TCombobox",
                                      values=self._efekt_etiketleri, height=26,
                                      font=f_g(10))
        self.cmb_efekt.pack(side="left", fill="x", expand=True)
        self.cmb_efekt.bind("<<ComboboxSelected>>", self._efekt_secildi)
        self._efekt_etiketi_ayarla(self._efekt_aktif)

        satir2 = tk.Frame(ic, bg=CARD)
        satir2.pack(fill="x", pady=(S(8), 0))
        tk.Label(satir2, text=T("Hız", "Speed"), bg=CARD, fg=MUTED, font=f_g(9)).pack(side="left")
        self.kay_efekt_hiz = Kaydirak(satir2, 0, 100, self.efekt_hiz, 1,
                                      komut=self._efekt_hiz_degisti, renk="#ffb454",
                                      bg=CARD, genislik=110)
        self.kay_efekt_hiz.pack(side="left", fill="x", expand=True, padx=S(8))
        self.lbl_efekt_hiz = tk.Label(satir2, text=str(self.efekt_hiz), bg=CARD, fg=FG,
                                      width=3, anchor="e", font=f_m(10))
        self.lbl_efekt_hiz.pack(side="left")
        tk.Label(satir2, text=T("Yön", "Direction"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left", padx=(S(14), S(6)))
        self.btn_yon_geri = Dugme(satir2, metin=T("◀ Geri", "◀ Back"),
                                  komut=lambda: self._yon_sec(False),
                                  bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                                  font=f_g(9, True), yukseklik=28, px=10, yaricap=9)
        self.btn_yon_geri.pack(side="left", padx=(0, S(4)))
        self.btn_yon_ileri = Dugme(satir2, metin=T("İleri ▶", "Forward ▶"),
                                   komut=lambda: self._yon_sec(True),
                                   bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                                   font=f_g(9, True), yukseklik=28, px=10, yaricap=9)
        self.btn_yon_ileri.pack(side="left")
        self._yon_dugmelerini_guncelle()

        _ipucu_ekle(self.cmb_efekt,
                    T("Efektler şeridin kendi hafızasında çalışır. Renk ve parlaklık onları da etkiler.",
                      "Effects run from the strip's own memory. Color and brightness also affect them."))

    # --- Ekrandan otomatik renk kartı --------------------------------------

    def _kur_ekran_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Ekrandan otomatik renk", "Auto color from screen"),
                             T("ekrandaki baskın renk · canlı", "dominant color on screen · live"))
        dis.pack(fill="x", pady=(0, 0))

        satir = tk.Frame(ic, bg=CARD)
        satir.pack(fill="x")
        tk.Label(satir, text=T("Kaynak", "Source"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left", padx=(0, S(8)))
        self.btn_ekran_pencere = Dugme(satir, metin=T("Ön plan penceresi", "Foreground window"),
                                       komut=lambda: self._ekran_kaynak_sec("pencere"),
                                       bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                                       font=f_g(9, True), yukseklik=30, px=12, yaricap=10)
        self.btn_ekran_pencere.pack(side="left", padx=(0, S(4)))
        self.btn_ekran_tum = Dugme(satir, metin=T("Tüm ekran", "Full screen"),
                                   komut=lambda: self._ekran_kaynak_sec("tum"),
                                   bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                                   font=f_g(9, True), yukseklik=30, px=12, yaricap=10)
        self.btn_ekran_tum.pack(side="left")
        _ipucu_ekle(self.btn_ekran_pencere,
                    T("Ön plandaki pencerenin en baskın canlı rengi (masaüstü hariç)",
                      "Most dominant vivid color of the foreground window (desktop excluded)"))
        _ipucu_ekle(self.btn_ekran_tum,
                    T("Tüm ekranın en baskın canlı rengi", "Most dominant vivid color of the whole screen"))

        alt = tk.Frame(ic, bg=CARD)
        alt.pack(fill="x", pady=(S(8), 0))
        self.btn_ekran_takip = Dugme(alt, metin=T("▶ Ekranı Takip Et", "▶ Track Screen"),
                                     komut=self._ekran_takip_degistir,
                                     bg=CARD, renk=ACCENT, hover=ACCENT_HOVER, yazi=ACCENT_YAZI,
                                     kenar=None, font=f_g(10, True), yukseklik=36, px=18)
        self.btn_ekran_takip.pack(side="left")
        self.lbl_ekran_durum = tk.Label(alt, text=T("Kapalı", "Off"), bg=CARD, fg=MUTED,
                                        font=f_g(9))
        self.lbl_ekran_durum.pack(side="right")
        _ipucu_ekle(self.btn_ekran_takip,
                    T("Seçili kaynağın en baskın canlı rengini bulup şeridi otomatik günceller. "
                      "Ekranda en çok alan kaplayan canlı rengi bulur, yumuşak geçişle şeride yazar; "
                      "renk, tema ya da efekt seçince takip durur.",
                      "Finds the most dominant vivid color of the selected source and updates the strip. "
                      "It blends the vivid color covering the most area smoothly onto the strip; "
                      "tracking stops when you pick a color, theme or effect."))
        self._ekran_arayuz_guncelle()

    # --- Temalar kartı ------------------------------------------------------

    def _kur_tema_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Temalar", "Themes"),
                             T("PC'den canlı animasyon · birine tıkla",
                               "live animation from PC · click one"))
        dis.pack(fill="x", pady=(0, S(8)))

        izgara = tk.Frame(ic, bg=CARD)
        izgara.pack(fill="x")
        self._tema_kutulari: dict[str, YuvarlakKart] = {}
        self._tema_tuvalleri: list[tuple[tk.Canvas, list[str]]] = []
        for idx, tema in enumerate(temalar.TEMALAR):
            r, c = divmod(idx, 2)
            izgara.columnconfigure(c, weight=1, uniform="tema")
            tile = YuvarlakKart(izgara, bg=CARD, dolgu=CARD2, cizgi=BORDER, yaricap=14,
                                ic_bosluk=(10, 7))
            tile.grid(row=r, column=c, sticky="nsew",
                      padx=(0 if c == 0 else S(8), 0),
                      pady=(0 if r == 0 else S(6), 0))
            tit = tile.ic
            cv = tk.Canvas(tit, width=S(110), height=S(28), bg=CARD2, highlightthickness=0, bd=0)
            cv.pack(fill="x", pady=(0, S(4)))
            self._tema_tuvalleri.append((cv, tema["renkler"]))
            cv.bind("<Configure>", lambda e, c_=cv, r_=tema["renkler"]: _gradyan_ciz(c_, r_))

            tema_ad = T(tema["ad"], tema.get("ad_en", tema["ad"]))
            tema_alt = T(tema["alt"], tema.get("alt_en", tema["alt"]))
            tema_ac = T(tema["aciklama"], tema.get("aciklama_en", tema["aciklama"]))
            lbl_ad = tk.Label(tit, text=tema_ad, bg=CARD2, fg=FG, anchor="w",
                              font=f_g(11, True))
            lbl_ad.pack(fill="x")
            lbl_alt = tk.Label(tit, text=tema_alt, bg=CARD2, fg=ACCENT2, anchor="w",
                               font=f_g(8))
            lbl_alt.pack(fill="x", pady=(0, S(2)))
            lbl_ac = tk.Label(tit, text=tema_ac, bg=CARD2, fg=MUTED, anchor="w",
                              justify="left", wraplength=S(190), font=f_g(8))
            lbl_ac.pack(fill="x")
            for parca in (tile, tile._cv, tit, cv, lbl_ad, lbl_alt, lbl_ac):
                parca.bind("<Button-1>", lambda e, tid=tema["id"]: self._tema_sec(tid))
                parca.bind("<Enter>", lambda e, tid=tema["id"]: self._tema_hover(tid, True))
                parca.bind("<Leave>", lambda e, tid=tema["id"]: self._tema_hover(tid, False))
            self._tema_kutulari[tema["id"]] = tile

        alt = tk.Frame(ic, bg=CARD)
        alt.pack(fill="x", pady=(S(8), 0))
        self.btn_tema_durdur = Dugme(alt, metin=T("■ Sabit renge dön", "■ Back to solid color"),
                                     komut=self._tema_durdur,
                                     bg=CARD, renk=CARD2, hover=CARD3, yazi=FG, kenar=BORDER,
                                     font=f_g(9, True), yukseklik=30, px=12, yaricap=10)
        self.btn_tema_durdur.pack(side="left")
        tk.Label(alt, text=T("Tema hızı", "Theme speed"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left", padx=(S(14), S(4)))
        self.kay_tema_hiz = Kaydirak(alt, 0.5, 2.0, self.tema_hiz, 0.05,
                                     komut=self._tema_hiz_degisti, renk=ACCENT,
                                     bg=CARD, genislik=130)
        self.kay_tema_hiz.pack(side="left", fill="x", expand=True, padx=S(4))
        self.lbl_tema_hiz = tk.Label(alt, text=f"{self.tema_hiz:.2f}×", bg=CARD, fg=FG,
                                     width=5, anchor="e", font=f_m(10))
        self.lbl_tema_hiz.pack(side="left")
        self._tema_secimi_guncelle()

    # --- Ekran ambiyansı kartı ---------------------------------------------

    def _kur_ambiyans_karti(self, ebeveyn) -> None:
        dis, ic = self._kart(ebeveyn, T("Ambiyans modları", "Ambience modes"),
                             T("arka planda · Dune, film, müzik, oyun…",
                               "in background · Dune, movie, music, game…"))
        dis.pack(fill="x")

        izgara = tk.Frame(ic, bg=CARD)
        izgara.pack(fill="x")
        self._amb_dugmeleri: dict[str, Dugme] = {}
        for i, (mod, ad_tr, ac_tr, ad_en, ac_en) in enumerate(AMBIYANS_MODLAR):
            r, c = divmod(i, 4)
            izgara.columnconfigure(c, weight=1, uniform="amb")
            b = Dugme(izgara, metin=T(ad_tr, ad_en), komut=lambda m=mod: self._amb_mod_sec(m),
                      bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                      font=f_g(9, True), yukseklik=34, px=8, yaricap=10)
            b.grid(row=r, column=c, sticky="ew",
                   padx=(0 if c == 0 else S(6), 0), pady=(0 if r == 0 else S(6), 0))
            _ipucu_ekle(b, T(ac_tr, ac_en))
            self._amb_dugmeleri[mod] = b
        self._amb_dugmelerini_guncelle()

        alt = tk.Frame(ic, bg=CARD)
        alt.pack(fill="x", pady=(S(8), 0))
        self.btn_amb_baslat = self._dugme(alt, T("▶ Başlat", "▶ Start"), self._amb_baslat,
                                          birincil=True, yukseklik=36, px=18)
        self.btn_amb_baslat.pack(side="left")
        self.btn_amb_durdur = self._dugme(alt, T("■ Durdur", "■ Stop"), self._amb_durdur,
                                          yukseklik=36, px=16)
        self.btn_amb_durdur.pack(side="left", padx=(S(8), 0))
        durum = tk.Frame(alt, bg=CARD)
        durum.pack(side="right")
        self.amb_nokta = tk.Canvas(durum, width=S(12), height=S(22), bg=CARD,
                                   highlightthickness=0, bd=0)
        self.amb_nokta.pack(side="left", padx=(0, S(4)))
        self._amb_nokta_id = self.amb_nokta.create_oval(S(2), S(7), S(10), S(15),
                                                        fill=DIM, outline="")
        self.lbl_amb_durum = tk.Label(durum, text=T("Çalışmıyor", "Stopped"), bg=CARD, fg=MUTED,
                                      font=f_g(9))
        self.lbl_amb_durum.pack(side="left")

        _ipucu_ekle(self.btn_amb_baslat,
                    T("Başlatınca bu pencere şeridi arka plan ambiyansına devreder. "
                      "Bir renge ya da temaya dokununca geri alır.",
                      "When started, this window hands the strip over to background ambience. "
                      "Touching a color or theme takes it back."))
        self._amb_arayuz_guncelle()

    # --- renk / ışık olayları ----------------------------------------------

    def _statik_onizleme_guncelle(self) -> None:
        hx = hex_rgb(self._rgb)
        w = self.statik_tuval.winfo_width()
        h = self.statik_tuval.winfo_height()
        if w <= 1 or h <= 1:
            w, h = S(74), S(50)
        self.statik_tuval.delete("all")
        foto = _yuvarlak_foto(w, h, S(12), hx, CARD, BORDER_HOVER, 1)
        if foto is not None:
            self._statik_foto = foto
            self.statik_tuval.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self.statik_tuval, 0, 0, w - 1, h - 1, S(12),
                          fill=hx, outline=BORDER_HOVER)
        self.lbl_statik_hex.config(text=hx.upper())

    def _tema_secimi_guncelle(self) -> None:
        for tid, tile in self._tema_kutulari.items():
            tile.kenar_ayarla(ACCENT if tid == self._tema_aktif else BORDER)
        try:
            if self._tema_aktif or self._anim_aktif:
                self.btn_tema_durdur.ayarla(yetkisiz=False, renk=CARD2, hover=CARD3,
                                            yazi=FG, kenar=BORDER)
            else:
                self.btn_tema_durdur.ayarla(yetkisiz=True)
        except Exception:
            pass

    def _tema_hover(self, tid: str, gir: bool) -> None:
        if tid == self._tema_aktif:
            return
        self._tema_kutulari[tid].kenar_ayarla(BORDER_HOVER if gir else BORDER)

    def _tema_sec(self, tema_id: str) -> None:
        self._devral_gerekirse()
        self._ekran_ui_kapat()
        self.acik = True
        self._guc_butonu_guncelle()
        self._tema_aktif = tema_id
        self._anim_aktif = None
        self._anim_secimi_guncelle()
        self._efekt_aktif = None
        self._efekt_etiketi_ayarla(None)
        self._tema_secimi_guncelle()
        self.ble.komut_gonder("tema", tema_id)
        if diller.dil_secili() == "en":
            ad = temalar.TEMA_AD_EN.get(tema_id, tema_id)
            self._log_yaz(f"Theme started: {ad}")
        else:
            self._log_yaz(f"Tema başlatıldı: {temalar.TEMA_AD.get(tema_id, tema_id)}")

    def _tema_durdur(self) -> None:
        if self._anim_aktif:
            self._anim_durdur()
            return
        if not self._tema_aktif:
            return
        self._devral_gerekirse()
        self._ekran_ui_kapat()
        self._tema_aktif = None
        self._tema_secimi_guncelle()
        self.ble.komut_gonder("tema", None)
        self._log_yaz(T("Tema durduruldu — sabit renge dönüldü",
                        "Theme stopped — back to solid color"))

    # --- sabit renk hareketleri (nefes, nabız, mum...) -----------------------

    def _anim_secimi_guncelle(self) -> None:
        for aid, btn in getattr(self, "_anim_dugmeleri", {}).items():
            try:
                if aid == self._anim_aktif:
                    btn.ayarla(yetkisiz=False, renk=ACCENT, hover=ACCENT,
                               yazi="#12101f", kenar=ACCENT)
                else:
                    btn.ayarla(yetkisiz=False, renk=CARD2, hover=CARD3, yazi=FG, kenar=BORDER)
            except Exception:
                pass
        try:
            if self._tema_aktif or self._anim_aktif:
                self.btn_tema_durdur.ayarla(yetkisiz=False, renk=CARD2, hover=CARD3,
                                            yazi=FG, kenar=BORDER)
            else:
                self.btn_tema_durdur.ayarla(yetkisiz=True)
        except Exception:
            pass

    def _anim_sec(self, anim_id: str) -> None:
        if anim_id not in temalar.ANIM_FONK:
            return
        if self._anim_aktif == anim_id:
            self._anim_durdur()
            return
        self._devral_gerekirse()
        self._ekran_ui_kapat()
        self.acik = True
        self._guc_butonu_guncelle()
        self._tema_aktif = None
        self._tema_secimi_guncelle()
        self._efekt_aktif = None
        self._efekt_etiketi_ayarla(None)
        self._anim_aktif = anim_id
        self._anim_secimi_guncelle()
        self.ble.komut_gonder("anim", anim_id)
        if diller.dil_secili() == "en":
            self._log_yaz(f"Color motion: {temalar.ANIM_AD_EN.get(anim_id, anim_id)}")
        else:
            self._log_yaz(f"Renk hareketi: {temalar.ANIM_AD.get(anim_id, anim_id)}")

    def _anim_durdur(self) -> None:
        if not self._anim_aktif:
            return
        self._devral_gerekirse()
        self._ekran_ui_kapat()
        self._anim_aktif = None
        self._anim_secimi_guncelle()
        self.ble.komut_gonder("anim", None)
        self._log_yaz(T("Renk hareketi durduruldu — sabit renge dönüldü",
                        "Color motion stopped — back to solid color"))

    def _tema_hiz_degisti(self, deger: float) -> None:
        self.tema_hiz = round(float(deger), 2)
        self.lbl_tema_hiz.config(text=f"{self.tema_hiz:.2f}×")
        self.ble.komut_gonder("tema_hiz", self.tema_hiz)

    def _rgb_degisti(self, idx: int, deger: float) -> None:
        self._rgb[idx] = max(0, min(255, int(round(deger))))
        self._rgb_etiketler[idx].config(text=str(self._rgb[idx]))
        self._statik_onizleme_guncelle()
        if self._tema_aktif is not None:
            self._tema_aktif = None
            self._tema_secimi_guncelle()
        if self._efekt_aktif is not None:
            self._efekt_aktif = None
            self._efekt_etiketi_ayarla(None)
        self._ekran_ui_kapat()
        self._renk_gonder()

    def _renk_gonder(self) -> None:
        self._bekleyen_renk = tuple(self._rgb)
        if self._renk_job is None:
            self._renk_job = self.root.after(35, self._renk_uygula)

    def _renk_uygula(self) -> None:
        self._renk_job = None
        if self._bekleyen_renk is None:
            return
        r, g, b = self._bekleyen_renk
        self._bekleyen_renk = None
        self._devral_gerekirse()
        if not self.acik:
            self.acik = True
            self._guc_butonu_guncelle()
        self.ble.komut_gonder("renk", r, g, b)

    def _renk_sec(self, renk: tuple[int, int, int]) -> None:
        self._rgb = [int(renk[0]), int(renk[1]), int(renk[2])]
        for i in range(3):
            self._rgb_kaydiranlar[i].ayarla(self._rgb[i])
            self._rgb_etiketler[i].config(text=str(self._rgb[i]))
        self._statik_onizleme_guncelle()
        self._tema_aktif = None
        self._tema_secimi_guncelle()
        self._efekt_aktif = None
        self._efekt_etiketi_ayarla(None)
        self._ekran_ui_kapat()
        self._devral_gerekirse()
        if not self.acik:
            self.acik = True
            self._guc_butonu_guncelle()
        self.ble.komut_gonder("renk", *self._rgb)
        self._log_yaz(f"{T('Renk', 'Color')}: {hex_rgb(self._rgb).upper()}")

    def _parlaklik_degisti(self, deger: float) -> None:
        pct = max(1, min(100, int(round(deger))))
        self.parlaklik = pct
        self.lbl_parlaklik.config(text=f"%{pct}")
        if pct > 1 and not self.acik:
            self.acik = True
            self._guc_butonu_guncelle()
        self._bekleyen_parlak = pct
        if self._parlak_job is None:
            self._parlak_job = self.root.after(30, self._parlaklik_uygula)

    def _parlaklik_uygula(self) -> None:
        self._parlak_job = None
        if self._bekleyen_parlak is None:
            return
        pct = self._bekleyen_parlak
        self._bekleyen_parlak = None
        self._devral_gerekirse()
        self.ble.komut_gonder("parlaklik", pct)

    def _guc_degistir(self) -> None:
        self._devral_gerekirse()
        if self.acik:
            self.acik = False
            self.ble.komut_gonder("kapat")
            self._log_yaz(T("Işıklar kapatıldı (parlaklık %0,1)",
                            "Lights turned off (brightness 0.1%)"))
        else:
            self.acik = True
            self.ble.komut_gonder("ac")
            self._log_yaz(T("Işıklar açıldı", "Lights turned on"))
        self._guc_butonu_guncelle()

    def _guc_butonu_guncelle(self) -> None:
        if self.acik:
            self.btn_guc.ayarla(metin=T("Işıkları Kapat", "Turn Lights Off"),
                                renk="#262e40", hover="#323c54", yazi=FG, kenar=BORDER)
        else:
            self.btn_guc.ayarla(metin=T("Işıkları Aç", "Turn Lights On"),
                                renk=SUCCESS_BG, hover=SUCCESS_HOVER,
                                yazi=SUCCESS_FG, kenar=SUCCESS_KENAR)

    # --- kasa ışıkları olayları ---------------------------------------------

    def _kasa_guc_degistir(self) -> None:
        self.kasa_acik = not self.kasa_acik
        try:
            self.kasa.guc_ayarla(self.kasa_acik)
        except Exception:
            pass
        self._kasa_butonlari_guncelle()
        self._son_kasa_metin = None
        self._log_yaz(T("Kasa ışıkları açıldı", "Case lights turned on") if self.kasa_acik
                      else T("Kasa ışıkları kapatıldı", "Case lights turned off"))

    def _kasa_takip_degistir(self) -> None:
        self.kasa_senkron = not self.kasa_senkron
        try:
            self.kasa.senkron_ayarla(self.kasa_senkron)
            if self.kasa_senkron and hasattr(self, "ble"):
                p = self.ble.paylasim_kopya()
                self.kasa.renk_gonder(p.get("son_rgb", (0, 0, 0)))
        except Exception:
            pass
        self._kasa_butonlari_guncelle()
        self._son_kasa_metin = None
        self._log_yaz(T("Kasa ışıkları şeridi takip ediyor", "Case lights now follow the strip")
                      if self.kasa_senkron
                      else T("Kasa takibi kapatıldı — kasa kendi renginde kalır",
                             "Case sync off — case lights keep their current color"))

    def _kasa_butonlari_guncelle(self) -> None:
        try:
            if self.kasa_acik:
                self.btn_kasa_guc.ayarla(metin=T("Kasa Kapat", "Case Off"), renk="#262e40",
                                         hover="#323c54", yazi=FG, kenar=BORDER)
            else:
                self.btn_kasa_guc.ayarla(metin=T("Kasa Aç", "Case On"), renk=SUCCESS_BG,
                                         hover=SUCCESS_HOVER, yazi=SUCCESS_FG,
                                         kenar=SUCCESS_KENAR)
            if self.kasa_senkron:
                self.btn_kasa_takip.ayarla(metin=T("Takip: Açık", "Sync: On"),
                                           renk=ACCENT_DIM, hover=ACCENT_DIM_HOVER,
                                           yazi="#dcd9ff", kenar=ACCENT)
            else:
                self.btn_kasa_takip.ayarla(metin=T("Takip: Kapalı", "Sync: Off"),
                                           renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER)
        except Exception:
            pass

    def _kasa_durum_guncelle(self) -> None:
        try:
            kd = self.kasa.durum()
        except Exception:
            return
        if kd.get("bagli"):
            if not self.kasa_acik or kd.get("acik") is False:
                metin, nokta = T("Kasa · Kapalı", "Case · Off"), DIM
            else:
                metin, nokta = T("Kasa · Bağlı", "Case · Connected"), OK
        else:
            ham = str(kd.get("metin") or "Kasa aranıyor…")
            if diller.dil_secili() == "en":
                metin = "Case · " + KASA_DURUM_EN.get(ham, ham.replace("Kasa ", ""))
            elif ham == "Kontrolcü yok":
                metin = T("Kasa · Kontrolcü yok (MonsterTuning?)", "Case · no controller (MonsterTuning?)")
            else:
                metin = ham
            nokta = WARN
        if metin != self._son_kasa_metin or nokta != self._son_kasa_nokta:
            self._son_kasa_metin, self._son_kasa_nokta = metin, nokta
            try:
                self.kasa_pil.ayarla(metin, nokta_renk=nokta)
            except Exception:
                pass

    # --- çevre birimi ışıkları olayları -------------------------------------

    def _klavye_takip_degistir(self) -> None:
        self.klavye_senkron = not self.klavye_senkron
        try:
            self.cevre.senkron_ayarla(klavye=self.klavye_senkron)
            if self.klavye_senkron and hasattr(self, "ble"):
                p = self.ble.paylasim_kopya()
                self.cevre.klavye_renk_gonder(p.get("son_rgb", (0, 0, 0)))
        except Exception:
            pass
        self._cevre_butonlari_guncelle()
        self._log_yaz(T("Klavye ışıkları şeridi takip ediyor", "Keyboard lights now follow the strip")
                      if self.klavye_senkron
                      else T("Klavye takibi kapatıldı — klavye son renginde kalır",
                             "Keyboard sync off — keyboard keeps its current color"))

    def _fare_takip_degistir(self) -> None:
        self.fare_senkron = not self.fare_senkron
        try:
            self.cevre.senkron_ayarla(fare=self.fare_senkron)
            if self.fare_senkron and hasattr(self, "ble"):
                p = self.ble.paylasim_kopya()
                self.cevre.fare_renk_gonder(p.get("son_rgb", (0, 0, 0)))
        except Exception:
            pass
        self._cevre_butonlari_guncelle()
        self._log_yaz(T("Fare ışığı şeridi takip ediyor", "Mouse light now follows the strip")
                      if self.fare_senkron
                      else T("Fare takibi kapatıldı — fare son renginde kalır",
                             "Mouse sync off — mouse keeps its current color"))

    def _cevre_butonlari_guncelle(self) -> None:
        try:
            for dugme, acik, tr_acik, en_acik, tr_kapali, en_kapali in (
                (getattr(self, "btn_klavye_takip", None), self.klavye_senkron,
                 "Klavye: Açık", "Keyboard: On", "Klavye: Kapalı", "Keyboard: Off"),
                (getattr(self, "btn_fare_takip", None), self.fare_senkron,
                 "Fare: Açık", "Mouse: On", "Fare: Kapalı", "Mouse: Off"),
            ):
                if dugme is None:
                    continue
                if acik:
                    dugme.ayarla(metin=T(tr_acik, en_acik), renk=ACCENT_DIM, hover=ACCENT_DIM_HOVER,
                                 yazi="#dcd9ff", kenar=ACCENT)
                else:
                    dugme.ayarla(metin=T(tr_kapali, en_kapali), renk=CARD2, hover=CARD3,
                                 yazi=MUTED, kenar=BORDER)
        except Exception:
            pass

    def _cevre_durum_guncelle(self) -> None:
        try:
            cd = self.cevre.durum()
        except Exception:
            return
        k = cd.get("klavye", {})
        f = cd.get("fare", {})
        kb, fb = bool(k.get("bagli")), bool(f.get("bagli"))
        if kb and fb:
            metin, nokta = T("Klavye + Fare · Bağlı", "Keyboard + Mouse · Connected"), OK
        elif kb:
            metin, nokta = T("Klavye bağlı · Fare yok", "Keyboard connected · Mouse missing"), WARN
        elif fb:
            metin, nokta = T("Fare bağlı · Klavye yok", "Mouse connected · Keyboard missing"), WARN
        else:
            metin, nokta = T("Klavye + Fare · Aranıyor…", "Keyboard + Mouse · Searching…"), WARN
        if metin != self._son_cevre_metin or nokta != self._son_cevre_nokta:
            self._son_cevre_metin, self._son_cevre_nokta = metin, nokta
            try:
                self.cevre_pil.ayarla(metin, nokta_renk=nokta)
            except Exception:
                pass

    # --- efekt olayları -----------------------------------------------------

    def _efekt_etiketi_ayarla(self, idx: int | None) -> None:
        yok = T(EFEKT_YOK, "None — solid color")
        if idx is None:
            self.cmb_efekt.set(yok)
            return
        for et, i in self._efekt_esle.items():
            if i == idx:
                self.cmb_efekt.set(et)
                return
        self.cmb_efekt.set(yok)

    def _efekt_secildi(self, _olay=None) -> None:
        idx = self._efekt_esle.get(self.cmb_efekt.get())
        self._devral_gerekirse()
        self._ekran_ui_kapat()
        self.acik = True
        self._guc_butonu_guncelle()
        self._efekt_aktif = idx
        self._tema_aktif = None
        self._anim_aktif = None
        self._anim_secimi_guncelle()
        self._tema_secimi_guncelle()
        if idx is None:
            self.ble.komut_gonder("efekt", None)
            self._log_yaz(T("Sabit renk moduna dönüldü", "Back to solid color mode"))
        else:
            self.ble.komut_gonder("efekt", idx)
            self._log_yaz(f"{T('Cihaz efekti', 'Device effect')}: {idx} · {efekt_adi(idx)}")

    def _efekt_hiz_degisti(self, deger: float) -> None:
        v = max(0, min(100, int(round(deger))))
        self.efekt_hiz = v
        self.lbl_efekt_hiz.config(text=str(v))
        self._bekleyen_efekt_hiz = v
        if self._efekt_hiz_job is None:
            self._efekt_hiz_job = self.root.after(35, self._efekt_hiz_uygula)

    def _efekt_hiz_uygula(self) -> None:
        self._efekt_hiz_job = None
        if self._bekleyen_efekt_hiz is None:
            return
        v = self._bekleyen_efekt_hiz
        self._bekleyen_efekt_hiz = None
        self.ble.komut_gonder("efekt_hiz", v)

    def _yon_sec(self, ileri: bool) -> None:
        self._devral_gerekirse()
        self.yon_ileri = bool(ileri)
        self._yon_dugmelerini_guncelle()
        self.ble.komut_gonder("yon", self.yon_ileri)
        self._log_yaz(T("Efekt yönü: ", "Effect direction: ")
                      + (T("ileri", "forward") if ileri else T("geri", "back")))

    def _yon_dugmelerini_guncelle(self) -> None:
        for btn, secili in ((self.btn_yon_ileri, self.yon_ileri), (self.btn_yon_geri, not self.yon_ileri)):
            btn.sec(secili, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
                    yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2, hover=CARD3,
                    yazi=MUTED, kenar=BORDER)

    # --- ekrandan otomatik renk olayları -----------------------------------

    def _ekran_ui_kapat(self) -> None:
        if getattr(self, "ekran_aktif", False):
            self.ekran_aktif = False
            self._ekran_arayuz_guncelle()

    def _ekran_arayuz_guncelle(self) -> None:
        for btn, kaynak in ((self.btn_ekran_pencere, "pencere"), (self.btn_ekran_tum, "tum")):
            btn.sec(self.ekran_kaynak == kaynak, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
                    yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2, hover=CARD3,
                    yazi=MUTED, kenar=BORDER)
        if self.ekran_aktif:
            self.btn_ekran_takip.ayarla(metin=T("■ Takibi Durdur", "■ Stop Tracking"), renk=DANGER_BG,
                                        hover=DANGER_HOVER, yazi=DANGER_FG, kenar=DANGER_KENAR)
        else:
            self.btn_ekran_takip.ayarla(metin=T("▶ Ekranı Takip Et", "▶ Track Screen"), renk=ACCENT,
                                        hover=ACCENT_HOVER, yazi=ACCENT_YAZI, kenar=None)
        self._son_ekran_metni = None
        p = self.ble.paylasim_kopya() if hasattr(self, "ble") else {}
        self._ekran_durum_guncelle(p)

    def _ekran_durum_guncelle(self, p: dict) -> None:
        if self.ekran_aktif:
            if p.get("bagli"):
                takip = durum_cevir(p.get("ekran_takip")) if p.get("ekran_takip") else (
                    T("Tüm ekran", "Full screen") if self.ekran_kaynak == "tum"
                    else T("Ön plan penceresi", "Foreground window"))
                metin, renk = T(f"Takip: {takip}", f"Tracking: {takip}"), "#c7c3ff"
            else:
                metin, renk = T("Bağlanıyor…", "Connecting…"), WARN
        else:
            metin, renk = T("Kapalı", "Off"), MUTED
        if metin != self._son_ekran_metni:
            self._son_ekran_metni = metin
            try:
                self.lbl_ekran_durum.config(text=_kisa(metin, 34), fg=renk)
            except Exception:
                pass

    def _ekran_kaynak_sec(self, kaynak: str) -> None:
        if kaynak not in ("pencere", "tum"):
            return
        if kaynak == self.ekran_kaynak:
            return
        self.ekran_kaynak = kaynak
        self._ekran_arayuz_guncelle()
        self.ble.komut_gonder("ekran_kaynak", kaynak)
        if self.ekran_aktif:
            self._log_yaz(T("Ekran takibi kaynağı: ", "Screen tracking source: ")
                          + (T("tüm ekran", "full screen") if kaynak == "tum"
                             else T("ön plan penceresi", "foreground window")))

    def _ekran_takip_degistir(self) -> None:
        if self.ekran_aktif:
            self.ekran_aktif = False
            self._ekran_arayuz_guncelle()
            if not self.ambiyans_aktif and not self._amb_islemi_suruyor and not self.ble.birak_mi():
                self.ble.komut_gonder("ekran", None)
                self._log_yaz(T("Ekran takibi durduruldu — sabit renge dönüldü",
                                "Screen tracking stopped — back to solid color"))
            return
        self._devral_gerekirse()
        self.ekran_aktif = True
        self.acik = True
        self._guc_butonu_guncelle()
        self._tema_aktif = None
        self._anim_aktif = None
        self._anim_secimi_guncelle()
        self._efekt_aktif = None
        self._efekt_etiketi_ayarla(None)
        self._tema_secimi_guncelle()
        self._ekran_arayuz_guncelle()
        self.ble.komut_gonder("ekran", self.ekran_kaynak)
        self._log_yaz(T("Ekran takibi başlatıldı: ", "Screen tracking started: ")
                      + (T("tüm ekran (baskın renk)", "full screen (dominant color)")
                         if self.ekran_kaynak == "tum"
                         else T("ön plan penceresi (baskın renk)", "foreground window (dominant color)")))

    # --- ekran ambiyansı olayları ------------------------------------------

    def _amb_etiket(self, mod: str | None = None) -> str:
        return amb_etiketi(mod or self.ambiyans_mod or "?")

    def _amb_mod_sec(self, mod: str) -> None:
        self.ambiyans_mod = mod
        self.ayar["ambiyans_mod"] = mod
        self._amb_dugmelerini_guncelle()
        if self.ambiyans_aktif and not self._amb_islemi_suruyor:
            # hızlı tıklamalarda process'i defalarca öldürüp başlatmamak için kısa bekleme
            if self._amb_yeniden_job is not None:
                try:
                    self.root.after_cancel(self._amb_yeniden_job)
                except Exception:
                    pass
            self._amb_yeniden_job = self.root.after(450, self._amb_yeniden_baslat)

    def _amb_yeniden_baslat(self) -> None:
        self._amb_yeniden_job = None
        if self.ambiyans_aktif and not self._amb_islemi_suruyor:
            self._amb_baslat()

    def _amb_dugmelerini_guncelle(self) -> None:
        for mod, btn in self._amb_dugmeleri.items():
            btn.sec(mod == self.ambiyans_mod, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
                    yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2, hover=CARD3,
                    yazi=MUTED, kenar=BORDER)

    def _amb_arayuz_guncelle(self) -> None:
        if self._amb_islemi_suruyor:
            metin, renk, nokta = T("İşlem sürüyor…", "Working…"), WARN, WARN
        elif self.ambiyans_aktif:
            metin, renk, nokta = T(f"Çalışıyor: {self._amb_etiket()}", f"Running: {self._amb_etiket()}"), OK, OK
        else:
            metin, renk, nokta = T("Çalışmıyor", "Stopped"), MUTED, DIM
        # not: durum metni değişmediyse widget'ları yeniden yazma
        if metin != self._son_amb_metni:
            self._son_amb_metni = metin
            self.lbl_amb_durum.config(text=metin, fg=renk)
            daire = _daire_foto(S(8), nokta)
            if daire is not None:
                self._amb_nokta_foto = daire
                self.amb_nokta.delete("all")
                self.amb_nokta.create_image(S(2), S(7), image=daire, anchor="nw")
            else:
                self.amb_nokta.itemconfig(self._amb_nokta_id, fill=nokta)
        try:
            if self.ambiyans_aktif and not self._amb_islemi_suruyor:
                self.btn_amb_durdur.ayarla(yetkisiz=False, renk=DANGER_BG, hover=DANGER_HOVER,
                                           yazi=DANGER_FG, kenar=DANGER_KENAR)
            else:
                self.btn_amb_durdur.ayarla(yetkisiz=True)
        except Exception:
            pass
        if self.ambiyans_aktif and not self._amb_islemi_suruyor:
            self.btn_amb_baslat.ayarla(metin=T("↻ Yeniden Başlat", "↻ Restart"))
        else:
            self.btn_amb_baslat.ayarla(metin=T("▶ Başlat", "▶ Start"))

    def _amb_baslat(self) -> None:
        if self._amb_islemi_suruyor:
            return
        if self._amb_yeniden_job is not None:
            try:
                self.root.after_cancel(self._amb_yeniden_job)
            except Exception:
                pass
            self._amb_yeniden_job = None
        mod = self.ambiyans_mod
        self._amb_islemi_suruyor = True
        if self.ekran_aktif:
            self.ekran_aktif = False
            self._ekran_arayuz_guncelle()
        self._amb_arayuz_guncelle()
        self._log_yaz(T(f"Ekran ambiyansı başlatılıyor: {self._amb_etiket(mod)}",
                        f"Starting screen ambience: {self._amb_etiket(mod)}"))

        def is_yap() -> None:
            try:
                with self._islem_kilit:
                    self.ble.birak()
                    self.ble.birak_bekle(5.5)
                    ambiyans_durdur()
                    time.sleep(0.45)
                    ok = ambiyans_baslat(mod)
                if not ok:
                    self.ble.devral()
                self._amb_kuyruk.put(("baslatildi", mod, ok))
            except Exception as e:
                self.ble.devral()
                self._amb_kuyruk.put(("hata", str(e)))

        threading.Thread(target=is_yap, daemon=True, name="glowdeck-amb-baslat").start()

    def _amb_durdur(self) -> None:
        if self._amb_islemi_suruyor:
            return
        self._amb_islemi_suruyor = True
        self._amb_arayuz_guncelle()
        self._log_yaz(T("Ekran ambiyansı durduruluyor…", "Stopping screen ambience…"))

        def is_yap() -> None:
            try:
                with self._islem_kilit:
                    ambiyans_durdur()
                    time.sleep(0.45)
                    self.ble.devral()
                self._amb_kuyruk.put(("durdu",))
            except Exception as e:
                self._amb_kuyruk.put(("hata", str(e)))

        threading.Thread(target=is_yap, daemon=True, name="glowdeck-amb-durdur").start()

    def _devral_gerekirse(self) -> None:
        """Ambiyans çalışıyorsa durdurup şeridi kontrol uygulamasına geri alır."""
        if self.ambiyans_aktif or self._amb_islemi_suruyor or self.ble.birak_mi() or self._amb_yeniden_job is not None:
            if self._amb_yeniden_job is not None:
                try:
                    self.root.after_cancel(self._amb_yeniden_job)
                except Exception:
                    pass
                self._amb_yeniden_job = None
            with self._islem_kilit:
                vardi = self.ambiyans_aktif or ambiyans_calisiyor()[0] or self._amb_islemi_suruyor
                if vardi:
                    ambiyans_durdur()
                self.ambiyans_aktif = False
                self._amb_islemi_suruyor = False
                if vardi:
                    time.sleep(0.45)
                self.ble.devral()
            self._amb_arayuz_guncelle()
            self._log_yaz(T("Kontrol uygulaması şeridi devraldı",
                            "Control app took over the strip"))

    def _amb_mesaj_isle(self, mesaj: tuple) -> None:
        if mesaj[0] == "baslatildi":
            _t, mod, ok = mesaj
            self._amb_islemi_suruyor = False
            calisiyor = ok and ambiyans_calisiyor()[0]
            if calisiyor:
                self.ambiyans_aktif = True
                self._log_yaz(T(f"Ekran ambiyansı çalışıyor: {self._amb_etiket(mod)}",
                                f"Screen ambience running: {self._amb_etiket(mod)}"))
            else:
                self.ambiyans_aktif = False
                self._log_yaz(T("Ekran ambiyansı başlatılamadı", "Could not start screen ambience")
                              if not ok else
                              T("Ambiyans başlatıldı ama şerit devralındı",
                                "Ambience started but the strip was taken back"))
            self._amb_arayuz_guncelle()
        elif mesaj[0] == "durdu":
            self._amb_islemi_suruyor = False
            self.ambiyans_aktif = False
            self._amb_arayuz_guncelle()
            self._log_yaz(T("Ekran ambiyansı durduruldu — kontrol sende",
                            "Screen ambience stopped — you're in control"))
        elif mesaj[0] == "hata":
            self._amb_islemi_suruyor = False
            self.ambiyans_aktif = ambiyans_calisiyor()[0]
            self._amb_arayuz_guncelle()
            self._log_yaz(T(f"Ambiyans işlemi hatası: {_kisa(mesaj[1], 60)}",
                            f"Ambience operation error: {_kisa(mesaj[1], 60)}"))

    def _amb_renk_ilet(self) -> None:
        """Ambiyans sürecinden gelen canlı rengi kasa/klavye/fareye iletir."""
        if not self.ambiyans_aktif:
            self._amb_renk_son_iletilen = None
            self._amb_renk_log = False
            return
        dinleyici = getattr(self, "_amb_renk_dinleyici", None)
        if dinleyici is None:
            return
        rgb, zaman = dinleyici.son()
        if rgb is None or time.monotonic() - zaman > 1.2:
            return
        if rgb == self._amb_renk_son_iletilen:
            return
        self._amb_renk_son_iletilen = rgb
        if not getattr(self, "_amb_renk_log", False):
            self._amb_renk_log = True
            self._log_yaz(T("Ambiyans rengi kasa/klavye/fareye aktarılıyor",
                            "Ambience color forwarded to case/keyboard/mouse"))
        if self.kasa is not None:
            try:
                self.kasa.renk_gonder(rgb)
            except Exception:
                pass
        if self.cevre is not None:
            try:
                self.cevre.renk_gonder(rgb)
            except Exception:
                pass

    def _ambiyans_yokla(self) -> None:
        try:
            if not self._amb_islemi_suruyor:
                ok, _pid, mod = ambiyans_calisiyor()
                degisti = False
                if ok and not self.ambiyans_aktif:
                    self.ambiyans_aktif = True
                    if mod in AMB_ETIKET:
                        self.ambiyans_mod = mod
                        self._amb_dugmelerini_guncelle()
                    degisti = True
                elif not ok and self.ambiyans_aktif:
                    self.ambiyans_aktif = False
                    if self.ble.birak_mi():
                        self.ble.devral()
                    degisti = True
                if degisti:
                    self._amb_arayuz_guncelle()
        except Exception:
            pass
        self.root.after(1000, self._ambiyans_yokla)

    # --- periyodik arayüz güncellemesi -------------------------------------

    def _periyodik(self) -> None:
        if self._cikis_bitti:
            try:
                self.root.destroy()
            except Exception:
                pass
            return
        self._ui_kuyruk_isle()
        if self._cikis_yapiliyor:
            self.root.after(50, self._periyodik)
            return
        try:
            self._amb_renk_ilet()
        except Exception:
            pass
        try:
            while True:
                mesaj = self._amb_kuyruk.get_nowait()
                self._amb_mesaj_isle(mesaj)
        except queue.Empty:
            pass

        # zamanlama / gece modu, sahne listesi ve sahne düğmeleri (2 sn'de bir)
        simdi = time.time()
        if simdi - self._zaman_son_kontrol >= 2.0:
            self._zaman_son_kontrol = simdi
            try:
                self._zaman_tik()
            except Exception as e:
                self._log_yaz(T(f"Zamanlama hatası: {_kisa(e, 50)}",
                                f"Schedule error: {_kisa(e, 50)}"))
            try:
                self._playlist_tik(simdi)
            except Exception:
                pass
            self._sahne_dugmelerini_guncelle()

        p = self.ble.paylasim_kopya()
        rgb = p.get("son_rgb", (0, 0, 0))
        canli_mod = ("amb", self.ambiyans_mod) if self.ambiyans_aktif else None
        if canli_mod != self._son_canli_mod or (canli_mod is None and rgb != self._son_canli):
            self._son_canli_mod = canli_mod
            self._son_canli = rgb
            if canli_mod is not None:
                self.canli_tuval.ayarla(
                    f"{T('AMBİYANS', 'AMBIENCE')} · {self._amb_etiket().upper()}",
                    dolgu=CARD2, yazi=TITLE, kenar=ACCENT)
            else:
                hx = hex_rgb(rgb)
                self.canli_tuval.ayarla(f"{T('CANLI', 'LIVE')}  {hx.upper()}", dolgu=hx,
                                        yazi=yazi_rengi(rgb), kenar=BORDER_HOVER)

        self._ekran_durum_guncelle(p)
        self._kasa_durum_guncelle()
        self._cevre_durum_guncelle()

        # bağlantı göstergesi
        if self.ambiyans_aktif:
            metin, nokta = T(f"Ambiyans · {self._amb_etiket()}", f"Ambience · {self._amb_etiket()}"), ACCENT
        elif p.get("bagli"):
            mac = self.ble.mac or "GATT--DEMO"
            metin, nokta = T(f"Bağlı · {mac}", f"Connected · {mac}"), OK
        else:
            metin, nokta = durum_cevir(p.get("metin")), WARN
        if metin != self._son_baglanti_metni or nokta != self._son_baglanti_rengi:
            self._son_baglanti_metni = metin
            self._son_baglanti_rengi = nokta
            self.baglanti_pil.ayarla(metin, nokta_renk=nokta)

        with self._log_kilit:
            mesaj = self._son_mesaj
        if self.lbl_son.cget("text") != _kisa(mesaj, 90):
            self.lbl_son.config(text=_kisa(mesaj, 90))

        self.root.after(50, self._periyodik)

    # --- sahneler / durum uygulama ------------------------------------------

    def _durum_yakala(self) -> dict:
        """Arayüzdeki güncel ışık durumunu (sahne / gece yedeği için) sözlük olarak döndürür."""
        tur = ("ekran" if self.ekran_aktif else
               ("tema" if self._tema_aktif else
                ("anim" if self._anim_aktif else
                 ("efekt" if self._efekt_aktif is not None else "static"))))
        return {
            "tur": tur, "rgb": list(self._rgb), "parlaklik": int(self.parlaklik),
            "tema": self._tema_aktif, "tema_hiz": float(self.tema_hiz),
            "efekt": self._efekt_aktif, "efekt_hiz": int(self.efekt_hiz),
            "anim": self._anim_aktif,
            "yon_ileri": bool(self.yon_ileri), "ekran_kaynak": self.ekran_kaynak,
            "acik": bool(self.acik), "kasa_senkron": bool(self.kasa_senkron),
            "kasa_acik": bool(self.kasa_acik),
        }

    def _durum_uygula(self, d: dict) -> None:
        """Bir sahne / gece modu / yedek sözlüğünü arayüze ve şeride uygular."""
        # durum sözlüklerinde ad olmayabilir; _sahne_temizle ad zorunlu tutuyor
        temiz = _sahne_temizle(d, ad=str(d.get("ad") or "durum"))
        if temiz is None:
            return
        self._devral_gerekirse()
        rgb = list(temiz["rgb"])
        self._rgb = rgb
        for i in range(3):
            try:
                self._rgb_kaydiranlar[i].ayarla(self._rgb[i])
                self._rgb_etiketler[i].config(text=str(self._rgb[i]))
            except Exception:
                pass
        self._statik_onizleme_guncelle()
        self.parlaklik = int(temiz["parlaklik"])
        try:
            self.kay_parlaklik.ayarla(self.parlaklik)
            self.lbl_parlaklik.config(text=f"%{self.parlaklik}")
        except Exception:
            pass
        self.tema_hiz = float(temiz["tema_hiz"])
        self.efekt_hiz = int(temiz["efekt_hiz"])
        try:
            self.kay_tema_hiz.ayarla(self.tema_hiz)
            self.lbl_tema_hiz.config(text=f"{self.tema_hiz:.2f}×")
            self.kay_efekt_hiz.ayarla(self.efekt_hiz)
            self.lbl_efekt_hiz.config(text=str(self.efekt_hiz))
        except Exception:
            pass
        self.yon_ileri = bool(temiz["yon_ileri"])
        self._yon_dugmelerini_guncelle()
        self.ekran_kaynak = temiz["ekran_kaynak"]
        tur = temiz["tur"]
        tema = temiz["tema"]
        efekt = temiz["efekt"]
        anim = temiz.get("anim")
        acik = bool(temiz["acik"])
        self.acik = acik
        self._tema_aktif = tema if tur == "tema" else None
        self._efekt_aktif = efekt if tur == "efekt" else None
        self._anim_aktif = anim if tur == "anim" else None
        self.ekran_aktif = (tur == "ekran")
        self._efekt_etiketi_ayarla(self._efekt_aktif)
        self._tema_secimi_guncelle()
        self._anim_secimi_guncelle()
        self._ekran_arayuz_guncelle()
        # kasa ışıkları
        self.kasa_acik = bool(temiz["kasa_acik"])
        self.kasa_senkron = bool(temiz["kasa_senkron"])
        try:
            self.kasa.guc_ayarla(self.kasa_acik)
            self.kasa.senkron_ayarla(self.kasa_senkron)
            if self.kasa_senkron:
                self.kasa.renk_gonder(tuple(self._rgb))
        except Exception:
            pass
        self._kasa_butonlari_guncelle()
        self._son_kasa_metin = None
        # BLE komutları (sıra önemli: renk → mod → mod parametreleri)
        komutlar: list[tuple] = [("renk", rgb[0], rgb[1], rgb[2]),
                                 ("parlaklik", self.parlaklik)]
        if tur == "tema" and tema:
            komutlar += [("tema_hiz", self.tema_hiz), ("tema", tema)]
        elif tur == "anim" and anim:
            komutlar += [("tema_hiz", self.tema_hiz), ("anim", anim)]
        elif tur == "efekt" and efekt is not None:
            komutlar += [("efekt", efekt), ("efekt_hiz", self.efekt_hiz),
                         ("yon", self.yon_ileri)]
        elif tur == "ekran":
            komutlar += [("ekran_kaynak", self.ekran_kaynak),
                         ("ekran", self.ekran_kaynak)]
        if not acik:
            komutlar.append(("kapat",))
        for k in komutlar:
            self.ble.komut_gonder(*k)
        self._guc_butonu_guncelle()

    def _sahneleri_listele(self) -> list[dict]:
        return list(HAZIR_SAHNELER) + list(self._sahneler)

    def _sahne_adi(self, sahne: dict) -> str:
        if diller.dil_secili() == "en":
            return str(sahne.get("ad_en") or sahne.get("ad") or "?")
        return str(sahne.get("ad") or "?")

    def _sahne_bul(self, sid: str) -> dict | None:
        for s in self._sahneleri_listele():
            if s.get("id") == sid:
                return s
        return None

    def _sahne_esles(self, sahne: dict, durum: dict) -> bool:
        if not durum.get("acik"):
            return False
        for k in ("tur", "parlaklik", "kasa_senkron", "kasa_acik"):
            if sahne.get(k) != durum.get(k):
                return False
        tur = sahne.get("tur")
        if tur == "static":
            return list(sahne.get("rgb") or []) == list(durum.get("rgb") or [])
        if tur == "tema":
            return sahne.get("tema") == durum.get("tema")
        if tur == "efekt":
            return (sahne.get("efekt") == durum.get("efekt")
                    and list(sahne.get("rgb") or []) == list(durum.get("rgb") or []))
        if tur == "ekran":
            return sahne.get("ekran_kaynak") == durum.get("ekran_kaynak")
        return False

    def _sahne_dugmelerini_yenile(self) -> None:
        kutu = getattr(self, "_sahne_kutu", None)
        if kutu is None:
            return
        for w in list(kutu.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        self._sahne_dugmeleri: list[tuple[Dugme, dict]] = []
        for s in self._sahneleri_listele():
            ad = self._sahne_adi(s)
            kisa_ad = ad if len(ad) <= 12 else ad[:11] + "…"
            b = Dugme(kutu, metin=kisa_ad,
                      komut=lambda sid=s["id"]: self._sahne_sec(sid),
                      bg=CARD, renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER,
                      font=f_g(9, True), yukseklik=30, px=11, yaricap=10)
            b.pack(side="left", padx=(0, S(4)))
            if str(s.get("id", "")).startswith("hazir_"):
                _ipucu_ekle(b, T(f"{ad} — hazır sahne · tıkla: uygula",
                                 f"{ad} — built-in scene · click: apply"))
            else:
                b.bind("<Button-3>", lambda _e, sid=s["id"]: self._sahne_sil_sor(sid))
                _ipucu_ekle(b, T(f"{ad} — tıkla: uygula · sağ tık: sil",
                                 f"{ad} — click: apply · right-click: delete"))
            self._sahne_dugmeleri.append((b, s))
        self._sahne_dugmelerini_guncelle()

    def _sahne_dugmelerini_guncelle(self) -> None:
        try:
            durum = self._durum_yakala()
        except Exception:
            return
        for b, s in getattr(self, "_sahne_dugmeleri", []):
            try:
                b.sec(self._sahne_esles(s, durum), renk_sec=ACCENT_DIM,
                      hover_sec=ACCENT_DIM_HOVER, yazi_sec="#dcd9ff", kenar_sec=ACCENT,
                      renk=CARD2, hover=CARD3, yazi=MUTED, kenar=BORDER)
            except Exception:
                pass

    def _sahne_sec(self, sid: str) -> None:
        sahne = self._sahne_bul(sid)
        if sahne is not None:
            self._sahne_uygula(sahne)

    def _sahne_uygula(self, sahne: dict | None) -> None:
        if not isinstance(sahne, dict):
            return
        temiz = _sahne_temizle(sahne, ad=sahne.get("ad") or "?", ad_en=sahne.get("ad_en"),
                               sid=sahne.get("id"))
        if temiz is None:
            return
        self._durum_uygula(temiz)
        ad = self._sahne_adi(temiz)
        self._log_yaz(T(f"Sahne uygulandı: {ad}", f"Scene applied: {ad}"))

    def _sahne_kaydet(self, ad: str) -> None:
        if len(self._sahneler) >= SAHNE_EN_FAZLA:
            return
        sid = f"k{int(time.time() * 1000)}"
        sahne = _sahne_temizle(self._durum_yakala(), ad=ad, ad_en=ad, sid=sid)
        if sahne is None:
            return
        self._sahneler.append(sahne)
        self._sahne_dugmelerini_yenile()
        self._tepsi_menusunu_yenile()
        self._log_yaz(T(f"Sahne kaydedildi: {ad}", f"Scene saved: {ad}"))
        try:
            self._ayar_kaydet()
        except Exception:
            pass

    def _sahne_kaydet_sor(self) -> None:
        eski = getattr(self, "_sahne_kaydet_penceresi", None)
        if eski is not None:
            try:
                if eski.winfo_exists():
                    eski.lift()
                    eski.focus_force()
                    return
            except Exception:
                pass
        if len(self._sahneler) >= SAHNE_EN_FAZLA:
            self._log_yaz(T(
                f"En fazla {SAHNE_EN_FAZLA} özel sahne kaydedilebilir — önce birini sil (sağ tık)",
                f"At most {SAHNE_EN_FAZLA} custom scenes can be saved — delete one first (right-click)"))
            return
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(T("Sahne Kaydet", "Save Scene"))
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        self._sahne_kaydet_penceresi = win
        kutu = tk.Frame(win, bg=BG)
        kutu.pack(fill="both", expand=True, padx=S(20), pady=S(18))
        tk.Label(kutu, text=T("Sahneye bir ad ver", "Name this scene"), bg=BG, fg=FG,
                 font=f_b(13, True)).pack(anchor="w")
        tk.Label(kutu, text=T("Şu anki renk, parlaklık, tema/efekt ve kasa durumu kaydedilir.",
                              "The current color, brightness, theme/effect and case state are saved."),
                 bg=BG, fg=MUTED, font=f_g(9), justify="left",
                 wraplength=S(330)).pack(anchor="w", pady=(S(2), S(10)))
        var = tk.StringVar(value=T("Sahnem", "My scene"))
        gir = _girdi(kutu, 28, var)
        gir.pack(fill="x")
        hata = tk.Label(kutu, text="", bg=BG, fg=ERR, font=f_g(8))
        hata.pack(anchor="w", pady=(S(4), 0))
        dug = tk.Frame(kutu, bg=BG)
        dug.pack(fill="x", pady=(S(10), 0))

        def _kapat(_e=None) -> None:
            try:
                win.destroy()
            except Exception:
                pass
            self._sahne_kaydet_penceresi = None

        def _kaydet() -> None:
            ad = " ".join(gir.get().split()).strip()[:24]
            if not ad:
                hata.config(text=T("Lütfen bir ad yaz.", "Please enter a name."))
                return
            self._sahne_kaydet(ad)
            _kapat()

        Dugme(dug, metin=T("Kaydet", "Save"), komut=_kaydet, bg=BG, renk=ACCENT,
              hover=ACCENT_HOVER, yazi=ACCENT_YAZI, kenar=None, font=f_g(10, True),
              yukseklik=34, px=18).pack(side="right")
        Dugme(dug, metin=T("Vazgeç", "Cancel"), komut=_kapat, bg=BG, renk=CARD, hover=CARD2,
              yazi=MUTED, kenar=BORDER, font=f_g(10, True), yukseklik=34,
              px=16).pack(side="right", padx=(0, S(8)))
        gir.bind("<Return>", lambda _e: _kaydet())
        win.bind("<Escape>", _kapat)
        _pencere_ortala(win, self.root)
        win.deiconify()
        self._koyu_baslik_cubugu(win)
        try:
            gir.focus_set()
            gir.select_range(0, "end")
        except Exception:
            pass

    def _sahne_sil_sor(self, sid: str) -> None:
        sahne = None
        for s in self._sahneler:
            if s.get("id") == sid:
                sahne = s
                break
        if sahne is None:
            return
        ad = self._sahne_adi(sahne)
        try:
            from tkinter import messagebox
            tamam = messagebox.askokcancel(
                T("Sahneyi sil", "Delete scene"),
                T(f"'{ad}' sahnesi silinsin mi?", f"Delete the scene '{ad}'?"),
                parent=self.root)
        except Exception:
            tamam = True
        if not tamam:
            return
        self._sahneler = [s for s in self._sahneler if s.get("id") != sid]
        self._sahne_dugmelerini_yenile()
        self._tepsi_menusunu_yenile()
        self._log_yaz(T(f"Sahne silindi: {ad}", f"Scene deleted: {ad}"))
        try:
            self._ayar_kaydet()
        except Exception:
            pass

    # --- sahne listesi (playlist) -------------------------------------------

    def _playlist_dugmesini_guncelle(self) -> None:
        try:
            if self._playlist_aktif:
                self.btn_playlist.ayarla(metin=T("■ Liste", "■ Playlist"), renk=ACCENT_DIM,
                                         hover=ACCENT_DIM_HOVER, yazi="#dcd9ff", kenar=ACCENT)
            else:
                self.btn_playlist.ayarla(metin=T("▶ Liste", "▶ Playlist"), renk=CARD2,
                                         hover=CARD3, yazi=MUTED, kenar=BORDER)
        except Exception:
            pass

    def _playlist_degistir(self) -> None:
        self._playlist_aktif = not self._playlist_aktif
        self._playlist_sonraki = 0.0
        self._playlist_sira = -1
        self.ayar["playlist"] = self._playlist_aktif
        self._playlist_dugmesini_guncelle()
        self._log_yaz(T("Sahne listesi açıldı", "Scene playlist started")
                      if self._playlist_aktif else
                      T("Sahne listesi durduruldu", "Scene playlist stopped"))
        try:
            self._ayar_kaydet()
        except Exception:
            pass

    def _playlist_tik(self, simdi: float) -> None:
        if not self._playlist_aktif:
            return
        if self._zaman_son_durum != "normal":
            return  # gece modu / zamanlanmış kapatma sırasında sahne değiştirme
        if self._amb_islemi_suruyor or self._cikis_yapiliyor:
            return
        try:
            aralik = max(5, min(3600, int(self.ayar.get("playlist_sn", 30) or 30)))
        except Exception:
            aralik = 30
        if self._playlist_sonraki <= 0.0:
            self._playlist_sonraki = simdi + aralik
            return
        if simdi < self._playlist_sonraki:
            return
        self._playlist_sonraki = simdi + aralik
        sahneler = self._sahneleri_listele()
        if not sahneler:
            return
        self._playlist_sira = (self._playlist_sira + 1) % len(sahneler)
        self._sahne_uygula(sahneler[self._playlist_sira])

    # --- zamanlama / gece modu ----------------------------------------------

    def _zamanlama(self) -> dict:
        z = dict(VARSAYILAN_ZAMANLAMA)
        ham = self.ayar.get("zamanlama")
        if isinstance(ham, dict):
            z.update(ham)
        return z

    def _zaman_durumu(self, simdi: time.struct_time | None = None) -> str:
        z = self._zamanlama()
        if not (z.get("acik") or z.get("gece")):
            return "normal"
        dt = simdi or time.localtime()
        dakika = dt.tm_hour * 60 + dt.tm_min
        if z.get("acik") and _zaman_icinde(dakika, _hhmm_dakika(z.get("kapat"), 23 * 60 + 30),
                                          _hhmm_dakika(z.get("ac"), 8 * 60)):
            return "kapali"
        if z.get("gece") and _zaman_icinde(dakika, _hhmm_dakika(z.get("gece_bas"), 21 * 60),
                                          _hhmm_dakika(z.get("gece_bitis"), 7 * 60)):
            return "gece"
        return "normal"

    def _gece_durumu(self) -> dict:
        z = self._zamanlama()
        return {
            "tur": "static", "rgb": list(z.get("gece_rgb") or [255, 150, 60]),
            "parlaklik": max(1, min(100, int(z.get("gece_parlaklik", 35) or 35))),
            "acik": True, "kasa_senkron": bool(self.kasa_senkron),
            "kasa_acik": bool(self.kasa_acik),
        }

    def _isiklari_kapat_zorla(self) -> None:
        """Zamanlanmış kapatma: renk/parlaklık ayarlarına dokunmadan ışıkları ve kasayı söndürür."""
        self._devral_gerekirse()
        self.acik = False
        self.kasa_acik = False
        try:
            self.kasa.guc_ayarla(False)
        except Exception:
            pass
        self._kasa_butonlari_guncelle()
        self._son_kasa_metin = None
        self.ble.komut_gonder("kapat")
        self._guc_butonu_guncelle()

    def _zaman_tik(self) -> None:
        if self._amb_islemi_suruyor or self._cikis_yapiliyor:
            return
        durum = self._zaman_durumu()
        onceki = self._zaman_son_durum or "normal"
        if durum == onceki:
            return
        self._zaman_son_durum = durum
        if durum == "gece":
            if onceki == "kapali" and self._zaman_kapatti:
                # kapalı → gece: ışıkları gece moduyla yak; yedek (gündüz durumu) korunur
                self._zaman_kapatti = False
            else:
                self._zaman_yedek = self._durum_yakala()
            self._durum_uygula(self._gece_durumu())
            self._log_yaz(T("Gece modu başladı — sıcak, loş ışık", "Night mode started — warm, dim light"))
        elif durum == "kapali":
            if self._zaman_yedek is None:
                self._zaman_yedek = self._durum_yakala()
            self._zaman_kapatti = True
            self._isiklari_kapat_zorla()
            self._log_yaz(T("Zamanlanmış kapatma: ışıklar kapatıldı",
                            "Scheduled off: lights turned off"))
        elif durum == "normal" and onceki in ("gece", "kapali"):
            if self._zaman_yedek is not None and (onceki == "gece" or self._zaman_kapatti):
                self._durum_uygula(self._zaman_yedek)
                self._zaman_yedek = None
                self._zaman_kapatti = False
                self._log_yaz(T("Zamanlanmış açma: ışıklar eski haline döndü",
                                "Scheduled on: lights restored"))

    # --- global kısayollar ---------------------------------------------------

    def _kisayollari_baslat(self) -> None:
        self._kisayollari_durdur()
        if not self.ayar.get("kisayol_acik", True):
            return
        try:
            self._kisayol_thread = kisayol_mod.GlobalHotkeys(
                KISAYOL_TANIM,
                callback=lambda ad: self._ui_kuyruk.put(("hotkey", ad)),
                log_cb=lambda m: self._ui_kuyruk.put(("kisayol_hata", m)))
            self._kisayol_thread.start()
        except Exception as e:
            self._kisayol_thread = None
            self._log_yaz(T(f"Kısayollar başlatılamadı: {_kisa(e, 50)}",
                            f"Could not start hotkeys: {_kisa(e, 50)}"))

    def _kisayollari_durdur(self) -> None:
        th = self._kisayol_thread
        self._kisayol_thread = None
        if th is not None:
            try:
                th.durdur()
            except Exception:
                pass

    def _kisayol_isle(self, ad: str) -> None:
        if self._cikis_yapiliyor:
            return
        if ad == "guc":
            self._guc_degistir()
        elif ad == "tema":
            ids = [t["id"] for t in temalar.TEMALAR]
            if not ids:
                return
            if self._tema_aktif in ids:
                yeni = ids[(ids.index(self._tema_aktif) + 1) % len(ids)]
            else:
                yeni = ids[0]
            self._tema_sec(yeni)
            self._log_yaz(T(f"Kısayol: sonraki tema → {temalar.TEMA_AD.get(yeni, yeni)}",
                            f"Hotkey: next theme → {temalar.TEMA_AD_EN.get(yeni, yeni)}"))
        elif ad in ("parlak_arti", "parlak_eksi"):
            adim = 10 if ad == "parlak_arti" else -10
            yeni = max(1, min(100, int(self.parlaklik) + adim))
            if yeni != self.parlaklik:
                self.parlaklik = yeni
                self.lbl_parlaklik.config(text=f"%{yeni}")
                try:
                    self.kay_parlaklik.ayarla(yeni)
                except Exception:
                    pass
                self._parlaklik_degisti(yeni)
                self._log_yaz(T(f"Parlaklık: %{yeni}", f"Brightness: {yeni}%"))
        elif ad.startswith("sahne_"):
            try:
                idx = int(ad.split("_", 1)[1]) - 1
            except Exception:
                return
            sahneler = self._sahneleri_listele()
            if 0 <= idx < len(sahneler):
                self._sahne_uygula(sahneler[idx])

    # --- güncelleme denetimi -------------------------------------------------

    def _guncelleme_denetle(self, elle: bool = False) -> None:
        self._guncelleme_job = None

        def is_yap() -> None:
            try:
                etiket = updater.guncelleme_var_mi(updater.SURUM)
            except Exception:
                etiket = None
            self._ui_kuyruk.put(("guncelleme", etiket, bool(elle)))

        threading.Thread(target=is_yap, daemon=True, name="glowdeck-guncelleme").start()

    def _guncelleme_sonucu(self, etiket, elle: bool = False) -> None:
        if etiket:
            self._guncelleme_surum = str(etiket)
            self._log_yaz(T(f"Yeni sürüm mevcut: {etiket}",
                            f"New version available: {etiket}"))
        else:
            self._guncelleme_surum = None
            if elle:
                self._log_yaz(T(f"Güncel sürümdesin (v{updater.SURUM})",
                                f"You're up to date (v{updater.SURUM})"))
        self._guncelleme_arayuz_guncelle()

    def _guncelleme_arayuz_guncelle(self) -> None:
        lbl = getattr(self, "lbl_guncelle", None)
        if lbl is None:
            return
        try:
            if self._guncelleme_surum:
                lbl.config(text=T(f"⬆ Yeni sürüm {self._guncelleme_surum}",
                                  f"⬆ New version {self._guncelleme_surum}"))
                lbl.pack(side="right", padx=(0, S(6)))
            else:
                lbl.pack_forget()
        except Exception:
            pass

    def _guncelleme_ac(self) -> None:
        try:
            import webbrowser
            webbrowser.open(SURUM_URL, new=2)
        except Exception as e:
            self._log_yaz(T(f"Güncelleme sayfası açılamadı: {_kisa(e, 50)}",
                            f"Could not open the releases page: {_kisa(e, 50)}"))

    # --- ayarlar penceresi (zamanlama, gece modu, kısayol, güncelleme) -------

    def _ayarlar_penceresi(self) -> None:
        eski = self._ayar_penceresi
        if eski is not None:
            try:
                if eski.winfo_exists():
                    eski.lift()
                    eski.focus_force()
                    return
            except Exception:
                pass
        z = self._zamanlama()
        win = tk.Toplevel(self.root)
        win.withdraw()
        win.title(T("GlowDeck — Ayarlar", "GlowDeck — Settings"))
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self.root)
        self._ayar_penceresi = win
        govde = tk.Frame(win, bg=BG)
        govde.pack(fill="both", expand=True, padx=S(18), pady=S(16))

        # --- Zamanlama
        dis, ic = self._kart(govde, T("Zamanlama", "Schedule"),
                             T("bilgisayar saatiyle", "local clock"))
        dis.pack(fill="x", pady=(0, S(10)))
        var_acik = tk.BooleanVar(value=bool(z.get("acik")))
        var_gece = tk.BooleanVar(value=bool(z.get("gece")))
        _onay(ic, T("Zamanlanmış aç / kapat", "Scheduled on / off"), var_acik).pack(anchor="w")
        satir = tk.Frame(ic, bg=CARD)
        satir.pack(fill="x", pady=(S(4), S(10)))
        tk.Label(satir, text=T("Kapat", "Off"), bg=CARD, fg=MUTED, font=f_g(9)).pack(side="left")
        e_kapat = _girdi(satir, 7, tk.StringVar(value=str(z.get("kapat") or "23:30")))
        e_kapat.pack(side="left", padx=(S(6), S(16)))
        tk.Label(satir, text=T("Aç", "On"), bg=CARD, fg=MUTED, font=f_g(9)).pack(side="left")
        e_ac = _girdi(satir, 7, tk.StringVar(value=str(z.get("ac") or "08:00")))
        e_ac.pack(side="left", padx=(S(6), S(10)))
        tk.Label(satir, text=T("SS:DD (24 saat)", "HH:MM (24h)"), bg=CARD, fg=DIM,
                 font=f_g(8)).pack(side="left")

        _onay(ic, T("Gece modu — akşam sıcak ve loş ışık, sabah eski hâline döner",
                    "Night mode — warm dim light in the evening, restores in the morning"),
              var_gece).pack(anchor="w")
        satir = tk.Frame(ic, bg=CARD)
        satir.pack(fill="x", pady=(S(4), 0))
        tk.Label(satir, text=T("Başlangıç", "Start"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left")
        e_gb = _girdi(satir, 7, tk.StringVar(value=str(z.get("gece_bas") or "21:00")))
        e_gb.pack(side="left", padx=(S(6), S(12)))
        tk.Label(satir, text=T("Bitiş", "End"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left")
        e_gbit = _girdi(satir, 7, tk.StringVar(value=str(z.get("gece_bitis") or "07:00")))
        e_gbit.pack(side="left", padx=(S(6), S(12)))
        tk.Label(satir, text=T("Parlaklık %", "Brightness %"), bg=CARD, fg=MUTED,
                 font=f_g(9)).pack(side="left")
        e_gp = _girdi(satir, 4, tk.StringVar(value=str(z.get("gece_parlaklik", 35))))
        e_gp.pack(side="left", padx=(S(6), 0))

        # --- Kısayollar + liste aralığı
        dis2, ic2 = self._kart(govde, T("Kısayollar", "Hotkeys"),
                               T("uygulama arka planda olsa da çalışır", "work while in background"))
        dis2.pack(fill="x", pady=(0, S(10)))
        var_kis = tk.BooleanVar(value=bool(self.ayar.get("kisayol_acik", True)))
        var_gunc = tk.BooleanVar(value=bool(self.ayar.get("guncelleme_kontrol", True)))
        _onay(ic2, T("Global kısayolları etkinleştir", "Enable global hotkeys"), var_kis).pack(anchor="w")
        for metin_tr, metin_en in (
            ("Ctrl+Alt+L — Işıkları aç / kapat", "Ctrl+Alt+L — Turn lights on / off"),
            ("Ctrl+Alt+N — Sonraki tema", "Ctrl+Alt+N — Next theme"),
            ("Ctrl+Alt+↑ / ↓ — Parlaklık +10 / −10", "Ctrl+Alt+↑ / ↓ — Brightness +10 / −10"),
            ("Ctrl+Alt+1 … 4 — 1.–4. sahne", "Ctrl+Alt+1 … 4 — Scene 1–4"),
        ):
            tk.Label(ic2, text=metin_tr if diller.dil_secili() == "tr" else metin_en,
                     bg=CARD, fg=MUTED, font=f_g(9), anchor="w").pack(fill="x", padx=(S(6), 0), pady=(S(1), 0))
        satir2 = tk.Frame(ic2, bg=CARD)
        satir2.pack(fill="x", pady=(S(8), 0))
        tk.Label(satir2, text=T("Sahne listesi aralığı", "Scene playlist interval"), bg=CARD,
                 fg=MUTED, font=f_g(9)).pack(side="left")
        e_pl = _girdi(satir2, 5, tk.StringVar(value=str(self.ayar.get("playlist_sn", 30) or 30)))
        e_pl.pack(side="left", padx=(S(8), S(6)))
        tk.Label(satir2, text=T("saniye", "seconds"), bg=CARD, fg=DIM, font=f_g(8)).pack(side="left")

        # --- Cihazlar (OpenRGB: kasa / klavye / fare)
        dis_cihaz, ic_cihaz = self._kart(
            govde, T("Cihazlar", "Devices"),
            T("OpenRGB cihazları · boş = otomatik", "OpenRGB devices · empty = automatic"))
        dis_cihaz.pack(fill="x", pady=(0, S(10)))
        otomatik = T("Otomatik", "Automatic")
        tumu = T("Tüm cihazlar (*)", "All devices (*)")
        cihaz_durum = tk.Label(ic_cihaz, text=T("OpenRGB taranıyor…", "Scanning OpenRGB…"),
                               bg=CARD, fg=MUTED, font=f_g(8), anchor="w", justify="left",
                               wraplength=S(430))
        cihaz_durum.pack(fill="x")
        cihaz_combo = {}
        cihaz_var = {}
        cihaz_etiket = {
            "openrgb_case_device": T("Kasa", "Case"),
            "openrgb_keyboard_device": T("Klavye", "Keyboard"),
            "openrgb_mouse_device": T("Fare", "Mouse"),
        }
        for anahtar in ("openrgb_case_device", "openrgb_keyboard_device", "openrgb_mouse_device"):
            satir_c = tk.Frame(ic_cihaz, bg=CARD)
            satir_c.pack(fill="x", pady=(S(5), 0))
            tk.Label(satir_c, text=cihaz_etiket[anahtar], bg=CARD, fg=FG,
                     font=f_g(9), width=8, anchor="w").pack(side="left")
            var = tk.StringVar(value=otomatik)
            cmb = ttk.Combobox(satir_c, state="readonly", style="GlowDeck.TCombobox",
                               textvariable=var, values=[otomatik], height=18, font=f_g(9))
            cmb.pack(side="left", fill="x", expand=True, padx=(S(6), 0))
            cihaz_combo[anahtar] = cmb
            cihaz_var[anahtar] = var
        for anahtar, cmb in cihaz_combo.items():
            deger = str(self.ayar.get(anahtar) or "").strip()
            g = otomatik if not deger else (tumu if deger == "*" else deger)
            cihaz_var[anahtar].set(g)
            if g not in (otomatik, tumu):
                cmb.configure(values=[otomatik, g])
        tarama = {"bitti": False, "liste": [], "hata": ""}

        def _cihazlari_tara():
            try:
                tarama["liste"] = kasa_mod.openrgb_cihazlari_listele(zaman_asimi=6.0)
            except Exception as e:
                tarama["hata"] = str(e)
            tarama["bitti"] = True

        threading.Thread(target=_cihazlari_tara, name="glowdeck-cihaz-tara",
                         daemon=True).start()

        def _cihazlari_doldur():
            if not win.winfo_exists():
                return
            if not tarama["bitti"]:
                win.after(200, _cihazlari_doldur)
                return
            liste = tarama["liste"]
            if tarama["hata"]:
                cihaz_durum.config(
                    text=T(f"OpenRGB taranamadı ({_kisa(tarama['hata'], 40)}) — "
                           "yerel HID sürücüleri yine çalışır.",
                           f"OpenRGB scan failed ({_kisa(tarama['hata'], 40)}) — "
                           "native HID drivers still work."),
                    fg=WARN)
                return
            if not liste:
                cihaz_durum.config(
                    text=T("OpenRGB'de cihaz bulunamadı.", "No devices found in OpenRGB."),
                    fg=WARN)
                return
            roller = kasa_mod.rolleri_sec(liste, {})
            rol_tr = {"case": "kasa", "keyboard": "klavye", "mouse": "fare"}
            rol_en = {"case": "case", "keyboard": "keyboard", "mouse": "mouse"}
            parcalar, adlar = [], []
            for d in liste:
                ad = str(d.get("name") or f"#{d.get('id')}")
                adlar.append(ad)
                rol = next((r for r, v in roller.items()
                            if any(x.get("id") == d.get("id") for x in v)), "case")
                et = rol_tr[rol] if diller.dil_secili() == "tr" else rol_en[rol]
                parcalar.append(f"{ad} ({et}, {len(d.get('leds', []))} LED)")
            cihaz_durum.config(
                text=T(f"OpenRGB: {len(liste)} cihaz · ", f"OpenRGB: {len(liste)} device(s) · ")
                     + "; ".join(parcalar), fg=MUTED)
            for anahtar, cmb in cihaz_combo.items():
                secenekler = [otomatik] + adlar
                if anahtar == "openrgb_case_device":
                    secenekler.append(tumu)
                g = cihaz_var[anahtar].get()
                if g not in secenekler and g not in (otomatik, tumu):
                    secenekler.append(g)
                cmb.configure(values=secenekler)

        win.after(200, _cihazlari_doldur)

        # --- Güncelleme
        dis3, ic3 = self._kart(govde, T("Güncelleme", "Updates"),
                               f"{T('sürüm', 'version')} v{updater.SURUM}")
        dis3.pack(fill="x", pady=(0, S(4)))
        _onay(ic3, T("Açılışta GitHub'da yeni sürüm var mı denetle",
                     "Check GitHub for a new version on startup"), var_gunc).pack(anchor="w")
        tk.Label(ic3, text=T("Yeni sürüm bulunursa alt çubukta bağlantı görünür.",
                             "If a new version is found, a link appears in the footer."),
                 bg=CARD, fg=DIM, font=f_g(8), anchor="w").pack(fill="x", pady=(S(2), 0))

        # --- düğmeler
        alt = tk.Frame(govde, bg=BG)
        alt.pack(fill="x", pady=(S(10), 0))
        hata = tk.Label(alt, text="", bg=BG, fg=ERR, font=f_g(8))
        hata.pack(side="left")

        def _kapat(_e=None) -> None:
            try:
                win.destroy()
            except Exception:
                pass
            self._ayar_penceresi = None

        def _kaydet() -> None:
            kapat = _hhmm_coz(e_kapat.get())
            ac = _hhmm_coz(e_ac.get())
            gb = _hhmm_coz(e_gb.get())
            gbit = _hhmm_coz(e_gbit.get())
            if None in (kapat, ac, gb, gbit):
                hata.config(text=T("Saat biçimi SS:DD olmalı (ör. 23:30)",
                                   "Time must be HH:MM (e.g. 23:30)"))
                return
            try:
                gp = int(str(e_gp.get()).strip())
                pl = int(str(e_pl.get()).strip())
            except Exception:
                hata.config(text=T("Parlaklık ve aralık sayı olmalı",
                                   "Brightness and interval must be numbers"))
                return
            if not (1 <= gp <= 100) or not (5 <= pl <= 3600):
                hata.config(text=T("Parlaklık 1-100, aralık 5-3600 olmalı",
                                   "Brightness 1-100, interval 5-3600"))
                return
            yeni_z = dict(z)
            yeni_z.update({"acik": bool(var_acik.get()), "kapat": kapat, "ac": ac,
                           "gece": bool(var_gece.get()), "gece_bas": gb, "gece_bitis": gbit,
                           "gece_parlaklik": gp,
                           "gece_rgb": list(z.get("gece_rgb") or [255, 150, 60])})
            self.ayar["zamanlama"] = yeni_z
            self.ayar["kisayol_acik"] = bool(var_kis.get())
            self.ayar["guncelleme_kontrol"] = bool(var_gunc.get())
            self.ayar["playlist_sn"] = pl
            yeni_secim = {}
            for anahtar, var in cihaz_var.items():
                g = var.get()
                yeni_secim[anahtar] = "" if g == otomatik else ("*" if g == tumu else g)
            eski_secim = {k: str(self.ayar.get(k) or "").strip() for k in yeni_secim}
            self.ayar.update(yeni_secim)
            try:
                self._ayar_kaydet()
            except Exception:
                pass
            if yeni_secim != eski_secim:
                try:
                    self._isik_suruculerini_yeniden_baslat()
                except Exception as e:
                    self._log_yaz(T(f"Işık sürücüleri yeniden başlatılamadı: {_kisa(e, 50)}",
                                    f"Could not restart light drivers: {_kisa(e, 50)}"))
            self._kisayollari_baslat()
            self._zaman_son_kontrol = 0.0
            self._log_yaz(T("Ayarlar kaydedildi", "Settings saved"))
            _kapat()

        Dugme(alt, metin=T("Kaydet", "Save"), komut=_kaydet, bg=BG, renk=ACCENT,
              hover=ACCENT_HOVER, yazi=ACCENT_YAZI, kenar=None, font=f_g(10, True),
              yukseklik=34, px=18).pack(side="right")
        Dugme(alt, metin=T("Vazgeç", "Cancel"), komut=_kapat, bg=BG, renk=CARD, hover=CARD2,
              yazi=MUTED, kenar=BORDER, font=f_g(10, True), yukseklik=34,
              px=16).pack(side="right", padx=(0, S(8)))
        win.bind("<Escape>", _kapat)
        _pencere_ortala(win, self.root)
        win.deiconify()
        self._koyu_baslik_cubugu(win)
        try:
            win.focus_force()
        except Exception:
            pass

    # --- arka plan / tepsi ---------------------------------------------------

    def _koyu_baslik_cubugu(self, pencere: tk.Misc | None = None) -> None:
        """Windows 11'de koyu başlık çubuğu + yuvarlak pencere köşeleri."""
        try:
            pencere = pencere or self.root
            pencere.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(pencere.winfo_id())
            if not hwnd:
                hwnd = pencere.winfo_id()
            dwm = ctypes.windll.dwmapi
            dwm.DwmSetWindowAttribute.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                                  ctypes.c_void_p, ctypes.c_uint]
            dwm.DwmSetWindowAttribute.restype = ctypes.c_long
            koyu = ctypes.c_int(1)
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 20, ctypes.byref(koyu),
                                      ctypes.sizeof(koyu))
            baslik = ctypes.c_uint(0x000F0907)   # COLORREF 0x00BBGGRR (BG)
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 35, ctypes.byref(baslik),
                                      ctypes.sizeof(baslik))
            yazi = ctypes.c_uint(0x00FBF2EE)     # FG
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 36, ctypes.byref(yazi),
                                      ctypes.sizeof(yazi))
            kose = ctypes.c_int(2)               # DWMWCP_ROUND
            dwm.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), 33, ctypes.byref(kose),
                                      ctypes.sizeof(kose))
        except Exception:
            pass

    def _tepsi_gorseli(self):
        try:
            from PIL import Image
            if IKON_DOSYA.exists():
                return Image.open(IKON_DOSYA).convert("RGBA")
        except Exception:
            pass
        try:
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.rounded_rectangle((2, 2, 62, 62), radius=15, fill=(17, 20, 32, 255),
                                outline=(124, 108, 255, 255), width=2)
            for i, rk in enumerate(((255, 180, 84), (255, 92, 168), (124, 108, 255))):
                cx = 17 + i * 15
                d.ellipse((cx - 6, 26, cx + 6, 38), fill=rk)
            return img
        except Exception:
            return None

    def _tepsi_menusu(self):
        import pystray

        def _sahne_tik(indeks: int):
            # pystray eylemleri tam olarak 0, 1 veya 2 parametre almalı
            return lambda ikon, oge: self._ui_kuyruk.put(("sahne", indeks))

        sahne_ogeleri = [
            pystray.MenuItem(self._sahne_adi(s), _sahne_tik(i))
            for i, s in enumerate(self._sahneleri_listele())
        ]
        return pystray.Menu(
            pystray.MenuItem(T("Pencereyi Göster", "Show Window"),
                             lambda ikon, oge: self._ui_kuyruk.put("goster"), default=True),
            pystray.MenuItem(T("Işıkları Aç / Kapat", "Lights On / Off"),
                             lambda ikon, oge: self._ui_kuyruk.put("guc")),
            pystray.MenuItem(T("Sahneler", "Scenes"), pystray.Menu(*sahne_ogeleri)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(T("Güncellemeyi denetle", "Check for updates"),
                             lambda ikon, oge: self._ui_kuyruk.put("guncelleme_denetle")),
            pystray.MenuItem(T("Çıkış (ışıkları kapat)", "Exit (turn lights off)"),
                             lambda ikon, oge: self._ui_kuyruk.put("cikis")),
        )

    def _tepsi_baslat(self) -> None:
        try:
            import pystray
        except Exception:
            return
        gorsel = self._tepsi_gorseli()
        if gorsel is None:
            return
        try:
            menu = self._tepsi_menusu()
            self._tepsi = pystray.Icon("glowdeck_kontrol", gorsel,
                                       T("GlowDeck", "GlowDeck"), menu)
            threading.Thread(target=self._tepsi.run, name="glowdeck-tepsi", daemon=True).start()
        except Exception as e:
            self._tepsi = None
            self._log_yaz(T(f"Tepsi simgesi başlatılamadı: {_kisa(e, 50)}",
                            f"Could not start tray icon: {_kisa(e, 50)}"))

    def _tepsi_menusunu_yenile(self) -> None:
        if self._tepsi is None:
            return
        try:
            self._tepsi.menu = self._tepsi_menusu()
            self._tepsi.update_menu()
        except Exception:
            pass

    def pencereyi_gizle(self) -> None:
        """X düğmesi: pencereyi tepsiye küçült; LED kontrolü arka planda sürer."""
        if self._cikis_yapiliyor:
            return
        self._arka_planda = True
        try:
            self.root.withdraw()
        except Exception:
            pass
        self._log_yaz(T("Pencere arka plana alındı — LED kontrolü devam ediyor",
                        "Window minimized to background — LED control continues"))
        if self._tepsi is not None and not self._tepsi_bildirdi:
            self._tepsi_bildirdi = True
            try:
                self._tepsi.notify(
                    T("GlowDeck arka planda çalışmaya devam ediyor. "
                      "Açmak için bu simgeye tıkla.",
                      "GlowDeck keeps running in the background. "
                      "Click this icon to open it."),
                    T("GlowDeck", "GlowDeck"))
            except Exception:
                pass

    def pencereyi_goster(self) -> None:
        if self._cikis_yapiliyor:
            return
        self._arka_planda = False
        try:
            self.root.deiconify()
            # Boyutu her seferinde garanti et (konum korunur); pencere asla küçük açılmasın
            try:
                self.root.geometry(f"{self._pencere_gen}x{self._pencere_yuk}")
            except Exception:
                pass
            self.root.lift()
            try:
                self.root.attributes("-topmost", True)
                self.root.after(180, lambda: self.root.attributes("-topmost", False))
            except Exception:
                pass
            self.root.focus_force()
        except Exception:
            pass

    def _ui_kuyruk_isle(self) -> None:
        """Tepsi menüsü ve ikinci örnek sinyallerini ana iş parçacığında işler."""
        try:
            while True:
                istek = self._ui_kuyruk.get_nowait()
                if isinstance(istek, tuple):
                    if istek[0] == "hotkey":
                        self._kisayol_isle(str(istek[1]))
                    elif istek[0] == "kisayol_hata":
                        ad = str(istek[1]).split(":", 1)[-1]
                        self._log_yaz(T(
                            f"Kısayol kullanılamıyor (başka bir uygulama kullanıyor olabilir): "
                            f"{KISAYOL_ADLARI.get(ad, ad)}",
                            f"Hotkey unavailable (another app may be using it): "
                            f"{KISAYOL_ADLARI.get(ad, ad)}"))
                    elif istek[0] == "sahne":
                        sahneler = self._sahneleri_listele()
                        try:
                            idx = int(istek[1])
                        except Exception:
                            idx = -1
                        if 0 <= idx < len(sahneler):
                            self._sahne_uygula(sahneler[idx])
                    elif istek[0] == "guncelleme":
                        self._guncelleme_sonucu(istek[1], bool(istek[2]) if len(istek) > 2 else False)
                    elif istek[0] == "guncelleme_denetle":
                        self._guncelleme_denetle(elle=True)
                    continue
                if istek == "goster":
                    self.pencereyi_goster()
                elif istek == "guc":
                    self._guc_degistir()
                elif istek == "guncelleme_denetle":
                    self._guncelleme_denetle(elle=True)
                elif istek == "ekran_yenile":
                    try:
                        self.root.after(350, self._ekran_degisti)
                    except Exception:
                        pass
                elif istek == "cikis":
                    self.cikis()
        except queue.Empty:
            pass
        try:
            if self._goster_olayi and _olay_imzali(self._goster_olayi):
                self.pencereyi_goster()
            if self._cikis_olayi and _olay_imzali(self._cikis_olayi):
                self.cikis()
        except Exception:
            pass

    def _sistem_olayi(self, olay: str) -> None:
        """Kapanma izleyicisinden (ayrı iş parçacığı) çağrılır:
        'kapanma' | 'uyku' | 'uyanis' | 'ekran'.

        Tk nesnelerine dokunmaz; BLE/kasa/çevre işçilerini kendi yöntemleriyle yönetir.
        """
        try:
            if olay == "ekran":
                self._ui_kuyruk.put("ekran_yenile")
                return
            if olay == "kapanma":
                with self._sistem_kilit:
                    if self._sistem_kapaniyor:
                        return  # WM_QUERYENDSESSION + WM_ENDSESSION: yalnızca bir kez
                    self._sistem_kapaniyor = True
                self._log_yaz(T("Kapanma sinyali: ışıklar kapatılıyor",
                                "Shutdown signal: turning lights off"))
                # Üç kapatmayı paralel yürüt: sorgu oturumunda ~5 sn var, bütçe ~1.8 sn.
                isler = (
                    lambda: self.ble.sistem_kapat(1.3),
                    lambda: self.kasa.durdur(kapat=True, bekle=0.4),
                    lambda: self.cevre.durdur(kapat=True, bekle=0.4),
                )
                iplikler = []
                for is_ in isler:
                    def _calistir(f=is_):
                        try:
                            f()
                        except Exception:
                            pass
                    t = threading.Thread(target=_calistir, daemon=True)
                    t.start()
                    iplikler.append(t)
                bitis = time.time() + 1.8
                for t in iplikler:
                    t.join(max(0.0, bitis - time.time()))
            elif olay == "uyku":
                with self._sistem_kilit:
                    self._uyku_on_kapali = (bool(getattr(self.ble, "kapali", False))
                                            or not bool(getattr(self, "acik", True)))
                # Uyku öncesi rengi hatırla; uyanınca kasa/çevre aynı renge dönsün.
                try:
                    p = self.ble.paylasim_kopya()
                    self._uyku_son_rgb = tuple(p.get("son_rgb") or self._rgb)
                except Exception:
                    self._uyku_son_rgb = tuple(self._rgb)
                try:
                    if getattr(self, "kasa", None) is not None and bool(getattr(self.kasa, "kasa_acik", False)):
                        self.kasa.guc_ayarla(False)
                        self._uyku_kasa_kapali = True
                except Exception:
                    pass
                try:
                    if getattr(self, "cevre", None) is not None:
                        self.cevre.renk_gonder((0, 0, 0))
                        self._uyku_cevre_kapali = True
                except Exception:
                    pass
                self._log_yaz(T("Uyku öncesi ışıklar kapatıldı", "Lights turned off before sleep"))
                try:
                    # wndproc'u fazla bloklamadan (≤0.45 sn) şeridi söndür.
                    self.ble.uyku_kapat(0.45)
                except Exception:
                    pass
            elif olay == "uyanis":
                self._log_yaz(T("Sistem uyandı: ışıklar geri açılıyor",
                                "System resumed: restoring lights"))
                try:
                    if getattr(self, "_uyku_kasa_kapali", False):
                        self._uyku_kasa_kapali = False
                        self.kasa.guc_ayarla(True)
                        self.kasa.renk_gonder(self._uyku_son_rgb)
                except Exception:
                    pass
                try:
                    if getattr(self, "_uyku_cevre_kapali", False):
                        self._uyku_cevre_kapali = False
                        self.cevre.renk_gonder(self._uyku_son_rgb)
                except Exception:
                    pass
                # Ambiyans modundaysa (bırakılmış) veya kullanıcı ışıkları kapatmışsa açma.
                if not getattr(self, "_uyku_on_kapali", False) and not self.ble.birak_mi():
                    self.ble.komut_gonder("ac")
        except Exception:
            pass

    def _ekran_degisti(self) -> None:
        """Monitör düzeni/çözünürlüğü değişince arayüzü yeniden ölçekleyip sığdırır."""
        if self._cikis_yapiliyor:
            return
        global OLCEK
        try:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        except Exception:
            x = y = None
        try:
            OLCEK = _DPI_OLCEK
            self._arayuzu_yeniden_kur()
            self._ekrana_sigdir()
            self._koyu_baslik_cubugu()
            if x is not None:
                try:
                    sw = self.root.winfo_screenwidth()
                    sh = self.root.winfo_screenheight()
                    x = max(0, min(x, sw - int(getattr(self, "_pencere_gen", 0) or 0)))
                    y = max(0, min(y, sh - int(getattr(self, "_pencere_yuk", 0) or 0)))
                    self.root.geometry(f"+{x}+{y}")
                except Exception:
                    pass
            self._log_yaz(T("Ekran düzeni değişti: arayüz yeniden sığdırıldı",
                            "Display layout changed: UI re-fitted"))
        except Exception:
            pass

    def _dili_degistir(self) -> None:
        """TR ↔ EN: dili kaydeder ve tüm arayüzü seçili dille yeniden kurar."""
        yeni = "en" if diller.dil_secili() == "tr" else "tr"
        diller.dil_ayarla(yeni, kaydet=True)
        self._dili_yenile()

    def _dili_yenile(self) -> None:
        try:
            self.root.title(T("GlowDeck", "GlowDeck"))
            self._arayuzu_yeniden_kur()
            self._ekrana_sigdir()
            self._koyu_baslik_cubugu()
            # tepsi menüsünü yeni dile göre güncelle
            if self._tepsi is not None:
                try:
                    self._tepsi.menu = self._tepsi_menusu()
                    self._tepsi.title = T("GlowDeck", "GlowDeck")
                    self._tepsi.update_menu()
                except Exception:
                    pass
            self._son_mesaj = T("Hazır", "Ready")
        except Exception as e:
            self._log_yaz(T(f"Dil değiştirilemedi: {_kisa(e, 60)}",
                            f"Could not change language: {_kisa(e, 60)}"))

    def _destek_ac(self) -> None:
        """GitHub Sponsors sayfasını varsayılan tarayıcıda açar."""
        try:
            import webbrowser
            webbrowser.open(DESTEK_URL, new=2)
        except Exception as e:
            self._log_yaz(T(f"Destek bağlantısı açılamadı: {_kisa(e, 50)}",
                            f"Could not open sponsor link: {_kisa(e, 50)}"))

    def _cikis_sor(self) -> None:
        try:
            from tkinter import messagebox
            tamam = messagebox.askokcancel(
                T("GlowDeck — Çıkış", "GlowDeck — Exit"),
                T("Uygulama tamamen kapanacak; şerit, kasa, klavye ve fare ışıkları söndürülecek.\n\n"
                  "Arka planda çalışmaya devam etmesi için pencereyi kapatman (X) yeterli.",
                  "The app will close completely; the strip, case, keyboard and mouse lights will be turned off.\n\n"
                  "Closing the window (X) is enough to keep it running in the background."),
                parent=self.root)
        except Exception:
            tamam = True
        if tamam:
            self.cikis()

    def cikis(self) -> None:
        """Gerçek çıkış: ayarları kaydet, ambiyansı durdur, şeridi kapat (parlaklık 1/1000)."""
        if self._cikis_yapiliyor:
            return
        self._cikis_yapiliyor = True
        self._log_yaz(T("Çıkış: ışıklar kapatılıyor", "Exit: turning lights off"))
        try:
            self._kapanma_izleyici.durdur()
        except Exception:
            pass
        try:
            self._kisayollari_durdur()
        except Exception:
            pass
        try:
            self._ayar_kaydet()
        except Exception:
            pass
        try:
            self.root.withdraw()
        except Exception:
            pass
        try:
            if self._tepsi is not None:
                self._tepsi.stop()
        except Exception:
            pass
        self._tepsi = None

        def is_yap() -> None:
            try:
                if self.ambiyans_aktif or ambiyans_calisiyor()[0]:
                    ambiyans_durdur()
                    time.sleep(0.45)
                self.ble.devral()
                self.ble.kapat_ve_dur(6.0)
                try:
                    self.kasa.durdur(kapat=True, bekle=2.5)
                except Exception:
                    pass
                try:
                    self.cevre.durdur(kapat=True, bekle=2.5)
                except Exception:
                    pass
            except Exception:
                pass
            finally:
                self._cikis_bitti = True

        threading.Thread(target=is_yap, daemon=True, name="glowdeck-cikis").start()


# --- yardımcı arayüz parçaları ----------------------------------------------

def _gradyan_ciz(canvas: tk.Canvas, renkler: list[str]) -> None:
    """Tema kartındaki LED şeridi: ince ışık çubuğu + yumuşak hâle."""
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w <= 1:
        w = int(canvas["width"]) if str(canvas["width"]).isdigit() else S(200)
    if h <= 1:
        h = S(34)
    canvas.delete("all")
    duraklar = [rgb_hex(r) for r in renkler]
    zemin = rgb_hex(CARD2)
    cy = h / 2.0
    kal = max(4.0, h * 0.22)

    def renk_bul(p: float):
        konum = max(0.0, min(1.0, p)) * (len(duraklar) - 1)
        j = min(len(duraklar) - 2, int(konum))
        return _karistir(duraklar[j], duraklar[j + 1], konum - j)

    for x in range(w):
        col = renk_bul(x / max(1, w - 1))
        canvas.create_line(x, cy - kal / 2.0, x, cy + kal / 2.0, fill=hex_rgb(col), width=1)
        for mesafe, oran in ((kal / 2.0 + 2, 0.40), (kal / 2.0 + 5, 0.20), (kal / 2.0 + 8, 0.08)):
            soluk = hex_rgb(_karistir(zemin, col, oran))
            canvas.create_line(x, cy - kal / 2.0 - mesafe + 1, x, cy - kal / 2.0 - mesafe + 3,
                               fill=soluk, width=1)
            canvas.create_line(x, cy + kal / 2.0 + mesafe - 3, x, cy + kal / 2.0 + mesafe - 1,
                               fill=soluk, width=1)


class _Ipucu:
    """Basit araç ipucu (tooltip)."""

    def __init__(self, widget: tk.Widget, metin: str):
        self.widget = widget
        self.metin = metin
        self.pencere: tk.Toplevel | None = None
        widget.bind("<Enter>", self._goster, add="+")
        widget.bind("<Leave>", self._gizle, add="+")
        widget.bind("<Button-1>", self._gizle, add="+")

    def _goster(self, _olay=None) -> None:
        if self.pencere is not None:
            return
        try:
            x = self.widget.winfo_rootx() + S(8)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + S(6)
            p = tk.Toplevel(self.widget)
            p.wm_overrideredirect(True)
            p.wm_geometry(f"+{x}+{y}")
            p.configure(bg=BORDER_HOVER)
            tk.Label(p, text=self.metin, bg=CARD2, fg=FG, font=f_g(8),
                     padx=S(9), pady=S(5), justify="left").pack(padx=1, pady=1)
            self.pencere = p
        except Exception:
            self.pencere = None

    def _gizle(self, _olay=None) -> None:
        if self.pencere is not None:
            try:
                self.pencere.destroy()
            except Exception:
                pass
            self.pencere = None


def _girdi(ebeveyn, genislik: int, degisken=None) -> tk.Entry:
    """Koyu temaya uygun tek satırlık giriş kutusu."""
    return tk.Entry(ebeveyn, width=genislik, textvariable=degisken, bg=CARD2, fg=FG,
                    insertbackground=FG, relief="flat", highlightthickness=1,
                    highlightbackground=BORDER, highlightcolor=ACCENT, font=f_m(10))


def _onay(ebeveyn, metin: str, degisken) -> tk.Checkbutton:
    """Koyu temaya uygun onay kutusu."""
    return tk.Checkbutton(ebeveyn, text=metin, variable=degisken, bg=CARD, fg=FG,
                          activebackground=CARD, activeforeground=FG, selectcolor=CARD2,
                          highlightthickness=0, bd=0, anchor="w", font=f_g(10))


def _pencere_ortala(win: tk.Toplevel, ebeveyn: tk.Misc) -> None:
    """Küçük iletişim penceresini ana pencerenin ortasına yerleştirir."""
    try:
        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()
        x = ebeveyn.winfo_rootx() + (ebeveyn.winfo_width() - w) // 2
        y = ebeveyn.winfo_rooty() + (ebeveyn.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
    except Exception:
        pass


def _ipucu_ekle(widget: tk.Widget, metin: str) -> None:
    widget._ipucu = _Ipucu(widget, metin)  # type: ignore[attr-defined]


def _ikon_uret():
    """Yeni nesil simge: koyu yuvarlak kare içinde ışıyan renkli LED çubuğu."""
    from PIL import Image, ImageDraw, ImageFilter

    b = 256
    maske = Image.new("L", (b, b), 0)
    ImageDraw.Draw(maske).rounded_rectangle((4, 4, b - 5, b - 5), radius=62, fill=255)

    # dikey gradyan zemin (koyu çivit → gece siyahı)
    zemin = Image.new("RGBA", (b, b))
    zp = zemin.load()
    for y in range(b):
        t = y / (b - 1)
        c = tuple(int(a + (bb - a) * t) for a, bb in zip((30, 30, 72), (9, 11, 22))) + (255,)
        for x in range(b):
            zp[x, y] = c

    # yatay gradyanlı ışık çubuğu (amber → pembe → menekşe → cyan), yuvarlak uçlu
    duraklar = [(255, 180, 84), (255, 92, 168), (124, 108, 255), (34, 211, 238)]
    bar_maske = Image.new("L", (b, b), 0)
    ImageDraw.Draw(bar_maske).rounded_rectangle((42, 104, b - 43, b - 105), radius=20, fill=255)
    grad = Image.new("RGBA", (b, b))
    gp = grad.load()
    for x in range(b):
        p = x / (b - 1) * (len(duraklar) - 1)
        j = min(len(duraklar) - 2, int(p))
        c = tuple(int(a + (bb - a) * (p - j)) for a, bb in zip(duraklar[j], duraklar[j + 1])) + (255,)
        for y in range(b):
            gp[x, y] = c
    parlak_cubuk = Image.new("RGBA", (b, b), (0, 0, 0, 0))
    parlak_cubuk.paste(grad, (0, 0), bar_maske)
    hale = parlak_cubuk.filter(ImageFilter.GaussianBlur(16))

    tuval = Image.alpha_composite(zemin, hale)
    tuval = Image.alpha_composite(tuval, parlak_cubuk)
    # iç kenar çizgisi
    ImageDraw.Draw(tuval).rounded_rectangle((5, 5, b - 6, b - 6), radius=61,
                                             outline=(98, 94, 190, 255), width=3)
    sonuc = Image.new("RGBA", (b, b), (0, 0, 0, 0))
    sonuc.paste(tuval, (0, 0), maske)
    return sonuc


def _ikon_hazirla() -> None:
    if IKON_DOSYA.exists():
        return
    try:
        img = _ikon_uret()
        img.save(IKON_DOSYA, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64),
                                    (128, 128), (256, 256)])
    except Exception:
        pass


def _olay_olustur(ad: str):
    """Adlandırılmış otomatik sıfırlanan Win32 olayı (örnekler arası sinyal)."""
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateEventW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_bool,
                                     ctypes.c_wchar_p]
        k32.CreateEventW.restype = ctypes.c_void_p
        return k32.CreateEventW(None, False, False, ad) or None
    except Exception:
        return None


def _olay_imzali(tutamac) -> bool:
    try:
        k32 = ctypes.windll.kernel32
        k32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        return k32.WaitForSingleObject(ctypes.c_void_p(tutamac), 0) == 0
    except Exception:
        return False


def _olay_sinyali(ad: str, bekleme: float = 1.5) -> bool:
    """Çalışan örneğe sinyal gönderir (pencereyi göster / çık)."""
    try:
        k32 = ctypes.windll.kernel32
        k32.OpenEventW.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_wchar_p]
        k32.OpenEventW.restype = ctypes.c_void_p
        k32.SetEvent.argtypes = [ctypes.c_void_p]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        son = time.time() + bekleme
        while True:
            h = k32.OpenEventW(0x0002, False, ad)  # EVENT_MODIFY_STATE
            if h:
                k32.SetEvent(h)
                k32.CloseHandle(h)
                return True
            if time.time() >= son:
                return False
            time.sleep(0.1)
    except Exception:
        return False


def _tek_ornek_mutex():
    """Aynı anda ikinci bir kontrol penceresi açılmasın diye adlandırılmış mutex."""
    try:
        k32 = ctypes.windll.kernel32
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k32.CreateMutexW(None, False, "Local\\GlowDeckTek")
        if not h:
            return None
        if k32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            k32.CloseHandle(h)
            return "var"
        return h
    except Exception:
        return None


def _cihazlari_yazdir() -> None:
    """--cihazlar: OpenRGB cihazlarını ve bilinen HID cihazlarını listeler (tanılama)."""
    try:
        print("GlowDeck — device scan", flush=True)
    except Exception:
        return
    try:
        cihazlar = kasa_mod.openrgb_cihazlari_listele(zaman_asimi=10.0)
    except Exception as e:
        print(f"OpenRGB: {e}", flush=True)
        cihazlar = []
    if cihazlar:
        roller = kasa_mod.rolleri_sec(cihazlar, {})

        def _rol(cid):
            return next((r for r, v in roller.items() if any(x.get("id") == cid for x in v)), "case")

        for d in cihazlar:
            print(f"OpenRGB [{d.get('id')}] {d.get('name')} — {len(d.get('leds', []))} LED "
                  f"— rol: {_rol(d.get('id'))}", flush=True)
    try:
        import peripheral_lights as cevre_mod
        hid = cevre_mod._hid_al()
        liste = hid.enumerate() if hid is not None else []
        for ad, vid, pid in (("AJAZZ AK820 Pro (2.4G)", 0x0C45, 0xFDFD),
                             ("AJAZZ AK820 Pro (kablo)", 0x0C45, 0x8009),
                             ("AJAZZ AK820 Pro (kablo)", 0x0C45, 0x800A),
                             ("Pusat Ghost Pro", 0x3554, 0xF512),
                             ("Pusat Ghost Pro", 0x3554, 0xF511)):
            if any(x.get("vendor_id") == vid and x.get("product_id") == pid for x in liste):
                print(f"HID: {ad} — {vid:04X}:{pid:04X}", flush=True)
    except Exception as e:
        print(f"HID: {e}", flush=True)


def main() -> None:
    global OLCEK, _DPI_OLCEK
    # dil: --dil/--lang > language.txt (kurulum) > Windows arayüz dili
    diller.baslat(ROOT, sys.argv[1:])
    if "--cihazlar" in sys.argv[1:] or "--devices" in sys.argv[1:]:
        _cihazlari_yazdir()
        return
    # Çalışan kontrol penceresine "tamamen çık" sinyali (LED söndürülür)
    if "--cikis" in sys.argv[1:]:
        _olay_sinyali(CIKIS_OLAYI)
        return
    # Paketlenmiş tek exe, arka plan ambiyansı için kendini bu bayrakla çalıştırır
    if "--ambiyans" in sys.argv[1:]:
        import ambience as ambiyans
        sys.argv = [sys.argv[0]] + [a for a in sys.argv[1:] if a != "--ambiyans"]
        try:
            ambiyans.main()
        except SystemExit:
            pass
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    if os.environ.get("GLOWDECK_BLE_TRACE"):
        try:
            import strip as _strip
            _strip.izleme_baslat(ROOT / "ble-writes.log")
        except Exception:
            pass
    gizli = any(a in sys.argv[1:] for a in ("--gizli", "--hidden", "--tray", "--minimized"))
    _mutex = _tek_ornek_mutex()
    if _mutex == "var":
        if gizli:
            return  # otomatik (tepsi) başlatma: uygulama zaten açık, pencereyi öne getirme
        # Uygulama zaten açık (tepside olabilir): penceresini öne getir ve çık
        if _olay_sinyali(GOSTER_OLAYI):
            return
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                T("GlowDeck zaten açık. Tepsi simgesinden açabilirsin.",
                  "GlowDeck is already running. You can open it from the tray icon."),
                T("GlowDeck", "GlowDeck"), 0x40)
        except Exception:
            pass
        return
    kok = tk.Tk()
    try:
        OLCEK = max(1.0, min(3.0, kok.winfo_fpixels("1i") / 96.0))
    except Exception:
        OLCEK = 1.0
    _DPI_OLCEK = OLCEK
    KontrolUygulamasi(kok, gizli=gizli)
    kok.mainloop()


if __name__ == "__main__":
    main()
