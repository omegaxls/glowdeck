"""Kasa ışıkları - OpenRGB SDK (TCP 6742) ile anakart/kasa RGB kontrolü.

Monster Semruk Z790 Gaming (ASRock Polychrome USB) OpenRGB tarafından
"ASRock Monster Semruk Z790 Gaming" olarak tanınır (256 LED, 6 bölge).
OpenRGB SDK sunucusu ayakta değilse arka planda (penceresiz) başlatılır.

Kullanım:
    kasa = KasaIsik(log_cb=print)
    kasa.start()
    kasa.renk_gonder((255, 160, 24))   # şeridin canlı rengini kasa ışıklarına yansıtır
    kasa.guc_ayarla(False)             # kasa ışıklarını kapat
    kasa.senkron_ayarla(True)          # şeridi takip et / bırak
    kasa.durdur(kapat=True)            # çıkışta kasa ışıklarını söndür
"""
from __future__ import annotations

import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    from languages import T
except Exception:  # tek başına kullanımda dil desteği zorunlu değil
    def T(tr, en=None):
        return tr

# PyInstaller ile paketlendiğinde ayarlar exe'nin yanında aranır (control.py ile aynı)
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
OPENRGB_HOST = "127.0.0.1"
OPENRGB_PORT = 6742

CREATE_NO_WINDOW = 0x08000000
DETACHED_PROCESS = 0x00000008

# OpenRGB SDK paket türleri (protokol 4)
TIP = {
    "controllerCount": 0,
    "controllerData": 1,
    "protocolVersion": 40,
    "setClientName": 50,
    "updateLeds": 1050,
    "updateZoneLeds": 1051,
    "setCustomMode": 1100,
    "updateMode": 1101,
    "saveMode": 1102,
    "rescan": 140,
}
PROTOKOL = 4

_CIHAZ_DESENI = re.compile(r"monster|semruk|polychrome|asrock", re.IGNORECASE)


class OpenRgbHata(Exception):
    """OpenRGB SDK ile ilgili hata."""


# --- tel protokolü yardımcıları ---------------------------------------------

def _paket(tip: int, govde: bytes = b"", cihaz: int = 0) -> bytes:
    baslik = struct.pack("<4sIII", b"ORGB", cihaz & 0xFFFFFFFF, tip & 0xFFFFFFFF,
                         len(govde) & 0xFFFFFFFF)
    return baslik + govde


def _dize_yaz(metin: str) -> bytes:
    b = str(metin).encode("utf-8")
    return struct.pack("<H", len(b) + 1) + b + b"\x00"


def _dize_oku(buf: bytes, o: int) -> tuple[str, int]:
    n = struct.unpack_from("<H", buf, o)[0]  # NUL dahil bayt sayısı
    metin = buf[o + 2:o + 2 + max(0, n - 1)].decode("utf-8", "replace").replace("\x00", "")
    return metin, 2 + n


def _cihaz_coz(buf: bytes, cihaz_id: int) -> dict:
    """controllerData yanıtını (data_size önekli) sözlüğe çevirir."""
    o = 4
    tip = struct.unpack_from("<i", buf, o)[0]
    o += 4
    ad, n = _dize_oku(buf, o); o += n
    satici, n = _dize_oku(buf, o); o += n
    aciklama, n = _dize_oku(buf, o); o += n
    surum, n = _dize_oku(buf, o); o += n
    seri, n = _dize_oku(buf, o); o += n
    konum, n = _dize_oku(buf, o); o += n

    mod_sayisi = struct.unpack_from("<H", buf, o)[0]
    o += 2
    aktif_mod = struct.unpack_from("<i", buf, o)[0]
    o += 4
    modlar = []
    for i in range(mod_sayisi):
        m_ad, n = _dize_oku(buf, o); o += n
        (value, flags, speed_min, speed_max, par_min, par_max, renk_min, renk_max,
         speed, parlaklik, yon, renk_modu) = struct.unpack_from("<iIIIIIIIIIII", buf, o)
        o += 48
        renk_sayisi = struct.unpack_from("<H", buf, o)[0]
        o += 2
        renkler = []
        for _c in range(renk_sayisi):
            r, g, b, _a = struct.unpack_from("<BBBB", buf, o)
            o += 4
            renkler.append({"r": r, "g": g, "b": b})
        modlar.append({
            "id": i, "name": m_ad.strip(), "value": value, "flags": flags,
            "speedMin": speed_min, "speedMax": speed_max,
            "brightnessMin": par_min, "brightnessMax": par_max,
            "colorMin": renk_min, "colorMax": renk_max,
            "speed": speed, "brightness": parlaklik, "direction": yon,
            "colorMode": renk_modu, "colors": renkler,
        })

    bolge_sayisi = struct.unpack_from("<H", buf, o)[0]
    o += 2
    bolgeler = []
    for i in range(bolge_sayisi):
        z_ad, n = _dize_oku(buf, o); o += n
        z_tip, leds_min, leds_max, leds_count = struct.unpack_from("<iIII", buf, o)
        o += 16
        mat_boyut = struct.unpack_from("<H", buf, o)[0]
        o += 2
        matris = None
        if mat_boyut:
            yukseklik, genislik = struct.unpack_from("<II", buf, o)
            o += 8 + yukseklik * genislik * 4
            matris = (yukseklik, genislik)
        seg_sayisi = struct.unpack_from("<H", buf, o)[0]
        o += 2
        for _s in range(seg_sayisi):
            _seg_ad, n = _dize_oku(buf, o)
            o += n + 12
        bolgeler.append({"id": i, "name": z_ad.strip(), "type": z_tip,
                         "ledsMin": leds_min, "ledsMax": leds_max,
                         "ledsCount": leds_count, "matrix": matris})

    led_sayisi = struct.unpack_from("<H", buf, o)[0]
    o += 2
    ledler = []
    for _l in range(led_sayisi):
        l_ad, n = _dize_oku(buf, o); o += n
        deger = struct.unpack_from("<I", buf, o)[0]; o += 4
        ledler.append({"name": l_ad, "value": deger})

    renk_sayisi = struct.unpack_from("<H", buf, o)[0]
    o += 2
    renkler = []
    for _c in range(renk_sayisi):
        r, g, b, _a = struct.unpack_from("<BBBB", buf, o)
        o += 4
        renkler.append({"r": r, "g": g, "b": b})

    return {"id": cihaz_id, "type": tip, "name": ad, "vendor": satici,
            "description": aciklama, "version": surum, "serial": seri,
            "location": konum, "activeMode": aktif_mod, "modes": modlar,
            "zones": bolgeler, "leds": ledler, "colors": renkler}


class OpenRgbIstemci:
    """OpenRGB SDK için küçük senkron TCP istemcisi."""

    def __init__(self, host: str = OPENRGB_HOST, port: int = OPENRGB_PORT,
                 ad: str = "MR Star Kontrol"):
        self.host = host
        self.port = int(port)
        self.ad = ad
        self.sock: socket.socket | None = None

    def baglan(self, zaman_asimi: float = 4.0) -> "OpenRgbIstemci":
        try:
            self.sock = socket.create_connection((self.host, self.port), timeout=zaman_asimi)
        except OSError as e:
            raise OpenRgbHata(f"OpenRGB bağlantısı kurulamadı: {e}") from e
        self.sock.settimeout(zaman_asimi)
        try:
            self._istek(TIP["protocolVersion"], struct.pack("<I", PROTOKOL), 0, 2500)
        except OpenRgbHata:
            pass
        self._gonder(TIP["setClientName"], self.ad.encode("utf-8") + b"\x00")
        return self

    def _gonder(self, tip: int, govde: bytes = b"", cihaz: int = 0) -> None:
        if self.sock is None:
            raise OpenRgbHata("OpenRGB bağlantısı yok")
        try:
            self.sock.sendall(_paket(tip, govde, cihaz))
        except OSError as e:
            raise OpenRgbHata(f"OpenRGB gönderim hatası: {e}") from e

    def _tam_oku(self, n: int) -> bytes:
        if self.sock is None:
            raise OpenRgbHata("OpenRGB bağlantısı yok")
        parcalar = []
        kalan = n
        try:
            while kalan > 0:
                d = self.sock.recv(kalan)
                if not d:
                    raise OpenRgbHata("OpenRGB bağlantısı kapandı")
                parcalar.append(d)
                kalan -= len(d)
        except socket.timeout as e:
            raise OpenRgbHata("OpenRGB yanıt zaman aşımı") from e
        except OSError as e:
            raise OpenRgbHata(f"OpenRGB okuma hatası: {e}") from e
        return b"".join(parcalar)

    def _istek(self, tip: int, govde: bytes, cihaz: int = 0, ms: int = 5000) -> bytes:
        if self.sock is None:
            raise OpenRgbHata("OpenRGB bağlantısı yok")
        try:
            eski = self.sock.gettimeout()
            self.sock.settimeout(max(0.05, ms / 1000.0))
        except OSError as e:
            raise OpenRgbHata(f"OpenRGB soket hatası: {e}") from e
        try:
            self._gonder(tip, govde, cihaz)
            son = time.time() + ms / 1000.0
            while time.time() < son:
                baslik = self._tam_oku(16)
                if baslik[:4] != b"ORGB":
                    raise OpenRgbHata("OpenRGB protokol hatası")
                _cihaz, g_tip, uzunluk = struct.unpack_from("<III", baslik, 4)
                veri = self._tam_oku(uzunluk) if uzunluk else b""
                if g_tip == tip:
                    return veri
            raise OpenRgbHata(f"OpenRGB yanıt zaman aşımı (tip {tip})")
        except socket.timeout as e:
            raise OpenRgbHata(f"OpenRGB yanıt zaman aşımı (tip {tip})") from e
        finally:
            try:
                if self.sock is not None:
                    self.sock.settimeout(eski)
            except OSError:
                pass

    def cihaz_sayisi(self) -> int:
        b = self._istek(TIP["controllerCount"], b"", 0, 4000)
        if len(b) < 4:
            return 0
        return int(struct.unpack_from("<I", b, 0)[0])

    def cihaz_verisi(self, cihaz_id: int) -> dict:
        govde = struct.pack("<I", PROTOKOL)
        b = self._istek(TIP["controllerData"], govde, cihaz_id, 8000)
        return _cihaz_coz(b, cihaz_id)

    def yeniden_tara(self) -> None:
        """OpenRGB'den cihazları yeniden taramasını ister (SDK paket 140, yanıt yok)."""
        self._gonder(TIP["rescan"], b"", 0)

    def led_guncelle(self, cihaz_id: int, renkler: list[tuple[int, int, int]]) -> None:
        n = len(renkler)
        boyut = 4 + 2 + 4 * n
        parcalar = [struct.pack("<IH", boyut, n)]
        for r, g, b in renkler:
            parcalar.append(struct.pack("<BBBB", int(r) & 255, int(g) & 255, int(b) & 255, 0))
        self._gonder(TIP["updateLeds"], b"".join(parcalar), cihaz_id)

    def mod_guncelle(self, cihaz_id: int, mod: dict, kaydet: bool = False) -> None:
        alanlar = struct.pack(
            "<iIIIIIIIIIII",
            int(mod.get("value", 0)), int(mod.get("flags", 0)),
            int(mod.get("speedMin", 0)), int(mod.get("speedMax", 0)),
            int(mod.get("brightnessMin", 0)), int(mod.get("brightnessMax", 0)),
            int(mod.get("colorMin", 0)), int(mod.get("colorMax", 0)),
            int(mod.get("speed", 0)), int(mod.get("brightness", 0)),
            int(mod.get("direction", 0)), int(mod.get("colorMode", 0)),
        )
        renkler = mod.get("colors") or []
        liste = [struct.pack("<H", len(renkler))]
        for c in renkler:
            liste.append(struct.pack("<BBBB", int(c.get("r", 0)) & 255, int(c.get("g", 0)) & 255,
                                     int(c.get("b", 0)) & 255, 0))
        govde = (struct.pack("<I", int(mod.get("id", 0)) & 0xFFFFFFFF)
                 + _dize_yaz(str(mod.get("name", ""))) + alanlar + b"".join(liste))
        on_ek = struct.pack("<I", len(govde) + 4)
        self._gonder(TIP["saveMode"] if kaydet else TIP["updateMode"], on_ek + govde, cihaz_id)

    def kapat(self) -> None:
        try:
            if self.sock is not None:
                self.sock.close()
        except OSError:
            pass
        self.sock = None


# --- OpenRGB sunucusu -------------------------------------------------------

def openrgb_yolu() -> Path | None:
    """OpenRGB.exe'yi bilinen konumlarda arar."""
    adaylar: list[Path] = []
    ortam = os.environ.get("OPENRGB_EXE")
    if ortam:
        adaylar.append(Path(ortam))
    adaylar += [
        ROOT / "openrgb" / "OpenRGB.exe",
        ROOT / "openrgb" / "OpenRGB Windows 64-bit" / "OpenRGB.exe",
        Path.home() / "OpenRGB" / "OpenRGB.exe",
        Path.home() / "OpenRGB" / "OpenRGB Windows 64-bit" / "OpenRGB.exe",
        Path.home() / "Downloads" / "OpenRGB Windows 64-bit" / "OpenRGB.exe",
        Path.home() / "Desktop" / "OpenRGB Windows 64-bit" / "OpenRGB.exe",
    ]
    try:
        # settings.json içinde isteğe bağlı: "openrgb_exe": "C:\\...\\OpenRGB.exe"
        ayar = ROOT / "settings.json"
        if ayar.exists():
            exe = json.loads(ayar.read_text(encoding="utf-8-sig")).get("openrgb_exe")
            if exe:
                adaylar.append(Path(exe))
    except Exception:
        pass
    adaylar += [
        Path(r"C:\Program Files\OpenRGB\OpenRGB.exe"),
        Path(r"C:\Program Files (x86)\OpenRGB\OpenRGB.exe"),
    ]
    # PATH üzerinde ya da başka bir bilinen konumda olabilir
    try:
        import shutil
        yol = shutil.which("OpenRGB.exe") or shutil.which("OpenRGB")
        if yol:
            adaylar.append(Path(yol))
    except Exception:
        pass
    for a in adaylar:
        try:
            if a and a.exists():
                return a
        except OSError:
            pass
    return None


def port_acik(host: str = OPENRGB_HOST, port: int = OPENRGB_PORT, ms: float = 0.6) -> bool:
    try:
        with socket.create_connection((host, port), timeout=ms):
            return True
    except OSError:
        return False


_sunucu_pid: int | None = None          # bu modülün başlattığı OpenRGB sunucusu
_son_yeniden_baslatma = 0.0


def sunucu_hazirla(zaman_asimi: float = 18.0, log_cb=None) -> bool:
    """OpenRGB SDK sunucusu (port 6742) kapalıysa penceresiz başlatır."""
    global _sunucu_pid
    if port_acik():
        return True
    exe = openrgb_yolu()
    if exe is None:
        if log_cb:
            log_cb(T("OpenRGB.exe bulunamadı (kasa ışıkları için)",
                     "OpenRGB.exe not found (needed for case lights)"))
        return False
    try:
        kw: dict = {"cwd": str(exe.parent), "stdin": subprocess.DEVNULL,
                    "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if os.name == "nt":
            kw["creationflags"] = CREATE_NO_WINDOW | DETACHED_PROCESS
            kw["close_fds"] = True
        proc = subprocess.Popen([str(exe), "--server", "--server-port", str(OPENRGB_PORT)], **kw)
        _sunucu_pid = proc.pid
        if log_cb:
            log_cb(T("OpenRGB SDK sunucusu başlatıldı (kasa ışıkları)",
                     "OpenRGB SDK server started (case lights)"))
    except Exception as e:
        if log_cb:
            log_cb(T(f"OpenRGB başlatılamadı: {e}", f"Could not start OpenRGB: {e}"))
        return False
    son = time.time() + zaman_asimi
    while time.time() < son:
        time.sleep(0.25)
        if port_acik():
            return True
    return False


def sunucu_yeniden_baslat(log_cb=None) -> bool:
    """Bu modülün başlattığı OpenRGB sunucusunu kapatıp yeniden başlatır.

    MonsterTuning / MONSTERRGBLED açıkken başlatılan OpenRGB 0 cihaz bulur;
    MonsterTuning sonradan kapatılsa bile cihazları kendiliğinden bulmaz.
    Yalnızca bizim başlattığımız sunucu için çalışır ve 20 saniyede en fazla bir kez.
    """
    global _sunucu_pid, _son_yeniden_baslatma
    if _sunucu_pid is None:
        return False
    simdi = time.time()
    if simdi - _son_yeniden_baslatma < 20.0:
        return False
    _son_yeniden_baslatma = simdi
    if log_cb:
        log_cb(T("OpenRGB cihaz bulamadı; sunucu yeniden başlatılıyor "
                 "(MonsterTuning / MONSTERRGBLED açıksa kapatın)",
                 "OpenRGB found no devices; restarting the server "
                 "(close MonsterTuning / MONSTERRGBLED if running)"))
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(_sunucu_pid), "/T", "/F"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW,
                           timeout=6)
        else:
            os.kill(_sunucu_pid, 9)
    except Exception:
        pass
    _sunucu_pid = None
    son = time.time() + 3.0
    while time.time() < son and port_acik():
        time.sleep(0.15)
    return sunucu_hazirla(log_cb=log_cb, zaman_asimi=12.0)


def _monster_ipucu() -> str:
    return T("MonsterTuning / MONSTERRGBLED açıksa kapatın: ASRock LED kontrolcüsünü kilitliyor",
             "If MonsterTuning / MONSTERRGBLED is running, close it: it locks the ASRock LED controller")


# --- arka plan sürücüsü -----------------------------------------------------

class KasaIsik(threading.Thread):
    """Kasa ışıklarını OpenRGB üzerinden süren arka plan iş parçacığı.

    Şeridin canlı rengini (BleKontrol._yayin_rgb) alır; senkron açıksa en son
    rengi Direct modunda kasa LED'lerine yazar. Renk (0,0,0) ya da güç kapalı
    ise cihazı Off moduna alır. İstekler birleştirilir: saniyede en fazla ~16
    yazım yapılır, ara kareler atlanır.
    """

    def __init__(self, log_cb=None, baslangic: dict | None = None):
        super().__init__(daemon=True, name="mrstar-kasa")
        self._log = log_cb or (lambda m: None)
        self._kilit = threading.Lock()
        self._uyan = threading.Event()
        self._dur = False
        self._cikista_kapat = False
        b = baslangic or {}
        self.senkron = bool(b.get("kasa_senkron", True))
        self.kasa_acik = bool(b.get("kasa_acik", True))
        try:
            r, g, bbb = (b.get("kasa_renk") or (255, 190, 110))[:3]
            self._renk = (int(r), int(g), int(bbb))
        except Exception:
            self._renk = (255, 190, 110)
        self._surum = 1          # her istekte artar
        self._durum = {
            "bagli": False, "hazir": False, "metin": "Kasa aranıyor…",
            "cihaz": "", "led": 0, "acik": None, "renk": (0, 0, 0), "yazim": 0,
        }

    # --- arayüz API'si ------------------------------------------------------

    def renk_gonder(self, rgb: tuple[int, int, int]) -> None:
        """Şeridin canlı rengini bildirir; senkron açıksa kasa ışıklarına yansır."""
        r, g, b = int(rgb[0]), int(rgb[1]), int(rgb[2])
        with self._kilit:
            if not self.senkron:
                return
            if (r, g, b) == self._renk:
                return
            self._renk = (r, g, b)
            self._surum += 1
        self._uyan.set()

    def guc_ayarla(self, acik: bool) -> None:
        with self._kilit:
            if bool(acik) == self.kasa_acik:
                return
            self.kasa_acik = bool(acik)
            self._surum += 1
        self._uyan.set()

    def guc_degistir(self) -> bool:
        with self._kilit:
            self.kasa_acik = not self.kasa_acik
            yeni = self.kasa_acik
            self._surum += 1
        self._uyan.set()
        return yeni

    def senkron_ayarla(self, senkron: bool) -> None:
        with self._kilit:
            senkron = bool(senkron)
            if senkron == self.senkron:
                return
            self.senkron = senkron
            self._surum += 1
        self._uyan.set()

    def durum(self) -> dict:
        with self._kilit:
            return dict(self._durum)

    def ayarlar(self) -> dict:
        with self._kilit:
            return {"kasa_senkron": self.senkron, "kasa_acik": self.kasa_acik,
                    "kasa_renk": list(self._renk)}

    def durdur(self, kapat: bool = False, bekle: float = 2.0) -> None:
        with self._kilit:
            self._cikista_kapat = bool(kapat)
        self._dur = True
        self._uyan.set()
        try:
            self.join(timeout=bekle)
        except Exception:
            pass

    # --- iç yardımcılar -----------------------------------------------------

    def _durum_yaz(self, **kw) -> None:
        with self._kilit:
            self._durum.update(kw)

    @staticmethod
    def _mod_bul(cihaz: dict, ad: str) -> dict | None:
        a = ad.lower()
        for m in cihaz.get("modes", []):
            if str(m.get("name", "")).strip().lower() == a:
                return m
        for m in cihaz.get("modes", []):
            if a in str(m.get("name", "")).strip().lower():
                return m
        return None

    def _baglan_ve_cihaz(self) -> tuple[OpenRgbIstemci, dict] | None:
        """OpenRGB sunucusuna bağlanır ve Monster/ASRock kontrolcüsünü seçer."""
        if not port_acik():
            self._durum_yaz(bagli=False, metin="Kasa başlatılıyor…")
            if not sunucu_hazirla(log_cb=self._log):
                self._durum_yaz(bagli=False, metin="OpenRGB yok")
                return None
        ist = OpenRgbIstemci(ad="MR Star Kontrol")
        try:
            ist.baglan(4.0)
            sayi = ist.cihaz_sayisi()
            if sayi < 1:
                # 1) Sunucudan cihazları yeniden taramasını iste (SDK paket 140)
                try:
                    ist.yeniden_tara()
                except Exception:
                    pass
                time.sleep(1.2)
                sayi = ist.cihaz_sayisi()
            if sayi < 1 and _sunucu_pid is not None:
                # 2) Sunucuyu biz başlattıysak (MonsterTuning açıkken başlamış olabilir)
                #    kapatıp yeniden başlat; MonsterTuning kapatıldıysa cihazı bulur.
                ist.kapat()
                if sunucu_yeniden_baslat(log_cb=self._log):
                    ist = OpenRgbIstemci(ad="MR Star Kontrol")
                    ist.baglan(4.0)
                    time.sleep(2.0)
                    sayi = ist.cihaz_sayisi()
            if sayi < 1:
                if _sunucu_pid is not None:
                    self._log(T(f"OpenRGB 0 cihaz buldu — {_monster_ipucu()}",
                                f"OpenRGB found 0 devices — {_monster_ipucu()}"))
                raise OpenRgbHata(T("kontrolcü yok (MonsterTuning / MONSTERRGBLED açıksa kapatın)",
                                    "no controller (close MonsterTuning / MONSTERRGBLED if running)"))
            sec = None
            for i in range(sayi):
                d = ist.cihaz_verisi(i)
                if sec is None:
                    sec = d
                if _CIHAZ_DESENI.search(f"{d['name']} {d['vendor']} {d['description']}"):
                    sec = d
                    break
            if sec is None:
                raise OpenRgbHata("kontrolcü bulunamadı")
            return ist, sec
        except Exception as e:
            ist.kapat()
            self._log(T(f"Kasa ışıkları bağlanamadı: {e}",
                        f"Could not connect to case lights: {e}"))
            metin = "Kontrolcü yok" if ("kontrolcü" in str(e) or "controller" in str(e).lower()) else "OpenRGB yok"
            self._durum_yaz(bagli=False, metin=metin)
            return None

    # --- iş parçacığı gövdesi -----------------------------------------------

    def run(self) -> None:
        istemci: OpenRgbIstemci | None = None
        cihaz: dict | None = None
        direct: dict | None = None
        off: dict | None = None
        direct_taze = False              # Direct modu cihaza yeni yazıldı mı
        aktif_durum: bool | None = None  # cihazda açık mı (None = bilinmiyor)
        uygulanan_surum = 0
        try:
            while not self._dur:
                if istemci is None or cihaz is None:
                    sonuc = self._baglan_ve_cihaz()
                    if sonuc is None:
                        self._uyan.wait(5.0)
                        self._uyan.clear()
                        continue
                    istemci, cihaz = sonuc
                    direct = self._mod_bul(cihaz, "Direct")
                    off = self._mod_bul(cihaz, "Off")
                    aktif_durum = None
                    direct_taze = False
                    uygulanan_surum = 0
                    self._durum_yaz(bagli=True, hazir=True, metin="Bağlı",
                                    cihaz=str(cihaz.get("name", "")),
                                    led=len(cihaz.get("leds", [])))
                    self._log(T(f"Kasa ışıkları bağlandı: {cihaz.get('name')} "
                                f"({len(cihaz.get('leds', []))} LED)",
                                f"Case lights connected: {cihaz.get('name')} "
                                f"({len(cihaz.get('leds', []))} LEDs)"))

                with self._kilit:
                    surum = self._surum
                    senkron = self.senkron
                    kasa_acik = self.kasa_acik
                    renk = self._renk

                if surum != uygulanan_surum:
                    hedef_acik = bool(kasa_acik) and (not senkron or bool(renk[0] or renk[1] or renk[2]))
                    try:
                        if not hedef_acik:
                            if aktif_durum is not False and off is not None:
                                istemci.mod_guncelle(cihaz["id"], {**off, "colors": []})
                                time.sleep(0.05)
                            aktif_durum = False
                            direct_taze = False
                            self._durum_yaz(acik=False, renk=(0, 0, 0))
                        else:
                            if aktif_durum is not True or not direct_taze:
                                if direct is not None:
                                    istemci.mod_guncelle(cihaz["id"], {**direct, "colors": []})
                                    time.sleep(0.16)
                                    direct_taze = True
                            n = max(1, len(cihaz.get("leds", [])))
                            istemci.led_guncelle(cihaz["id"], [renk] * n)
                            aktif_durum = True
                            with self._kilit:
                                self._durum["yazim"] = int(self._durum.get("yazim", 0)) + 1
                            self._durum_yaz(acik=True, renk=tuple(renk))
                        uygulanan_surum = surum
                    except Exception as e:
                        self._log(T(f"Kasa ışığı yazılamadı: {e}",
                                    f"Could not write case light: {e}"))
                        try:
                            istemci.kapat()
                        except Exception:
                            pass
                        istemci, cihaz = None, None
                        self._durum_yaz(bagli=False, metin="Bağlantı koptu", acik=None)
                        self._uyan.wait(1.5)
                        self._uyan.clear()
                        continue
                    # Ara kareleri birleştir: saniyede en fazla ~16 yazım
                    self._uyan.wait(0.06)
                    self._uyan.clear()
                    continue

                self._uyan.wait(0.25)
                self._uyan.clear()
        finally:
            if istemci is not None and cihaz is not None and self._cikista_kapat:
                try:
                    if off is not None and aktif_durum is not False:
                        istemci.mod_guncelle(cihaz["id"], {**off, "colors": []})
                        time.sleep(0.05)
                except Exception:
                    pass
            if istemci is not None:
                istemci.kapat()
