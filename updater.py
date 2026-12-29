"""GlowDeck — GitHub Releases üzerinden sürüm denetimi.

Ağ isteği yalnızca açıkça çağrıldığında yapılır (uygulama açılışında arka plan
iş parçacığından); hata durumunda sessizce None döner.
"""
from __future__ import annotations

import json
import re
import urllib.request

SURUM = "1.1.0"
REPO = "omegaxls/mrstar-led"
SURUM_SAYFASI = f"https://github.com/{REPO}/releases/latest"
API_ADRESI = f"https://api.github.com/repos/{REPO}/releases/latest"


def surum_parcala(surum: str | None) -> tuple[int, ...]:
    """'v1.2.3' → (1, 2, 3); eksik parçalar 0 sayılır."""
    parcalar = re.findall(r"\d+", str(surum or ""))[:3]
    sayilar = [int(p) for p in parcalar]
    while len(sayilar) < 3:
        sayilar.append(0)
    return tuple(sayilar)


def daha_yeni(aday: str | None, mevcut: str | None = SURUM) -> bool:
    """aday sürümü mevcut sürümden yeniyse True (ör. v1.1.0 > 1.0.0)."""
    if not aday:
        return False
    return surum_parcala(aday) > surum_parcala(mevcut)


def son_surum_bul(zaman_asimi: float = 6.0) -> str | None:
    """GitHub'daki en son yayının etiketini ('v1.2.0') döndürür; bulunamazsa None."""
    try:
        istek = urllib.request.Request(
            API_ADRESI,
            headers={"User-Agent": f"GlowDeck/{SURUM}",
                     "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(istek, timeout=zaman_asimi) as yanit:
            veri = json.loads(yanit.read().decode("utf-8", errors="replace"))
        etiket = str(veri.get("tag_name") or "").strip()
        return etiket or None
    except Exception:
        return None


def guncelleme_var_mi(mevcut: str | None = SURUM, zaman_asimi: float = 6.0) -> str | None:
    """Yeni sürüm varsa etiketini döndürür, yoksa None."""
    etiket = son_surum_bul(zaman_asimi)
    if etiket and daha_yeni(etiket, mevcut):
        return etiket
    return None
