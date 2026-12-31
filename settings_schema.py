# -*- coding: utf-8 -*-
"""GlowDeck ambiyans ayarları (settings.json) — İngilizce anahtarlar ve eski ad uyumluluğu.

1.2.0'dan itibaren settings.json anahtarları ve mod adları İngilizce tutulur
(mode, brightness, saturation, window/game/movie/...). Önceki sürümlerin Türkçe
anahtarları/mod adları okunurken sessizce İngilizce karşılıklarına çevrilir.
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

# Eski müzik kaynağı değeri -> yeni değer
ESKI_KAYNAKLAR = {
    "girdi": "input",
    "loopback": "loopback",
}


def mod_duzelt(mod: str | None, varsayilan: str = "window") -> str:
    """Mod adını İngilizce kanonik adına çevirir; bilinmiyorsa varsayılanı döndürür."""
    m = str(mod or "").strip().lower()
    m = ESKI_MODLAR.get(m, m)
    return m or varsayilan


def kaynak_duzelt(kaynak: str | None) -> str:
    k = str(kaynak or "loopback").strip().lower()
    return ESKI_KAYNAKLAR.get(k, k or "loopback")


def ayar_duzelt(ham: dict | None) -> dict:
    """settings.json sözlüğünü İngilizce anahtarlara ve mod adlarına çevirir."""
    a = dict(ham or {})
    # Eski anahtarları yeni karşılıklarına taşı; ikisi de varsa yeni olan kazanır.
    for eski, yeni in ESKI_ANAHTARLAR.items():
        if eski in a:
            deger = a.pop(eski)
            if yeni not in a:
                a[yeni] = deger
    if "mode" in a:
        a["mode"] = ESKI_MODLAR.get(str(a.get("mode") or "").strip().lower(),
                                    str(a.get("mode") or "").strip().lower())
    if "autostart_mode" in a and a.get("autostart_mode") is not None:
        am = str(a.get("autostart_mode") or "").strip().lower()
        a["autostart_mode"] = ESKI_MODLAR.get(am, am)
    if "music_source" in a:
        a["music_source"] = kaynak_duzelt(a.get("music_source"))
    return a
