# -*- coding: utf-8 -*-
"""GlowDeck kontrol uygulaması ayar/sahne şeması (saf doğrulama, donanımsız).

`control-settings.json` içindeki varsayılanlar, sahne doğrulaması ve
zamanlama (HH:MM) yardımcıları burada tutulur. Bu modül Tk/hardware import
etmez; `control.py` ve testler tarafından paylaşılır.
"""
from __future__ import annotations

import time

import themes as temalar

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


def hhmm_coz(metin) -> str | None:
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


def hhmm_dakika(metin, varsayilan: int) -> int:
    coz = hhmm_coz(metin)
    if coz is None:
        return varsayilan
    saat, dakika = coz.split(":")
    return int(saat) * 60 + int(dakika)


def zaman_icinde(dakika: int, bas: int, bit: int) -> bool:
    """[bas, bit) aralığında mı? Gece yarısını aşan aralıkları da destekler."""
    if bas == bit:
        return False
    if bas < bit:
        return bas <= dakika < bit
    return dakika >= bas or dakika < bit


def sahne_temizle(ham, ad: str | None = None, ad_en: str | None = None,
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
        t = sahne_temizle(s, sid=str(s.get("id") or f"k{i + 1}") if isinstance(s, dict) else None)
        if t is not None:
            sonuc.append(t)
        if len(sonuc) >= SAHNE_EN_FAZLA:
            break
    return sonuc
