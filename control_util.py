# -*- coding: utf-8 -*-
"""GlowDeck kontrol yardımcıları: renk dönüşümleri, kısa metin, durum çevirisi.

Tk/hardware import etmez; `control.py` ve `control_worker.py` paylaşır.
"""
from __future__ import annotations

import colorsys

import languages as diller
from languages import T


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




def _kapatma_cercevesi() -> bytes:
    """Görünürde kapalı: parlaklık 1/1000. Cihazın power off kuralı nedeniyle güç komutu kullanılmaz."""
    return bytes([0xBC, 0x05, 0x06, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x55])


def _hs_fark(a: tuple[float, float], b: tuple[float, float]) -> float:
    dh = abs(a[0] - b[0]) % 360.0
    dh = min(dh, 360.0 - dh)
    return dh * 0.8 + abs(a[1] - b[1]) / 25.0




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


def _karistir(renk1, renk2, oran: float) -> tuple[int, int, int]:
    return tuple(int(round(a + (b - a) * oran)) for a, b in zip(renk1, renk2))
