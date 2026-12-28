"""MR Star Kontrol - iki dilli destek (Türkçe / English).

Dil seçimi sırası:
  1) Komut satırı: --dil en | --dil tr  (--lang aynı işi görür)
  2) Uygulama klasöründeki language.txt (kurulum sihirbazı seçilen dile göre yazar)
  3) Windows arayüz dili (Türkçe ise tr, değilse en)

Kullanım: T("Türkçe metin", "English text")
"""
from __future__ import annotations

import ctypes
import os
from pathlib import Path

DIL = "tr"
_DOSYA: Path | None = None


def _sistem_dili() -> str:
    """Windows arayüz diline göre varsayılan dili seçer."""
    try:
        k32 = ctypes.windll.kernel32
        dil_id = k32.GetUserDefaultUILanguage() & 0x3FF
        return "tr" if dil_id == 0x1F else "en"
    except Exception:
        pass
    try:
        import locale
        ad = (locale.getlocale()[0] or "") or (os.environ.get("LANG") or "")
        if ad.lower().startswith(("turkish", "tr")):
            return "tr"
        if ad:
            return "en"
    except Exception:
        pass
    return "tr"


def dil_ayarla(dil: str, kaydet: bool = True) -> str:
    """Aktif dili değiştirir; kaydet=True ise language.txt'ye yazar."""
    global DIL
    DIL = "en" if str(dil).strip().lower().startswith("en") else "tr"
    if kaydet and _DOSYA is not None:
        try:
            _DOSYA.write_text(DIL, encoding="utf-8")
        except Exception:
            pass
    return DIL


def dil_secili() -> str:
    return DIL


def baslat(kok: Path, argv: list[str] | None = None) -> str:
    """Uygulama açılışında dili belirler (argv, language.txt, sistem dili)."""
    global _DOSYA
    _DOSYA = Path(kok) / "language.txt"
    dil: str | None = None
    for i, a in enumerate(argv or []):
        if a in ("--dil", "--lang") and i + 1 < len(argv or []):
            dil = argv[i + 1]
        elif a.startswith("--dil=") or a.startswith("--lang="):
            dil = a.split("=", 1)[1]
    if not dil and _DOSYA.exists():
        try:
            dil = _DOSYA.read_text(encoding="utf-8", errors="replace").strip()
        except Exception:
            dil = None
    if not dil:
        dil = _sistem_dili()
    return dil_ayarla(dil, kaydet=False)


def T(tr: str, en: str | None = None) -> str:
    """Aktif dile göre metin döndürür. en verilmezse tr döner."""
    if DIL == "tr":
        return tr
    return en if en is not None else tr
