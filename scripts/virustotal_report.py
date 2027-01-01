# -*- coding: utf-8 -*-
"""GlowDeck — VirusTotal tarama ve VTRESULTS.md güncelleme aracı.

Kullanım:
    VT_API_KEY=<ücretsiz VirusTotal API anahtarı> \
        python scripts/virustotal_report.py --dir vt-assets --tag v1.2.0

Klasördeki tüm `.exe` dosyalarını VirusTotal'e yükler, analizin bitmesini bekler,
sonucu `VTRESULTS.md` içine `## <etiket> — <tarih>` bölümü olarak yazar (aynı etiket
varsa günceller). Yalnızca Python standart kütüphanesini kullanır.

Ücretsiz VirusTotal API anahtarı: https://www.virustotal.com/gui/my-apikey
Not: Ücretsiz API tek dosyada en fazla 32 MB kabul eder ve dakikada 4 istekle sınırlıdır.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

API = "https://www.virustotal.com/api/v3"

VARSAYILAN_BASLIK = """# VirusTotal Results / VirusTotal Sonuçları

Every GlowDeck build is scanned on VirusTotal; results are recorded here and updated automatically
after each GitHub release (`.github/workflows/virustotal.yml` → `scripts/virustotal_report.py`).
Her GlowDeck derlemesi VirusTotal'de taranır; sonuçlar burada tutulur ve her GitHub sürümünden sonra
otomatik güncellenir.

> **Note / Not:** Builds are currently **unsigned** PyInstaller executables. Heuristic detections
> such as `Trojan:Win32/Wacatac` or generic `Malicious` labels are known false positives of packed
> Python binaries, not evidence of malware; the full source is in this repository and official
> releases will be code-signed via SignPath Foundation. / Derlemeler şu an **imzasız** PyInstaller
> paketleridir. `Trojan:Win32/Wacatac` gibi sezgisel uyarılar paketlenmiş Python ikililerinin
> bilinen yanlış pozitifleridir; kaynak kod bu depodadır ve resmi sürümler SignPath Foundation ile
> imzalanacaktır.
"""


def sha256_hesapla(dosya: Path) -> str:
    h = hashlib.sha256()
    with dosya.open("rb") as f:
        for parca in iter(lambda: f.read(1024 * 1024), b""):
            h.update(parca)
    return h.hexdigest().upper()


def _istek(url: str, api_key: str, data: bytes | None = None, method: str | None = None,
           ek_basliklar: dict | None = None) -> dict:
    son_hata: RuntimeError | None = None
    for deneme in range(6):
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("x-apikey", api_key)
        req.add_header("User-Agent", "GlowDeck-VT-Reporter/1.0")
        for k, v in (ek_basliklar or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            govde = ""
            try:
                govde = e.read().decode("utf-8", "replace")[:400]
            except Exception:
                pass
            son_hata = RuntimeError(f"VirusTotal API hatası {e.code}: {govde or e.reason}")
            if e.code == 429:
                bekle = 30.0
                try:
                    bekle = max(bekle, float(e.headers.get("Retry-After") or 0))
                except Exception:
                    pass
                print(f"[BEKLE] VirusTotal hız limiti (429); {bekle:.0f} sn sonra tekrar denenecek", file=sys.stderr)
                time.sleep(bekle)
                continue
            if e.code >= 500 and deneme < 5:
                time.sleep(10 * (deneme + 1))
                continue
            raise son_hata from e
    raise son_hata or RuntimeError("VirusTotal API isteği başarısız")


def vt_yukle(api_key: str, dosya: Path) -> str:
    """Dosyayı VirusTotal'e yükler ve analysis kimliğini döndürür."""
    sinir = "----GlowDeckVT" + uuid.uuid4().hex
    on_kisim = (
        f"--{sinir}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{dosya.name}"\r\n'
        "Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8")
    son_kisim = f"\r\n--{sinir}--\r\n".encode("utf-8")
    govde = on_kisim + dosya.read_bytes() + son_kisim
    yanit = _istek(f"{API}/files", api_key, data=govde, method="POST",
                   ek_basliklar={"Content-Type": f"multipart/form-data; boundary={sinir}"})
    return yanit["data"]["id"]


def vt_bekle(api_key: str, analysis_id: str, deneme: int = 60, ara: float = 15.0) -> dict:
    """Analiz tamamlanana kadar sorgular."""
    for i in range(max(1, deneme)):
        yanit = _istek(f"{API}/analyses/{analysis_id}", api_key)
        durum = (yanit.get("data") or {}).get("attributes", {}).get("status")
        if durum == "completed":
            return yanit
        time.sleep(ara)
    raise TimeoutError(f"VirusTotal analizi zaman aşımına uğradı: {analysis_id}")


def vt_rapor(api_key: str, sha256: str) -> dict:
    """Dosyanın son analiz özetini döndürür."""
    yanit = _istek(f"{API}/files/{sha256}", api_key)
    attr = (yanit.get("data") or {}).get("attributes", {})
    istatistik = attr.get("last_analysis_stats") or {}
    toplam = sum(int(v) for v in istatistik.values() if isinstance(v, (int, float)))
    kotu = int(istatistik.get("malicious", 0)) + int(istatistik.get("suspicious", 0))
    adlar = []
    for motor, bilgi in sorted((attr.get("last_analysis_results") or {}).items()):
        bilgi = bilgi or {}
        if bilgi.get("category") in ("malicious", "suspicious") and bilgi.get("result"):
            adlar.append(f"{motor}: {str(bilgi['result']).replace('|', '/')}")
    return {
        "sha256": (attr.get("sha256") or sha256).upper(),
        "size": int(attr.get("size") or 0),
        "total": toplam,
        "flagged": kotu,
        "names": adlar,
    }


def markdown_guncelle(metin: str, etiket: str, tarih: str, satirlar: list[dict]) -> str:
    """VTRESULTS.md içeriğine/verisine etiket bölümünü ekler veya günceller."""
    govde = metin.strip() if metin and metin.strip() else VARSAYILAN_BASLIK.strip()
    parcalar = govde.split("\n## ")
    giris = parcalar[0].rstrip()
    bolumler: dict[str, str] = {}
    sira: list[str] = []
    for p in parcalar[1:]:
        baslik = p.split("\n", 1)[0].strip()
        anahtar = baslik.split(" — ")[0].strip()
        if anahtar not in bolumler:
            sira.append(anahtar)
        bolumler[anahtar] = "## " + p.strip()

    yeni = [f"## {etiket} — {tarih}", "",
            "| File | Size (bytes) | SHA-256 | VirusTotal | Detections |",
            "|---|---|---|---|---|"]
    for r in satirlar:
        tespit = f"{r['flagged']} / {r['total']}"
        if r.get("names"):
            tespit += " (" + "; ".join(r["names"]) + ")"
        yeni.append(
            f"| `{r['dosya']}` | {r['size']:,} | `{r['sha256']}` | "
            f"[report]({r['url']}) | {tespit} |"
        )
    bolumler[etiket] = "\n".join(yeni)
    if etiket in sira:
        sira.remove(etiket)
    sira.insert(0, etiket)
    return giris + "\n\n" + "\n\n".join(bolumler[k] for k in sira) + "\n"


def tara(api_key: str, dosyalar: list[Path], etiket: str, tarih: str,
         cikti: Path, bekleme: float = 15.0) -> list[dict]:
    satirlar = []
    for dosya in dosyalar:
        boyut = dosya.stat().st_size
        if boyut > 32 * 1024 * 1024:
            print(f"[ATLA] {dosya.name}: {boyut} bayt, ücretsiz API sınırı 32 MB", file=sys.stderr)
            continue
        sha = sha256_hesapla(dosya)
        print(f"[YÜKLE] {dosya.name} ({boyut:,} bayt) sha256={sha}")
        analysis_id = vt_yukle(api_key, dosya)
        vt_bekle(api_key, analysis_id, ara=bekleme)
        rapor = vt_rapor(api_key, sha)
        rapor.update({
            "dosya": dosya.name,
            "url": f"https://www.virustotal.com/gui/file/{sha.lower()}",
        })
        satirlar.append(rapor)
        print(f"  -> {rapor['flagged']} / {rapor['total']} tespit; {rapor['url']}")
    mevcut = cikti.read_text(encoding="utf-8") if cikti.exists() else ""
    cikti.write_text(markdown_guncelle(mevcut, etiket, tarih, satirlar), encoding="utf-8", newline="\n")
    return satirlar


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="GlowDeck dosyalarını VirusTotal'de tarar ve VTRESULTS.md günceller.")
    p.add_argument("--dir", required=True, help="Taranacak .exe dosyalarının klasörü")
    p.add_argument("--tag", required=True, help="Sürüm etiketi (ör. v1.2.0)")
    p.add_argument("--out", default="VTRESULTS.md", help="Sonuç markdown dosyası (varsayılan: VTRESULTS.md)")
    p.add_argument("--date", default=dt.date.today().isoformat(), help="Tarih (YYYY-AA-GG)")
    p.add_argument("--api-key", default=os.environ.get("VT_API_KEY", ""), help="VirusTotal API anahtarı (varsayılan: VT_API_KEY)")
    p.add_argument("--poll", type=float, default=15.0, help="Analiz yoklama aralığı (sn); ücretsiz API dakikada 4 istek")
    a = p.parse_args(argv)
    if not a.api_key:
        print("HATA: VT_API_KEY ayarlı değil. Ücretsiz anahtarını https://www.virustotal.com/gui/my-apikey adresinden alıp ortam değişkenine/GitHub secret'ına ekleyin.", file=sys.stderr)
        return 2
    dosyalar = sorted(x for x in Path(a.dir).glob("*.exe") if x.is_file())
    if not dosyalar:
        print(f"HATA: {a.dir} içinde .exe bulunamadı", file=sys.stderr)
        return 2
    try:
        tara(a.api_key, dosyalar, a.tag, a.date, Path(a.out), bekleme=a.poll)
    except Exception as e:
        print(f"HATA: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
