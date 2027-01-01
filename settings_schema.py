# -*- coding: utf-8 -*-
"""GlowDeck ambiyans ayarları (settings.json) — İngilizce anahtarlar ve eski ad uyumluluğu.

1.2.0'dan itibaren settings.json anahtarları ve mod adları İngilizce tutulur
(mode, brightness, saturation, window/game/movie/...). Önceki sürümlerin Türkçe
anahtarları/mod adları okunurken sessizce İngilizce karşılıklarına çevrilir.

`ayar_duzelt` ayrıca bilinen anahtarları doğrular: yanlış tip/aralık dışı değerler
güvenli varsayılana düşer veya belgelenmiş aralığa kırpılır. Eksik anahtarlar
yalnızca `varsayilan` sözlüğü verilirse doldurulur (`ambience.ayar_yukle` böyle çağırır).
"""
from __future__ import annotations

# Eski (Türkçe) anahtar -> yeni (İngilizce) anahtar
ESKI_ANAHTARLAR = {
    "mod": "mode",
    "fps_oyun": "fps_game",
    "parlaklik": "brightness",
    "tam_parlaklik": "full_brightness",
    "doygunluk": "saturation",
    "yumusatma": "smoothing",
    "min_parlaklik": "min_brightness",
    "esik": "threshold",
    "cikista_kapat": "turn_off_on_exit",
    "kilitte_kapat": "turn_off_on_lock",
    "yeniden_baglan_sn": "reconnect_seconds",
    "muzik_kaynak": "music_source",
    "muzik_girdi": "music_input",
    "otomatik_baslat_mod": "autostart_mode",
}

# Eski mod adı -> yeni mod adı
ESKI_MODLAR = {
    "pencere": "window",
    "oyun": "game",
    "film": "movie",
    "muzik": "music",
    "dune": "dune",
    "ortalama": "average",
    "baskin": "dominant",
    "kenar": "edge",
}

# Geçerli kanonik mod adları (ambience.MODLAR ile aynı)
GECERLI_MODLAR = tuple(dict.fromkeys(ESKI_MODLAR.values()))

# Eski müzik kaynağı değeri -> yeni değer
ESKI_KAYNAKLAR = {
    "girdi": "input",
    "loopback": "loopback",
}

GECERLI_KAYNAKLAR = ("loopback", "input")

# Sayısal ayarlar: anahtar -> (en az, en çok, varsayılan, tam sayı mı)
SAYI_KURALLARI = {
    "monitor": (0, 8, 1, True),
    "fps": (1, 60, 60, True),
    "fps_game": (1, 60, 60, True),
    "brightness": (0, 100, 100, True),
    "saturation": (1.0, 2.0, 1.6, False),
    "smoothing": (0.1, 1.0, 0.45, False),
    "min_brightness": (1, 100, 4, True),
    "threshold": (0, 255, 4, True),
    "reconnect_seconds": (1, 60, 3, True),
}

# Bayrak ayarları: anahtar -> varsayılan
BAYRAK_VARSAYILAN = {
    "full_brightness": True,
    "turn_off_on_exit": False,
    "turn_off_on_lock": True,
}

# Metin ayarları
METIN_ANAHTARLAR = ("mac", "music_input", "openrgb_exe")

_DOGRU_METIN = ("true", "1", "yes", "evet", "on", "acik", "açık")
_YANLIS_METIN = ("false", "0", "no", "hayir", "hayır", "off", "kapali", "kapalı")


def mod_duzelt(mod: str | None, varsayilan: str = "window") -> str:
    """Mod adını İngilizce kanonik adına çevirir; bilinmiyorsa varsayılanı döndürür."""
    m = str(mod or "").strip().lower()
    m = ESKI_MODLAR.get(m, m)
    return m if m in GECERLI_MODLAR else varsayilan


def kaynak_duzelt(kaynak: str | None, varsayilan: str = "loopback") -> str:
    """Müzik kaynağını ('loopback' / 'input') doğrular; bilinmiyorsa varsayılan."""
    k = str(kaynak or "").strip().lower()
    k = ESKI_KAYNAKLAR.get(k, k)
    return k if k in GECERLI_KAYNAKLAR else varsayilan


def _sayi_duzelt(deger, alt: float, ust: float, varsayilan, tam: bool):
    """Sayıyı güvenle dönüştürür ve [alt, ust] aralığına kırpar; bozuksa varsayılan."""
    if deger is None or isinstance(deger, bool):
        return varsayilan
    try:
        if isinstance(deger, str):
            x = float(deger.strip().replace(",", "."))
        else:
            x = float(deger)
    except Exception:
        return varsayilan
    if x != x or x in (float("inf"), float("-inf")):
        return varsayilan
    x = max(float(alt), min(float(ust), x))
    if tam:
        return int(round(x))
    return float(x)


def _bayrak_duzelt(deger, varsayilan: bool) -> bool:
    if isinstance(deger, bool):
        return deger
    if isinstance(deger, (int, float)):
        if deger == 0:
            return False
        if deger == 1:
            return True
        return varsayilan
    s = str(deger or "").strip().lower()
    if s in _DOGRU_METIN:
        return True
    if s in _YANLIS_METIN:
        return False
    return varsayilan


def _metin_duzelt(deger) -> str:
    if deger is None:
        return ""
    return str(deger).strip()


def ayar_duzelt(ham: dict | None, varsayilan: dict | None = None) -> dict:
    """settings.json sözlüğünü doğrular ve İngilizce anahtar/mod adlarına çevirir.

    - Sözlük olmayan girdi güvenle boş sözlüğe (veya `varsayilan` kopyasına) döner.
    - Eski anahtarlar yeni karşılıklarına taşınır; ikisi de varsa yeni olan kazanır,
      ancak yeni anahtar `None` ise eski değer kullanılır.
    - Bilinen anahtarlar tip ve aralık bakımından doğrulanır; bilinmeyen anahtarlar korunur.
    - `varsayilan` verilirse eksik anahtarlar onunla doldurulur.
    """
    a = dict(varsayilan) if isinstance(varsayilan, dict) else {}
    if not isinstance(ham, dict):
        return a
    kaynak = dict(ham)
    for eski, yeni in ESKI_ANAHTARLAR.items():
        if eski in kaynak:
            deger = kaynak.pop(eski)
            if yeni not in kaynak or kaynak.get(yeni) is None:
                kaynak[yeni] = deger
    a.update(kaynak)

    if "mode" in a:
        a["mode"] = mod_duzelt(a.get("mode"))
    if "autostart_mode" in a:
        a["autostart_mode"] = mod_duzelt(a.get("autostart_mode"))
    if "music_source" in a:
        a["music_source"] = kaynak_duzelt(a.get("music_source"))

    for anahtar, (alt, ust, dflt, tam) in SAYI_KURALLARI.items():
        if anahtar in a:
            a[anahtar] = _sayi_duzelt(a.get(anahtar), alt, ust, dflt, tam)
    for anahtar, dflt in BAYRAK_VARSAYILAN.items():
        if anahtar in a:
            a[anahtar] = _bayrak_duzelt(a.get(anahtar), dflt)
    for anahtar in METIN_ANAHTARLAR:
        if anahtar in a:
            a[anahtar] = _metin_duzelt(a.get(anahtar))
    return a
