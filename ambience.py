"""Ekrana / sese göre GlowDeck ambiyans (BLE LED şerit).

Ekranı yakalar (ya da müzik modunda PC sesini dinler), rengi hesaplar ve şeride
HSV olarak yollar.

Modlar: window (varsayılan), game, movie, music, dune, average, dominant, edge.
Çalıştırma: .venv\\Scripts\\python.exe ambience.py [--mod ...]
Durdurma: tepsi simgesi -> Çıkış, ya da stop.bat (arka planda).
"""
from __future__ import annotations

import argparse
import asyncio
import colorsys
import ctypes
import json
import math
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

import mss
from PIL import Image

from strip import Strip
from languages import T, baslat as _dil_baslat
from settings_schema import ESKI_MODLAR, ayar_duzelt, mod_duzelt

# PyInstaller ile paketlendiğinde dosyalar exe'nin yanında tutulur
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
AYAR_DOSYA = ROOT / "settings.json"
PID_DOSYA = ROOT / "ambience.pid"
HATA_DOSYA = ROOT / "ambience.log"
RENK_UDP_PORT = 47650  # canlı renk yayını (127.0.0.1) — GlowDeck kasa/klavye/fare takibi

_renk_soket = None


def renk_yayinla_rgb(rgb: tuple[int, int, int]) -> None:
    """Canlı rengi 127.0.0.1:RENK_UDP_PORT adresine UDP ile bildirir."""
    global _renk_soket
    try:
        if _renk_soket is None:
            _renk_soket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        r, g, b = (max(0, min(255, int(c))) for c in rgb)
        _renk_soket.sendto(bytes((r, g, b)), ("127.0.0.1", RENK_UDP_PORT))
    except Exception:
        pass


def renk_yayinla(hue: float, sat: float, par: float) -> None:
    """(hue 0-360, sat 0-1000, parlaklik %) → RGB'ye çevirip yayınlar."""
    if par <= 0:
        renk_yayinla_rgb((0, 0, 0))
        return
    r, g, b = colorsys.hsv_to_rgb((hue % 360) / 360.0,
                                  max(0.0, min(1000.0, sat)) / 1000.0,
                                  max(0.0, min(100.0, par)) / 100.0)
    renk_yayinla_rgb((round(r * 255), round(g * 255), round(b * 255)))

MODLAR = ("window", "game", "movie", "music", "dune", "average", "dominant", "edge")

VARSAYILAN = {
    "mac": "",                # boşsa GATT--DEMO adlı şerit taranır; ör. "E4:98:BB:CC:FE:28"
    "mode": "window",         # window | game | movie | music | dune | average | dominant | edge
    "monitor": 1,             # 1 = ana ekran, 2 = ikinci ekran, 0 = tüm ekranlar
    "fps": 60,
    "fps_game": 60,           # oyun modu için fps (1-60)
    "brightness": 100,        # cihaz parlaklık tavanı (0-100, tüm modlar)
    "full_brightness": True,  # True: her zaman tavan parlaklık (kısılma yok); False: sahne/parlaklık oranına göre
    "saturation": 1.6,        # renk canlılığı çarpanı
    "smoothing": 0.45,        # 0..1; küçük = daha yumuşak geçiş
    "min_brightness": 4,      # en düşük parlaklık (%)
    "threshold": 4,           # bu kadar değişimden küçükse BLE yazılmaz (0-255)
    "turn_off_on_exit": False,
    "reconnect_seconds": 3,
    "autostart_mode": "window",  # arka planda otomatik başlarken kullanılacak mod
    "turn_off_on_lock": True,    # ekran kilitlenince şeridi kapat, açılınca geri aç
    "music_source": "loopback",  # loopback = PC'nin çalan sesi, input = mikrofon
    "music_input": "",        # girdi modunda aygıt adı parçası ("" = varsayılan mikrofon)
}

# Mod profilleri: CLI/ayar ile verilenlerin üzerine yazılır (parlaklık tavanı hariç)
OYUN_PROFIL = {
    "saturation": 1.8,
    "smoothing": 0.8,
    "threshold": 2,
    "min_brightness": 5,
}
FILM_PROFIL = {
    "saturation": 1.6,
    "smoothing": 0.25,
    "threshold": 2,
    "min_brightness": 6,
}
MUZIK_PROFIL = {
    "saturation": 1.8,
    "smoothing": 0.55,
    "threshold": 2,
    "min_brightness": 2,
}
DUNE_PROFIL = {
    "saturation": 1.35,
    "smoothing": 0.22,
    "threshold": 2,
    "min_brightness": 22,       # gece fazında bile sönük kor parıltısı kalsın
    "full_brightness": False,   # parlaklık paletin değerine göre nefes alır (22–100%)
}

# Tepsi (tray.py) ile ana döngü arasında paylaşılan kontrol bloğu
KONTROL: dict = {
    "duraklat": False,      # tepsi: ışıkları geçici kapat
    "cikis": False,         # tepsi: uygulamadan çık
    "ayar_yenile": False,   # tepsi/ayar penceresi: settings.json değişti, yeniden yükle
    "durum": {},            # ana döngü tarafından doldurulur (tepsi menüsünde gösterilir)
}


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


def log_yaz(mesaj: str) -> None:
    """Konsol yoksa (pythonw) ambience.log'a yaz; varsa ekrana da bas."""
    satir = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {mesaj}"
    if sys.stdout is not None:
        try:
            print(mesaj)
        except Exception:
            pass
    try:
        _log_dondur(HATA_DOSYA)
        with open(HATA_DOSYA, "a", encoding="utf-8") as f:
            f.write(satir + "\n")
    except Exception:
        pass


# --- tek örnek (aynı anda tek süreç) -------------------------------------

STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _pid_yasiyor(pid: int) -> bool:
    try:
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            if not k32.GetExitCodeProcess(h, ctypes.byref(code)):
                return False
            return code.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    except Exception:
        return False


def tek_ornerk_kontrol() -> bool:
    """Çalışan eski kopyayı kapatıp yerine geçer; kapatılamazsa False."""
    if PID_DOSYA.exists():
        try:
            eski = int(PID_DOSYA.read_text(encoding="utf-8").strip())
        except Exception:
            eski = 0
        if eski and eski != os.getpid() and _pid_yasiyor(eski):
            # yeni başlatılan kopya (yeni mod vb.) eskisinin yerine geçer
            try:
                os.kill(eski, signal.SIGTERM)  # Windows'ta TerminateProcess
            except Exception:
                pass
            for _ in range(20):
                if not _pid_yasiyor(eski):
                    break
                time.sleep(0.1)
            if _pid_yasiyor(eski):
                return False
    try:
        PID_DOSYA.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass
    return True


def pid_temizle() -> None:
    try:
        if PID_DOSYA.exists() and PID_DOSYA.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_DOSYA.unlink()
    except Exception:
        pass


# --- ayarlar --------------------------------------------------------------

def ayar_yukle() -> dict:
    ayar = dict(VARSAYILAN)
    if AYAR_DOSYA.exists():
        try:
            ham = json.loads(AYAR_DOSYA.read_text(encoding="utf-8"))
            duzeltilmis = ayar_duzelt(ham, VARSAYILAN)
            ayar.update(duzeltilmis)
            if isinstance(ham, dict) and duzeltilmis != ham:
                # Eski Türkçe anahtar/mod adları İngilizce karşılıklarına taşındı; dosyayı güncelle.
                AYAR_DOSYA.write_text(json.dumps(ayar, indent=4, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            log_yaz(f"settings.json okunamadi, varsayilanlar kullaniliyor: {e}")
    else:
        AYAR_DOSYA.write_text(json.dumps(ayar, indent=4, ensure_ascii=False), encoding="utf-8")
    return ayar


def etkin_ayar(a: dict) -> dict:
    """Seçili moda göre profil değerlerini uygulanmış ayar kopyası."""
    e = ayar_duzelt(a)
    m = e.get("mode") or "window"
    if m not in MODLAR:
        m = "window"
    e["mode"] = m
    if m == "game":
        e.update(OYUN_PROFIL)
        e["fps"] = int(e.get("fps_game", e.get("fps", 60)))
    elif m == "movie":
        e.update(FILM_PROFIL)
    elif m == "music":
        e.update(MUZIK_PROFIL)
    elif m == "dune":
        e.update(DUNE_PROFIL)
    e["fps"] = max(1, min(60, int(e["fps"])))
    return e


def _calisma_ayarlari(e: dict) -> dict:
    fps = max(1, min(60, int(e["fps"])))
    return {
        "mod": e["mode"],
        "fps": fps,
        "periyot": 1.0 / fps,
        "alpha": max(0.05, min(1.0, float(e["smoothing"]))),
        "esik": float(e["threshold"]),
        "doygunluk": float(e["saturation"]),
        "min_par": max(1, int(e["min_brightness"])),
        "tam_par": bool(e.get("full_brightness", True)),
        "tavan": max(1, min(100, int(e["brightness"]))),
        "kilitte_kapat": bool(e.get("turn_off_on_lock", True)),
        "pencere_takip": e["mode"] in ("window", "game"),
        "oyun": e["mode"] == "game",
        "film": e["mode"] == "movie",
        "muzik": e["mode"] == "music",
        "yeniden_sn": float(e.get("reconnect_seconds", 3)),
        "monitor": int(e.get("monitor", 1) or 0),
        "muzik_kaynak": str(e.get("music_source", "loopback") or "loopback"),
        "muzik_girdi": str(e.get("music_input", "") or ""),
    }


# --- renk hesabı ----------------------------------------------------------

def _ortalama(pix: bytes, start: int = 0, end: int | None = None) -> tuple[int, int, int]:
    if end is None:
        end = len(pix)
    sr = sg = sb = 0
    for i in range(start, end, 3):
        sr += pix[i]; sg += pix[i + 1]; sb += pix[i + 2]
    n = max(1, (end - start) // 3)
    return sr // n, sg // n, sb // n


def _baskin_renk(pix: bytes) -> tuple[int, int, int] | None:
    """4-bit kuantalama: en çok alan kaplayan canlı rengi seçer; yoksa None."""
    sayac: dict[int, int] = {}
    for i in range(0, len(pix), 3):
        r, g, b = pix[i], pix[i + 1], pix[i + 2]
        mx, mn = max(r, g, b), min(r, g, b)
        if mx < 25 or (mx - mn) < 18:
            continue  # koyu ya da gri pikselleri atla
        key = ((r >> 4) << 8) | ((g >> 4) << 4) | (b >> 4)
        sayac[key] = sayac.get(key, 0) + 1
    if not sayac:
        return None
    key = max(sayac, key=sayac.get)
    return ((key >> 8) & 15) * 16 + 8, ((key >> 4) & 15) * 16 + 8, (key & 15) * 16 + 8


def _kenar_renk(pix: bytes, w: int, h: int, oran: float = 0.18,
                koyu_gri_atla: bool = False) -> tuple[int, int, int] | None:
    """Dış çerçevenin ortalaması; koyu_gri_atla=True ise siyah bar/gri sayılmaz."""
    bw, bh = max(1, int(w * oran)), max(1, int(h * oran))
    tr = tg = tb = cnt = 0
    for y in range(h):
        ic = bh <= y < h - bh
        for x in range(w):
            if ic and bw <= x < w - bw:
                continue
            i = (y * w + x) * 3
            r, g, b = pix[i], pix[i + 1], pix[i + 2]
            if koyu_gri_atla:
                mx, mn = max(r, g, b), min(r, g, b)
                if mx < 20 or (mx - mn) < 14:
                    continue
            tr += r; tg += g; tb += b; cnt += 1
    if cnt == 0:
        return None
    return tr // cnt, tg // cnt, tb // cnt


# --- Dune ambiyansı (Arrakis kum paleti, Dune temasıyla aynı sıcak dil) ------
#
# Dune teması gibi YALNIZCA sıcak tonlar (hue ~10-42°): gece çölü koyu kor →
# kızıl kum → baharat kehribarı → gerçek amber → altın kum → gün batımı kızılı.
# Palet daireseldir (son durak = ilk durak) ve beyaza kaçmaz: en açık durak
# (255,197,60) altın kumdur (doygunluk >= 0.76). Mavi/lacivert yoktur; böylece
# şeritte mor/pembe/beyaz ara renkler oluşmaz.
DUNE_DONGU = 64.0  # tam tur (sn) — Dune teması 56 sn, ambiyans biraz daha yavaş

DUNE_PALET = [
    (0.00, (34, 11, 6)),      # gece çölü — koyu kor (hue ~11°)
    (0.10, (74, 22, 9)),      # şafak öncesi koyu kızıl
    (0.22, (120, 34, 12)),    # kızıl kum
    (0.34, (166, 48, 14)),    # kızıl kum (sıcak)
    (0.46, (206, 74, 16)),    # baharat kehribarı (hue ~18°)
    (0.57, (238, 116, 12)),   # yanık kehribar / bakır (hue ~28°)
    (0.67, (255, 150, 8)),    # koyu amber (hue ~35°)
    (0.76, (255, 176, 0)),    # gerçek amber #FFB000 (hue ~41.4°, en iyi amber)
    (0.83, (255, 197, 60)),   # altın kum (tepe; beyaz değil, doygunluk 0.76)
    (0.90, (226, 124, 40)),   # ikindi bakırı / gün batımı
    (0.96, (130, 36, 12)),    # gün batımı kızılı
    (1.00, (34, 11, 6)),      # başa dönüş (gece çölü)
]


def _dune_palet(p: float) -> tuple[int, int, int]:
    """Dairesel Dune paletinde p (0..1) konumunun rengi."""
    p = p % 1.0
    for (p0, c0), (p1, c1) in zip(DUNE_PALET, DUNE_PALET[1:]):
        if p <= p1:
            k = 0.0 if p1 <= p0 else (p - p0) / (p1 - p0)
            return (int(round(c0[0] + (c1[0] - c0[0]) * k)),
                    int(round(c0[1] + (c1[1] - c0[1]) * k)),
                    int(round(c0[2] + (c1[2] - c0[2]) * k)))
    return DUNE_PALET[-1][1]


def dune_renk(pix: bytes, w: int, h: int, t: float = 0.0) -> tuple[int, int, int]:
    """Dune temasının sıcak paletini yavaş bir döngüyle (64 sn) gezdirir;
    ekranın ortalama parlaklığı/sıcaklığı fazı hafifçe kaydırır:

    - parlak ekran  → amber / altın kuma yakın kalır,
    - karanlık ekran → koyu kor / kızıl kuma iner,
    - sıcak ekran    → baharat kehribarına hafif itki.

    Palet daireseldir; sıçrama olmaz. Parlaklık DUNE_PROFIL'deki
    `full_brightness=False` sayesinde renk değeriyle birlikte nefes alır.
    """
    r, g, b = _ortalama(pix)
    lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    sicak = max(0.0, (r - b) / 255.0)  # 0 = nötr/soğuk, 1 = doygun sıcak
    taban = (t / DUNE_DONGU + 0.58) % 1.0  # açılış: yanık kehribar / koyu amber
    kayma = (lum - 0.5) * 0.36 + max(0.0, sicak - 0.35) * 0.08
    return _dune_palet(taban + kayma)


def renk_hesapla(pix: bytes, w: int, h: int, mod: str,
                 t: float | None = None) -> tuple[int, int, int]:
    """pix: RGB bytes (w*h*3). t: dune modu animasyon zamanı (sn)."""
    mod = ESKI_MODLAR.get(str(mod or "").strip().lower(), str(mod or "").strip().lower())
    if mod == "dune":
        return dune_renk(pix, w, h, time.perf_counter() if t is None else t)

    if mod in ("dominant", "game", "window"):
        # alan baskınlığı: en çok piksel kaplayan canlı renk
        # (oyun/pencere modunda görüntü ön plan penceresiyle sınırlıdır)
        d = _baskin_renk(pix)
        return d if d is not None else _ortalama(pix)

    if mod == "edge":
        e = _kenar_renk(pix, w, h)
        return e if e is not None else _ortalama(pix)

    if mod == "movie":
        # film: kenar (siyah barlar/gri atlanır) + baskın renk harmanı
        dom = _baskin_renk(pix)
        ken = _kenar_renk(pix, w, h, koyu_gri_atla=True)
        if ken is None and dom is None:
            return 0, 0, 0
        if ken is None:
            return dom  # type: ignore[return-value]
        if dom is None:
            return ken
        return (int(0.55 * ken[0] + 0.45 * dom[0]),
                int(0.55 * ken[1] + 0.45 * dom[1]),
                int(0.55 * ken[2] + 0.45 * dom[2]))

    return _ortalama(pix)


def rgb_to_frame(r: int, g: int, b: int, doygunluk: float, min_par: int,
                 tam_parlaklik: bool = False, tavan_par: int = 100) -> tuple[int, int, int]:
    """(r,g,b) -> (hue 0-359, sat 0-1000, brightness %)."""
    h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    s = min(1.0, s * doygunluk)
    if s < 0.04:
        s = 0.0
    tavan = max(1, min(100, int(tavan_par)))
    if tam_parlaklik:
        # her zaman tavan parlaklık; ekran karayken bile kısılmaz
        par = max(min_par, tavan)
    else:
        par = max(min_par, min(tavan, int(round(v * tavan))))
    return int(round(h * 360)) % 360, int(round(s * 1000)), par


def _frame_color(hue: int, sat: int) -> bytes:
    return bytes([0xBC, 0x04, 0x06, hue >> 8, hue & 0xFF, sat >> 8, sat & 0xFF, 0, 0, 0x55])


def _frame_bright_val(val: int) -> bytes:
    val = max(1, min(1000, int(val)))
    return bytes([0xBC, 0x05, 0x06, val >> 8, val & 0xFF, 0, 0, 0, 0, 0x55])


def _frame_bright(par: int) -> bytes:
    """par: yüzde 1-100 -> cihaz 0-1000 ölçeği (tam = 1000 = 0x03E8)."""
    return _frame_bright_val(int(round(par * 10)))


def _kapatma_cercevesi() -> bytes:
    """Görünürde kapalı: parlaklık 1/1000 (%0,1). Cihazın 'power off' komutu
    sonrasında 'power on' ile geri açılmadığı için güç komutu hiç kullanılmaz."""
    return _frame_bright_val(1)


def _fark(h1: int, s1: int, p1: int, h2: int, s2: int, p2: int) -> float:
    dh = abs(h1 - h2)
    dh = min(dh, 360 - dh)
    return max(dh * 0.8, abs(s1 - s2) / 12.0, abs(p1 - p2) * 2.0)


# --- ekran yakalama -------------------------------------------------------

class _MssYakalayici:
    """GDI (mss) yedek yakalayici: ~25-35 ms/kare, ~30 fps tavan."""

    def __init__(self, monitor: dict):
        self.sct = mss.MSS()
        self.monitor = monitor
        self.bilgi = f"{monitor['width']}x{monitor['height']} (mss/GDI)"

    def al(self, region=None):
        if region is None:
            hedef = self.monitor
        else:
            l, t, r, b = region
            hedef = {"left": self.monitor["left"] + l, "top": self.monitor["top"] + t,
                     "width": r - l, "height": b - t}
        raw = self.sct.grab(hedef)
        return Image.frombytes("RGB", raw.size, raw.rgb).resize((64, 36), Image.BOX).tobytes()

    def kapat(self) -> None:
        self.sct.close()


class _DxgiYakalayici:
    """GPU yakalama (DXGI Desktop Duplication): ~4-5 ms/kare (OpenCV ile)."""

    def __init__(self, monitor_idx: int, monitor: dict):
        import bettercam
        import cv2

        self.cv2 = cv2
        self.monitor = monitor
        out_idx = max(0, monitor_idx - 1)  # 1 = ana ekran -> output 0
        cam = bettercam.create(output_idx=out_idx, output_color="BGRA")
        if cam is None:
            raise RuntimeError("DXGI cikti bulunamadi")
        self.cam = cam
        self.son = None
        self.son_bolge = None
        self.bilgi = f"{cam.width}x{cam.height} (DXGI/bettercam)"

    def al(self, region=None):
        if region != self.son_bolge:
            # pencere/bölge değişti: eski bölgenin rengini gösterme
            self.son = None
            self.son_bolge = region
        fr = self.cam.grab(region=region) if region else self.cam.grab()
        if fr is None:
            return self.son
        small = self.cv2.resize(fr, (64, 36), interpolation=self.cv2.INTER_AREA)
        rgb = small[:, :, [2, 1, 0]]  # BGRA -> RGB
        self.son = rgb.tobytes()
        return self.son

    def kapat(self) -> None:
        try:
            self.cam.release()
        except Exception:
            pass


# --- ön plan penceresi ----------------------------------------------------

class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


def onplan_pencere(monitor: dict) -> tuple[tuple[int, int, int, int] | None, str, int]:
    """Ön plandaki pencerenin (yakalayıcıya göre bölgesi, etiketi, hwnd'si).
    Takip edilecek pencere yoksa ((None, 'tam ekran', 0))."""
    try:
        user32 = ctypes.windll.user32
        dwmapi = ctypes.windll.dwmapi
        hwnd = user32.GetForegroundWindow()
        if not hwnd or user32.IsIconic(hwnd):
            return None, "tam ekran", 0
        # masaüstü / görev çubuğu gibi kabuk pencereleri: tam ekran say
        sinif = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, sinif, 256)
        if sinif.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
            return None, "tam ekran", 0
        rc = _RECT()
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9: gölge dahil değil, gerçek pencere sınırı
        if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rc), ctypes.sizeof(rc)) != 0:
            if not user32.GetWindowRect(hwnd, ctypes.byref(rc)):
                return None, "tam ekran", 0
        ml, mt = int(monitor["left"]), int(monitor["top"])
        mw, mh = int(monitor["width"]), int(monitor["height"])
        mr, mb = ml + mw, mt + mh
        l, t = max(int(rc.left), ml), max(int(rc.top), mt)
        r, b = min(int(rc.right), mr), min(int(rc.bottom), mb)
        gw, gh = r - l, b - t
        # çok küçük pencereleri (ipucu, bildirim, minik araç) yok say
        if gw < 320 or gh < 200 or gw * gh < 0.04 * mw * mh:
            return None, "tam ekran", 0
        baslik = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, baslik, 256)
        ad = (baslik.value or sinif.value or "pencere").strip()
        # uygulama adı " - Uygulama" biçiminde sonda olabilir; çok uzunsa kısalt
        if len(ad) > 42:
            ad = ad[:41] + "…"
        return (l - ml, t - mt, r - ml, b - mt), ad, int(hwnd)
    except Exception:
        return None, "tam ekran", 0


def onplan_bolge(monitor: dict) -> tuple[int, int, int, int] | None:
    """Ön plandaki pencerenin yakalayıcıya göre (monitör içi) bölgesi; yoksa None."""
    return onplan_pencere(monitor)[0]


def ekran_kilitli() -> bool:
    """Windows oturumu kilitliyse (Winlogon masaüstü açıksa) True."""
    try:
        user32 = ctypes.windll.user32
        user32.OpenInputDesktop.restype = ctypes.c_void_p
        user32.OpenInputDesktop.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
        user32.CloseDesktop.argtypes = [ctypes.c_void_p]
        user32.GetUserObjectInformationW.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint,
            ctypes.POINTER(ctypes.c_ulong),
        ]
        hdesk = user32.OpenInputDesktop(0, False, 0x0001)  # DESKTOP_READOBJECTS
        if not hdesk:
            return True
        try:
            buf = ctypes.create_unicode_buffer(128)
            gerekli = ctypes.c_ulong(0)
            # UOI_NAME = 2 -> "Default" (normal) | "Winlogon" (kilitli)
            if user32.GetUserObjectInformationW(hdesk, 2, buf, ctypes.sizeof(buf),
                                                ctypes.byref(gerekli)):
                return buf.value.lower() != "default"
            return False
        finally:
            user32.CloseDesktop(hdesk)
    except Exception:
        return False


def yakalayici_olustur(monitor_idx: int):
    with mss.MSS() as s:
        if monitor_idx >= len(s.monitors):
            monitor_idx = 1 if len(s.monitors) > 1 else 0
        monitor = dict(s.monitors[monitor_idx])
    if monitor_idx >= 1:
        try:
            return _DxgiYakalayici(monitor_idx, monitor)
        except Exception as e:
            log_yaz(f"DXGI yakalama kullanilamadi ({e}); mss/GDI'ya geciliyor")
    return _MssYakalayici(monitor)


# --- kapanma (shutdown / uyku) bildirimi -----------------------------------

WM_QUERYENDSESSION = 0x0011
WM_ENDSESSION = 0x0016
WM_POWERBROADCAST = 0x0218
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
PBT_APMSUSPEND = 0x0004
PBT_APMRESUMESUSPEND = 0x0007
PBT_APMRESUMEAUTOMATIC = 0x0012

# Ana döngü ile kapanma izleyicisi arasında paylaşılan uyku durumu
UYKU = {"uykuda": False, "uyandi": False}


class KapanmaIzleyici:
    """Gizli üst düzey pencere: Windows kapanırken/uyurken şeridi söndürür.

    - WM_ENDSESSION (oturum kapanma / bilgisayarı kapatma) -> kapat_cb("kapanma")
    - PBT_APMSUSPEND (uyku)                               -> kapat_cb("uyku")
    - PBT_APMRESUME* (uyanış)                             -> kapat_cb("uyanis")
    """

    def __init__(self, kapat_cb, log):
        self.kapat_cb = kapat_cb
        self._log = log
        self._hwnd = None
        self._wndproc = None
        self._thread = None
        self._kapanma_basladi = False

    def basla(self) -> None:
        self._thread = threading.Thread(target=self._calis, name="glowdeck-kapanma", daemon=True)
        self._thread.start()

    def durdur(self) -> None:
        try:
            if self._hwnd:
                ctypes.windll.user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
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
                    if msg == WM_QUERYENDSESSION:
                        # Kapanma onaylanmadan önce söndür (radyo ve süreç hâlâ ayakta).
                        if not self._kapanma_basladi:
                            self._kapanma_basladi = True
                            self.kapat_cb("kapanma")
                        return 1
                    if msg == WM_ENDSESSION:
                        if wp and not self._kapanma_basladi:
                            self._kapanma_basladi = True
                            self.kapat_cb("kapanma")
                        return 0
                    if msg == WM_POWERBROADCAST:
                        if wp == PBT_APMSUSPEND:
                            self.kapat_cb("uyku")
                            return 1
                        if wp in (PBT_APMRESUMEAUTOMATIC, PBT_APMRESUMESUSPEND):
                            self.kapat_cb("uyanis")
                            return 1
                    if msg == WM_CLOSE:
                        user32.DestroyWindow(hwnd)
                        return 0
                    if msg == WM_DESTROY:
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
            hwnd = user32.CreateWindowExW(0, sinif, "GlowDeckKapanma", 0, 0, 0, 0, 0, None, None, hinst, None)
            if not hwnd:
                self._log("Kapanma izleyici penceresi olusturulamadi")
                return
            self._hwnd = hwnd
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception as e:
            self._log(f"Kapanma izleyici hatasi: {e}")


# --- ana döngü ------------------------------------------------------------

async def calis(ayar: dict) -> None:
    etkin = etkin_ayar(ayar)
    C = _calisma_ayarlari(etkin)
    bw, bh = 64, 36  # küçültme boyutu
    dongu_loop = asyncio.get_running_loop()
    UYKU.update({"uykuda": False, "uyandi": False})

    dev = Strip(ayar.get("mac") or None)
    log_yaz(f"Baglaniyor: {dev.address or 'GATT--DEMO taraniyor'} ...")
    await dev.connect()
    log_yaz(f"Baglandi: {dev.address}")
    await dev.brightness(C["tavan"])

    yak = None
    muzik = None

    def mod_baslat(m: str) -> None:
        nonlocal yak, muzik
        if m == "music":
            from music import MuzikDinleyici
            if muzik is not None:
                muzik.durdur()
                muzik = None
            muzik = MuzikDinleyici(
                kaynak=C["muzik_kaynak"], girdi=C["muzik_girdi"],
                tavan=C["tavan"], min_par=C["min_par"],
                doygunluk=C["doygunluk"], log=log_yaz,
            )
            muzik.basla()
            log_yaz(f"Mod: music  fps={C['fps']}  kaynak={C['muzik_kaynak']}")
        else:
            if muzik is not None:
                muzik.durdur()
                muzik = None
            if yak is None:
                yak = yakalayici_olustur(C["monitor"])
            ek = " (on plan penceresi)" if C["pencere_takip"] else ""
            log_yaz(f"Ekran: {yak.bilgi}  mod={m}{ek}  fps={C['fps']}")

    sm_r = sm_g = sm_b = None
    son_h = son_s = son_p = None
    kilitli = False
    led_kapali = False
    zorla_yaz = False
    takip_hwnd = None       # şu an takip edilen kaynak: pencere hwnd'si, 0 = tam ekran, -1 = müzik
    takip_adi = ""
    son_kilit_kontrol = 0.0
    son_durum_yaz = 0.0
    son_baglanti_kontrol = 0.0
    kopuk_loglandi = False
    son_kopuk_log = 0.0
    sure = float(ayar.get("_sure") or 0)
    hizli = bool(ayar.get("_istatistik"))
    kare = 0
    dongu = 0

    async def isiklari_ac() -> None:
        """Şeridi açar ve son bilinen rengi hemen geri yazar (cihaz kapanınca rengi unutur)."""
        await dev.brightness(C["tavan"])
        if son_h is not None and son_s is not None:
            await dev._write(_frame_color(son_h, son_s))
            if son_p is not None:
                await dev._write(_frame_bright(son_p))

    def kapanma_bildirimi(olay: str) -> None:
        """Kapanma izleyicisinden (ayrı iş parçacığı) çağrılır: 'kapanma' | 'uyku' | 'uyanis'."""
        if olay == "uyanis":
            UYKU["uyandi"] = True
            return
        UYKU["uykuda"] = True
        try:
            if dev.connected:
                # ana asyncio döngüsünde güç komutunu çalıştırıp bekle (wndproc'u ≤0.45 sn tut)
                fut = asyncio.run_coroutine_threadsafe(dev._write(_kapatma_cercevesi()), dongu_loop)
                fut.result(timeout=0.45)
            renk_yayinla_rgb((0, 0, 0))
            if olay == "uyku":
                log_yaz("Uyku oncesi isiklar kapatildi")
            else:
                log_yaz("Kapanma sinyali: isiklar kapatildi")
                KONTROL["cikis"] = True
        except Exception as e:
            log_yaz(f"Kapanma/uyku kapatma hatasi: {e}")
            if olay == "kapanma":
                KONTROL["cikis"] = True

    izleyici = None

    try:
        mod_baslat(C["mod"])
        izleyici = KapanmaIzleyici(kapanma_bildirimi, log_yaz)
        izleyici.basla()
        baslangic = time.perf_counter()
        onceki_t0 = baslangic

        while True:
            t0 = time.perf_counter()
            if (dongu > 0 and t0 - onceki_t0 > 5.0) or UYKU["uyandi"]:
                # sistem uykuya dalmış / uyku bildirimi gelmiş: bağlantı ve renk tazelenmeli
                UYKU["uykuda"] = False
                UYKU["uyandi"] = False
                log_yaz("Uykudan donuldu: baglanti ve renk yenileniyor")
                zorla_yaz = True
                try:
                    if not dev.connected:
                        await dev.connect()
                    if not led_kapali:
                        await isiklari_ac()
                except Exception as e:
                    log_yaz(f"Uyanis yenileme hatasi: {e}")
            onceki_t0 = t0
            dongu += 1
            if sure and t0 - baslangic >= sure:
                break

            # --- tepsi istekleri / ayar yenileme
            if KONTROL.get("cikis"):
                break
            if KONTROL.get("ayar_yenile"):
                KONTROL["ayar_yenile"] = False
                try:
                    eski_mod = C["mod"]
                    yeni = ayar_yukle()
                    etkin = etkin_ayar(yeni)
                    C = _calisma_ayarlari(etkin)
                    if C["mod"] != eski_mod:
                        sm_r = sm_g = sm_b = None
                        zorla_yaz = True
                        mod_baslat(C["mod"])
                    elif C["muzik"]:
                        mod_baslat("music")  # tavan/doygunluk değişmiş olabilir
                    if not led_kapali:
                        zorla_yaz = True
                        if C["tam_par"]:
                            await dev.brightness(C["tavan"])
                    log_yaz(f"Ayarlar yenilendi: mod={C['mod']} fps={C['fps']} parlaklik={C['tavan']}")
                except Exception as e:
                    log_yaz(f"Ayar yenileme hatasi: {e}")

            duraklat = bool(KONTROL.get("duraklat"))

            # --- ekran kilidi (0.35 sn'de bir)
            if t0 - son_kilit_kontrol >= 0.35:
                son_kilit_kontrol = t0
                yeni_kilit = ekran_kilitli()
                if yeni_kilit != kilitli:
                    kilitli = yeni_kilit
                    log_yaz("Ekran kilitlendi" if kilitli else "Ekran acildi")

            # --- ışıklar açık mı kapalı mı
            kapali_olmali = duraklat or (kilitli and C["kilitte_kapat"])
            if kapali_olmali != led_kapali:
                led_kapali = kapali_olmali
                try:
                    if led_kapali:
                        await dev._write(_kapatma_cercevesi())
                        renk_yayinla_rgb((0, 0, 0))
                        log_yaz("Isiklar kapatildi (" + ("duraklatildi" if duraklat else "ekran kilitli") + ")")
                    else:
                        # son bilinen rengi hemen geri yaz (siyah ekranda bile açık kalsın)
                        zorla_yaz = True
                        await isiklari_ac()
                        log_yaz("Isiklar acildi")
                except Exception as e:
                    log_yaz(f"Isik acma/kapama hatasi: {e}")

            if t0 - son_durum_yaz >= 0.5:
                son_durum_yaz = t0
                KONTROL["durum"] = {
                    "mode": C["mod"], "fps": C["fps"], "kilitli": kilitli,
                    "duraklat": duraklat, "kapali": led_kapali, "bagli": dev.connected,
                    "takip": takip_adi,
                }

            if t0 - son_baglanti_kontrol >= 1.5:
                son_baglanti_kontrol = t0
                if not dev.connected:
                    if not kopuk_loglandi:
                        kopuk_loglandi = True
                        log_yaz("Baglanti koptu, yeniden baglaniyor...")
                    try:
                        await dev.connect()
                        kopuk_loglandi = False
                        log_yaz("Yeniden baglandi")
                        if not led_kapali and not UYKU["uykuda"]:
                            zorla_yaz = True
                            await isiklari_ac()
                    except Exception as e:
                        if t0 - son_kopuk_log >= 10.0:
                            son_kopuk_log = t0
                            log_yaz(f"Yeniden baglanilamadi: {e}")

            if led_kapali or UYKU["uykuda"]:
                await asyncio.sleep(0.05)
                continue

            try:
                hue = sat = par = None
                if C["muzik"]:
                    if takip_hwnd != -1:
                        takip_hwnd, takip_adi = -1, "müzik (ses)"
                        log_yaz("Takip: müzik (ses)")
                    hedef = muzik.oku() if muzik is not None else None
                    if hedef is None:
                        await asyncio.sleep(0.005)
                        continue
                    hue, sat, par = hedef
                else:
                    if C["pencere_takip"]:
                        region, yeni_adi, yeni_hwnd = onplan_pencere(yak.monitor)
                    else:
                        region, yeni_adi, yeni_hwnd = None, "tam ekran", 0
                    takip_adi = yeni_adi
                    if yeni_hwnd != takip_hwnd:
                        takip_hwnd = yeni_hwnd
                        log_yaz(f"Takip: {takip_adi}")
                    pix = yak.al(region)
                    if pix is None:
                        await asyncio.sleep(0.005)
                        continue
                    r, g, b = renk_hesapla(pix, bw, bh, C["mod"], t0)

                    if sm_r is None:
                        sm_r, sm_g, sm_b = r, g, b
                    else:
                        if C["oyun"]:
                            # parlaklık artıyorsa hızlı, düşüyorsa daha yumuşak tepki
                            a = C["alpha"] if (r + g + b) >= (sm_r + sm_g + sm_b) else C["alpha"] * 0.45
                        else:
                            a = C["alpha"]
                        sm_r = int(sm_r + (r - sm_r) * a)
                        sm_g = int(sm_g + (g - sm_g) * a)
                        sm_b = int(sm_b + (b - sm_b) * a)

                    hue, sat, par = rgb_to_frame(
                        sm_r, sm_g, sm_b, C["doygunluk"], C["min_par"],
                        C["tam_par"], C["tavan"],
                    )
                    if sat == 0:
                        # gri/siyah sahne: renk bilgisi yok. Cihazda sat=0 isik vermiyor;
                        # son rengi koru, ilk karede hic renk yoksa sicak beyazla basla
                        if son_h is None:
                            hue, sat = 35, 360
                        else:
                            hue, sat = son_h, son_s
                        if C["tam_par"]:
                            par = max(C["min_par"], C["tavan"])
                        else:
                            par = max(C["min_par"], par)

                if hue is not None and (zorla_yaz or son_h is None or _fark(son_h, son_s, son_p, hue, sat, par) >= C["esik"]):
                    if not dev.connected:
                        log_yaz("Baglanti koptu, yeniden baglaniyor...")
                        await dev.connect()
                    await dev._write(_frame_color(hue, sat), response=False)
                    if par != son_p:
                        await dev._write(_frame_bright(par), response=False)
                    son_h, son_s, son_p = hue, sat, par
                    renk_yayinla(hue, sat, par)
                    zorla_yaz = False
                    kare += 1
                    if kare == 1:
                        log_yaz(f"Ilk yazim: hue={hue} sat={sat} parlaklik={par} mod={C['mod']}")

            except asyncio.CancelledError:
                raise
            except Exception as e:
                log_yaz(f"Baglanti hatasi: {e} -> {C['yeniden_sn']} sn sonra tekrar")
                await asyncio.sleep(C["yeniden_sn"])
                try:
                    await dev.connect()
                except Exception as e2:
                    log_yaz(f"Yeniden baglanilamadi: {e2}")
                    await asyncio.sleep(C["yeniden_sn"])

            gecen = time.perf_counter() - t0
            if gecen < C["periyot"]:
                await asyncio.sleep(C["periyot"] - gecen)

        if sure or hizli:
            toplam = time.perf_counter() - baslangic
            log_yaz(f"Istatistik: {toplam:.1f} sn, {kare} yazim, {kare / max(toplam, 0.001):.1f} yazim/sn (hedef {C['fps']} fps)")
    finally:
        if izleyici is not None:
            try:
                izleyici.durdur()
            except Exception:
                pass
        if muzik is not None:
            try:
                muzik.durdur()
            except Exception:
                pass
        try:
            if yak is not None:
                yak.kapat()
        except Exception:
            pass
        try:
            if ayar.get("turn_off_on_exit") or KONTROL.get("cikis"):
                await dev._write(_kapatma_cercevesi())
                renk_yayinla_rgb((0, 0, 0))
            await dev.disconnect()
        except Exception:
            pass


def main() -> None:
    try:
        _dil_baslat(ROOT, sys.argv[1:])
    except Exception:
        pass
    def _mod_arg(deger: str) -> str:
        m = mod_duzelt(deger, "")
        if m not in MODLAR:
            raise argparse.ArgumentTypeError(
                f"geçersiz mod: {deger} (geçerli: {', '.join(MODLAR)})")
        return m

    p = argparse.ArgumentParser(description="GlowDeck ekran ambiyansı")
    p.add_argument("--mod", type=_mod_arg, help="ambiyans modu: " + ", ".join(MODLAR))
    p.add_argument("--fps", type=int)
    p.add_argument("--monitor", type=int)
    p.add_argument("--mac")
    p.add_argument("--ayar", action="store_true", help="settings.json'u varsayılanlarla sıfırla ve çık")
    p.add_argument("--sure", type=float, help="test için: bu kadar saniye sonra çık")
    p.add_argument("--istatistik", action="store_true", help="çıkışta yazım/sn bilgisini bas")
    p.add_argument("--tepsi-yok", action="store_true", help="tepsi simgesini başlatma")
    args = p.parse_args()

    ayar = ayar_yukle()
    for k in ("mode", "monitor", "mac"):
        v = getattr(args, "mod" if k == "mode" else k)
        if v is not None:
            ayar[k] = v
    if args.fps is not None:
        ayar["fps"] = args.fps
        if ayar.get("mode") == "game":
            ayar["fps_game"] = args.fps
    if args.sure:
        ayar["_sure"] = args.sure
    if args.istatistik:
        ayar["_istatistik"] = True

    if args.ayar:
        # Sıfırlarken kullanıcıya özel OpenRGB yolu ve BLE adresini koru.
        eski: dict = {}
        try:
            if AYAR_DOSYA.exists():
                veri = json.loads(AYAR_DOSYA.read_text(encoding="utf-8"))
                if isinstance(veri, dict):
                    eski = veri
        except Exception:
            eski = {}
        sifir = dict(VARSAYILAN)
        for anahtar in ("openrgb_exe", "mac"):
            if anahtar in eski:
                sifir[anahtar] = eski[anahtar]
        AYAR_DOSYA.write_text(json.dumps(sifir, indent=4, ensure_ascii=False), encoding="utf-8")
        log_yaz(f"settings.json yazildi: {AYAR_DOSYA}")
        return

    if not tek_ornerk_kontrol():
        log_yaz("Ambiyans zaten calisiyor ve kapatilamadi (ambience.pid). Once stop.bat calistirin.")
        return

    KONTROL.update({"duraklat": False, "cikis": False, "ayar_yenile": False, "durum": {}})

    tepsi = None
    if not (args.sure or args.istatistik or args.tepsi_yok):
        try:
            from tray import Tepsi
            tepsi = Tepsi(AYAR_DOSYA, KONTROL)
            if tepsi.basla():
                log_yaz("Tepsi simgesi hazir")
            else:
                tepsi = None
                log_yaz("Tepsi simgesi baslatilamadi (pystray/Pillow yuklu degil)")
        except Exception as e:
            log_yaz(f"Tepsi baslatilamadi: {e}")
            tepsi = None

    try:
        asyncio.run(calis(ayar))
    except KeyboardInterrupt:
        pass
    except Exception as e:
        log_yaz(f"HATA: {e}")
        sys.exit(1)
    finally:
        if tepsi is not None:
            try:
                tepsi.durdur()
            except Exception:
                pass
        pid_temizle()


if __name__ == "__main__":
    main()
