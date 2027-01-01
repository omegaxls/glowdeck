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
                 ad: str = "GlowDeck"):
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
    """OpenRGB SDK sunucusu gerçek el sıkışmayla yanıt veriyor mu?

    Çıplak TCP bağlanıp kapatmak OpenRGB'nin sunucu iş parçacığını bozabiliyor
    ("recv_select failed receiving magic, closing listener"); bu yüzden ORGB
    paketi gönderilip controllerCount yanıtı beklenir.
    """
    try:
        with socket.create_connection((host, port), timeout=ms) as s:
            s.settimeout(max(0.05, ms))
            s.sendall(_paket(TIP["protocolVersion"], struct.pack("<I", PROTOKOL), 0))
            s.sendall(_paket(TIP["controllerCount"], b"", 0))
            baslik = s.recv(16)
            return len(baslik) >= 4 and baslik[:4] == b"ORGB"
    except OSError:
        return False


def _openrgb_pidleri() -> list[int]:
    """Çalışan OpenRGB.exe süreçlerinin PID'lerini döndürür (tasklist)."""
    try:
        r = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq OpenRGB.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, errors="ignore",
            creationflags=CREATE_NO_WINDOW, timeout=6)
    except Exception:
        return []
    pids: list[int] = []
    for satir in (r.stdout or "").splitlines():
        satir = satir.strip()
        if not satir.lower().startswith('"openrgb.exe"'):
            continue
        parcalar = satir.split('","')
        if len(parcalar) >= 2:
            try:
                pids.append(int(parcalar[1].strip('"')))
            except ValueError:
                pass
    return pids


def _port_dinleyen_pid(port: int = OPENRGB_PORT) -> int | None:
    """Portu dinleyen sürecin PID'i (takılmış OpenRGB sunucusunu bulmak için)."""
    try:
        r = subprocess.run(
            ["netstat", "-ano", "-p", "tcp"], capture_output=True, text=True,
            errors="ignore", creationflags=CREATE_NO_WINDOW, timeout=6)
    except Exception:
        return None
    for satir in (r.stdout or "").splitlines():
        parcalar = satir.split()
        if (len(parcalar) >= 5 and parcalar[0].upper() == "TCP"
                and parcalar[1].endswith(f":{port}")
                and parcalar[2] == "0.0.0.0:0"):
            try:
                return int(parcalar[-1])
            except ValueError:
                return None
    return None


def _surec_oldur(pid: int | None) -> None:
    """PID'yi alt süreçleriyle birlikte sessizce sonlandırır."""
    if not pid:
        return
    try:
        subprocess.run(
            ["taskkill", "/PID", str(int(pid)), "/T", "/F"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=CREATE_NO_WINDOW, timeout=8)
    except Exception:
        pass


_sunucu_pid: int | None = None          # bu modülün başlattığı OpenRGB sunucusu
_son_yeniden_baslatma = 0.0
_son_exe_yok_log = 0.0                  # "OpenRGB.exe bulunamadı" logunu 5 dk'da bir yaz
_sunucu_kilit = threading.Lock()     # aynı anda iki sunucu başlatmayı önler
_sunucu_son_deneme = 0.0             # son başlatma denemesi zamanı
_sunucu_bekleme = 0.0                # başarısızlıktan sonra yeni deneme için bekleme (sn)
_SUNUCU_BEKLEME_ILK = 60.0           # ilk bekleme; her başarısızlıkta iki katına çıkar
_SUNUCU_BEKLEME_MAKS = 300.0


def _sunucu_geri_cekilme_ayarla() -> None:
    """Başarısız denemeden sonra artan bekleme süresini kurar."""
    global _sunucu_son_deneme, _sunucu_bekleme
    _sunucu_son_deneme = time.time()
    if _sunucu_bekleme <= 0.0:
        _sunucu_bekleme = _SUNUCU_BEKLEME_ILK
    else:
        _sunucu_bekleme = min(_sunucu_bekleme * 2.0, _SUNUCU_BEKLEME_MAKS)


def sunucu_hazirla(zaman_asimi: float = 18.0, log_cb=None) -> bool:
    """OpenRGB SDK sunucusu (port 6742) kapalıysa penceresiz başlatır (thread-safe)."""
    with _sunucu_kilit:
        if port_acik():
            return True
        return _sunucu_hazirla(zaman_asimi, log_cb)


def _sunucu_hazirla(zaman_asimi: float = 18.0, log_cb=None) -> bool:
    """OpenRGB SDK sunucusunu başlatır (çağıran _sunucu_kilit'i tutar)."""
    global _sunucu_pid, _sunucu_bekleme, _son_exe_yok_log
    if port_acik():
        _sunucu_bekleme = 0.0
        return True
    # Başarısız denemeden sonra hemen yeni OpenRGB.exe başlatma (süreç yığılmasını önler)
    if _sunucu_bekleme > 0.0 and time.time() - _sunucu_son_deneme < _sunucu_bekleme:
        return False
    # Portu dinleyen ama yanıt vermeyen (takılmış) bir OpenRGB sunucusu varsa
    # yenisini başlatmak yerine onu kapatıp temiz başlat.
    dinleyen = _port_dinleyen_pid(OPENRGB_PORT)
    if dinleyen is not None and dinleyen in _openrgb_pidleri():
        if log_cb:
            log_cb(T("OpenRGB sunucusu yanıt vermiyor; yeniden başlatılıyor",
                     "OpenRGB server is not responding; restarting it"))
        _surec_oldur(dinleyen)
        if _sunucu_pid == dinleyen:
            _sunucu_pid = None
        son = time.time() + 3.0
        while time.time() < son and _port_dinleyen_pid(OPENRGB_PORT) is not None:
            time.sleep(0.1)
        if port_acik():
            _sunucu_bekleme = 0.0
            return True
    exe = openrgb_yolu()
    if exe is None:
        simdi = time.time()
        if log_cb and simdi - _son_exe_yok_log > 300.0:
            _son_exe_yok_log = simdi
            log_cb(T("OpenRGB.exe bulunamadı (kasa ışıkları için)",
                     "OpenRGB.exe not found (needed for case lights)"))
        _sunucu_geri_cekilme_ayarla()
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
        _sunucu_geri_cekilme_ayarla()
        return False
    son = time.time() + zaman_asimi
    while time.time() < son:
        time.sleep(0.25)
        if port_acik():
            _sunucu_bekleme = 0.0
            return True
        if proc.poll() is not None:
            break
    # Zaman aşımı / erken çıkış: başlattığımız OpenRGB.exe'yi bırakma (süreç birikmesini önle)
    _surec_oldur(proc.pid)
    try:
        proc.wait(timeout=2)
    except Exception:
        pass
    _sunucu_pid = None
    _sunucu_geri_cekilme_ayarla()
    if log_cb:
        log_cb(T("OpenRGB sunucusu başlatılamadı; OpenRGB.exe kapatıldı, birazdan yeniden denenecek",
                 "Could not start OpenRGB server; OpenRGB.exe was closed, will retry shortly"))
    return False


def sunucu_yeniden_baslat(log_cb=None) -> bool:
    """Bu modülün başlattığı OpenRGB sunucusunu kapatıp yeniden başlatır.

    MonsterTuning / MONSTERRGBLED açıkken başlatılan OpenRGB 0 cihaz bulur;
    MonsterTuning sonradan kapatılsa bile cihazları kendiliğinden bulmaz.
    Yalnızca bizim başlattığımız sunucu için çalışır ve 20 saniyede en fazla bir kez.
    """
    global _sunucu_pid, _son_yeniden_baslatma, _sunucu_bekleme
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
    _surec_oldur(_sunucu_pid)
    _sunucu_pid = None
    son = time.time() + 3.0
    while time.time() < son and _port_dinleyen_pid(OPENRGB_PORT) is not None:
        time.sleep(0.15)
    _sunucu_bekleme = 0.0
    return sunucu_hazirla(log_cb=log_cb, zaman_asimi=12.0)


def _monster_ipucu() -> str:
    return T("MonsterTuning / MONSTERRGBLED açıksa kapatın: ASRock LED kontrolcüsünü kilitliyor",
             "If MonsterTuning / MONSTERRGBLED is running, close it: it locks the ASRock LED controller")


# --- cihaz sınıflandırma / seçim ---------------------------------------------

_KLAVYE_DESENI = re.compile(
    r"keyboard|keychron|blackwidow|huntsman|cynosa|ornata|tartarus|"
    r"corsair k\d|\bk(60|65|70|95|100)\b|strafe|"
    r"apex( pro|\b)|alloy|wooting|ducky|anne pro|gmmk|akko|"
    r"\bg(510|512|513|515|815|910|915)\b|\bg pro x tkl\b|\bpro x tkl\b|"
    r"rog (azoth|falchion|strix|scope)|\baula\b|redragon|kumara|"
    r"magic refiner|\bhavit\b|\brampage\b|gamepower|game booster|"
    r"steelseries apex|razer keyboard|keycap",
    re.IGNORECASE,
)

_FARE_DESENI = re.compile(
    r"mouse|deathadder|basilisk|viper|naga|mamba|orochi|"
    r"corsair (scimitar|dark core|m65|harpoon|glaive|nightsword|ironclaw|katar|sabre)|"
    r"logitech g\d{3}|\bg pro\b|superlight|glorious model|model [od]\b|"
    r"steelseries rival|aerox|sensei|hyperx pulsefire|pulsefire|"
    r"\bg502\b|\bg402\b|\bg203\b|\bg305\b|\bg703\b|\bg903\b|gpx|fnatic|finalmouse|"
    r"pwnage|keychron m\d|attack shark|ajazz",
    re.IGNORECASE,
)


def _rgb_temizle(deger, varsayilan=(255, 190, 110)) -> tuple[int, int, int]:
    try:
        r, g, b = (int(deger[0]), int(deger[1]), int(deger[2]))
        return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    except Exception:
        return varsayilan


def _cihaz_metni(cihaz: dict) -> str:
    return f"{cihaz.get('name', '')} {cihaz.get('vendor', '')} {cihaz.get('description', '')}"


def cihaz_rol_tahmini(cihaz: dict) -> str:
    """OpenRGB cihaz adına göre rol tahmini: keyboard / mouse / case."""
    ad = f"{cihaz.get('name', '')} {cihaz.get('description', '')}"
    if _KLAVYE_DESENI.search(ad):
        return "keyboard"
    if _FARE_DESENI.search(ad):
        return "mouse"
    return "case"


def _secim_parcalari(secim) -> list[str]:
    return [p.strip().lower() for p in re.split(r"[,;|]", str(secim or "")) if p.strip()]


def _direct_var(cihaz: dict) -> bool:
    return any(str(m.get("name", "")).strip().lower() == "direct"
               for m in (cihaz.get("modes") or []))


def rolleri_sec(cihazlar: list[dict], secimler: dict | None = None) -> dict[str, list[dict]]:
    """OpenRGB cihazlarını rollere dağıtır (case / keyboard / mouse).

    secimler: {"case": "...", "keyboard": "...", "mouse": "..."} — cihaz adında aranan
    parçalar (virgül/noktalı virgülle ayrılır); "case" için "*" = atanmamış tüm cihazlar.
    Boş bırakılan roller otomatik seçilir: klavye/fare ad ipuçlarından, kasa önce
    Monster/ASRock/Polychrome eşleşmesinden, yoksa ilk Direct destekli cihazdan.
    """
    secimler = secimler or {}
    sec = {r: str(secimler.get(r) or "").strip() for r in ("case", "keyboard", "mouse")}
    sonuc: dict[str, list[dict]] = {"case": [], "keyboard": [], "mouse": []}
    alinan: set[int] = set()

    # 1) Açık seçimler (klavye/fare önce, kasa sonra)
    for rol in ("keyboard", "mouse"):
        if not sec[rol]:
            continue
        parcalar = _secim_parcalari(sec[rol])
        for d in cihazlar:
            if d.get("id") in alinan:
                continue
            metin = _cihaz_metni(d).lower()
            if "*" in parcalar or any(p in metin for p in parcalar):
                sonuc[rol].append(d)
                alinan.add(d.get("id"))
    kasa_parcalar = _secim_parcalari(sec["case"])
    kasa_hepsi = "*" in kasa_parcalar
    if kasa_parcalar and not kasa_hepsi:
        for d in cihazlar:
            if d.get("id") in alinan:
                continue
            metin = _cihaz_metni(d).lower()
            if any(p in metin for p in kasa_parcalar):
                sonuc["case"].append(d)
                alinan.add(d.get("id"))

    # 2) Otomatik klavye / fare (ad ipuçları)
    for rol in ("keyboard", "mouse"):
        if sec[rol]:
            continue
        for d in cihazlar:
            if d.get("id") in alinan:
                continue
            if cihaz_rol_tahmini(d) == rol:
                sonuc[rol].append(d)
                alinan.add(d.get("id"))

    # 3) Kasa: "*" = kalan tüm cihazlar; boşsa otomatik seçim
    if kasa_hepsi:
        for d in cihazlar:
            if d.get("id") not in alinan:
                sonuc["case"].append(d)
                alinan.add(d.get("id"))
    if not sec["case"] and not sonuc["case"]:
        for d in cihazlar:
            if d.get("id") in alinan:
                continue
            if _CIHAZ_DESENI.search(_cihaz_metni(d)):
                sonuc["case"].append(d)
                alinan.add(d.get("id"))
                break
        if not sonuc["case"]:
            kalan = [d for d in cihazlar
                     if d.get("id") not in alinan and cihaz_rol_tahmini(d) == "case"]
            if not kalan:
                kalan = [d for d in cihazlar if d.get("id") not in alinan]
            if kalan:
                kalan.sort(key=lambda d: 0 if _direct_var(d) else 1)
                sonuc["case"].append(kalan[0])
                alinan.add(kalan[0].get("id"))
    return sonuc


def openrgb_cihazlari_listele(log_cb=None, zaman_asimi: float = 18.0) -> list[dict]:
    """OpenRGB sunucusundaki tüm cihazları döndürür (gerekirse sunucuyu başlatır)."""
    if not port_acik():
        if not sunucu_hazirla(zaman_asimi=zaman_asimi, log_cb=log_cb):
            raise OpenRgbHata("OpenRGB yok")
    ist = OpenRgbIstemci(ad="GlowDeck")
    try:
        ist.baglan(4.0)
        sayi = ist.cihaz_sayisi()
        if sayi < 1:
            try:
                ist.yeniden_tara()
            except Exception:
                pass
            time.sleep(1.0)
            sayi = ist.cihaz_sayisi()
        return [ist.cihaz_verisi(i) for i in range(sayi)]
    finally:
        try:
            ist.kapat()
        except Exception:
            pass


# --- arka plan sürücüsü -----------------------------------------------------

class OpenRgbIsik(threading.Thread):
    """OpenRGB üzerinden bir veya birkaç cihazı şeridin rengine eşler.

    rol: "case" (kasa), "keyboard" (klavye), "mouse" (fare).
    secimler: {"case": "...", "keyboard": "...", "mouse": "..."} — OpenRGB cihaz adı
    parçaları; "case" için "*" = atanmamış tüm cihazlar; boş = otomatik seçim.
    """

    def __init__(self, log_cb=None, baslangic: dict | None = None, rol: str = "case",
                 secim: str = "", secimler: dict | None = None):
        rol = rol if rol in ("case", "keyboard", "mouse") else "case"
        super().__init__(daemon=True, name=f"glowdeck-openrgb-{rol}")
        self.rol = rol
        self._log = log_cb or (lambda m: None)
        self._kilit = threading.Lock()
        self._uyan = threading.Event()
        self._dur = False
        self._cikista_kapat = False
        b = baslangic or {}
        self.senkron = bool(b.get("senkron", b.get(f"{rol}_senkron", True)))
        self.kasa_acik = bool(b.get("kasa_acik", True))
        if b.get("renk") is not None:
            ham_renk = b.get("renk")
        else:
            ham_renk = (b.get("kasa_renk") if rol == "case" else
                        b.get("klavye_renk") if rol == "keyboard" else b.get("fare_renk"))
        self._renk = _rgb_temizle(ham_renk, (255, 190, 110))
        self._secimler = {"case": "", "keyboard": "", "mouse": ""}
        if isinstance(secimler, dict):
            for r in self._secimler:
                self._secimler[r] = str(secimler.get(r) or "").strip()
        if secim:
            self._secimler[rol] = str(secim).strip()
        self._surum = 1
        self._son_log = ""
        self._son_log_zaman = 0.0
        gorunen_ad = {"case": "Kasa", "keyboard": "Klavye", "mouse": "Fare"}[rol]
        self._durum = {
            "bagli": False, "hazir": False, "metin": f"{gorunen_ad} aranıyor…",
            "cihaz": "", "led": 0, "acik": None, "renk": (0, 0, 0), "yazim": 0,
        }

    # --- arayüz API'si ------------------------------------------------------

    def renk_gonder(self, rgb) -> None:
        """Şeridin canlı rengini bildirir; senkron açıksa cihazlara yansır."""
        r, g, b = _rgb_temizle(rgb, (0, 0, 0))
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
            return {"senkron": self.senkron, "acik": self.kasa_acik,
                    "renk": list(self._renk)}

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

    def _log_throttle(self, mesaj: str, bekle: float = 120.0) -> None:
        simdi = time.time()
        if mesaj == self._son_log and simdi - self._son_log_zaman < bekle:
            return
        self._son_log = mesaj
        self._son_log_zaman = simdi
        self._log(mesaj)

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

    def _baglan(self) -> tuple[OpenRgbIstemci, list[dict]] | None:
        """OpenRGB'ye bağlanır, bu rol için seçilen cihazları döndürür."""
        if not port_acik():
            if self.rol == "case":
                self._durum_yaz(bagli=False, metin="Kasa başlatılıyor…")
            log_cb = self._log if (self.rol == "case" or self._secimler[self.rol]) else None
            if not sunucu_hazirla(log_cb=log_cb):
                self._durum_yaz(bagli=False, hazir=False, metin="OpenRGB yok")
                return None
        ist = OpenRgbIstemci(ad="GlowDeck")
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
            if sayi < 1 and self.rol == "case" and _sunucu_pid is not None:
                # 2) Sunucuyu biz başlattıysak (MonsterTuning açıkken başlamış olabilir)
                #    kapatıp yeniden başlat; MonsterTuning kapatıldıysa cihazı bulur.
                ist.kapat()
                if sunucu_yeniden_baslat(log_cb=self._log):
                    ist = OpenRgbIstemci(ad="GlowDeck")
                    ist.baglan(4.0)
                    time.sleep(2.0)
                    sayi = ist.cihaz_sayisi()
            if sayi < 1:
                if self.rol == "case":
                    if _sunucu_pid is not None:
                        self._log_throttle(T(f"OpenRGB 0 cihaz buldu — {_monster_ipucu()}",
                                             f"OpenRGB found 0 devices — {_monster_ipucu()}"))
                    raise OpenRgbHata(
                        T("kontrolcü yok (MonsterTuning / MONSTERRGBLED açıksa kapatın)",
                          "no controller (close MonsterTuning / MONSTERRGBLED if running)"))
                ist.kapat()
                self._durum_yaz(bagli=False, hazir=False, metin="OpenRGB'de cihaz yok")
                return None
            liste = [ist.cihaz_verisi(i) for i in range(sayi)]
            roller = rolleri_sec(liste, self._secimler)
            secili = roller.get(self.rol, [])
            if not secili:
                ist.kapat()
                if self.rol == "case":
                    self._durum_yaz(bagli=False, hazir=False, metin="Kontrolcü yok")
                    self._log_throttle(T("Kasa ışıkları: OpenRGB'de uygun cihaz bulunamadı",
                                         "Case lights: no matching device in OpenRGB"))
                else:
                    ad_tr = "Klavye" if self.rol == "keyboard" else "Fare"
                    ad_en = "Keyboard" if self.rol == "keyboard" else "Mouse"
                    self._durum_yaz(bagli=False, hazir=False, metin=f"{ad_tr} aranıyor…")
                    if self._secimler[self.rol]:
                        self._log_throttle(
                            T(f"{ad_tr} ışıkları: OpenRGB'de '{self._secimler[self.rol]}' bulunamadı",
                              f"{ad_en} lights: '{self._secimler[self.rol]}' not found in OpenRGB"))
                return None
            return ist, secili
        except Exception as e:
            try:
                ist.kapat()
            except Exception:
                pass
            if self.rol == "case" or self._secimler[self.rol]:
                ad_tr = {"case": "Kasa", "keyboard": "Klavye", "mouse": "Fare"}[self.rol]
                ad_en = {"case": "Case", "keyboard": "Keyboard", "mouse": "Mouse"}[self.rol]
                self._log_throttle(T(f"{ad_tr} ışıkları bağlanamadı: {e}",
                                     f"Could not connect {ad_en.lower()} lights: {e}"))
            metin = ("Kontrolcü yok"
                     if ("kontrolcü" in str(e) or "controller" in str(e).lower())
                     else "OpenRGB yok")
            self._durum_yaz(bagli=False, hazir=False, metin=metin)
            return None

    # --- iş parçacığı gövdesi -----------------------------------------------

    def run(self) -> None:
        istemci: OpenRgbIstemci | None = None
        durumlar: list[dict] = []
        uygulanan_surum = 0
        ad_tr = {"case": "Kasa", "keyboard": "Klavye", "mouse": "Fare"}[self.rol]
        ad_en = {"case": "Case", "keyboard": "Keyboard", "mouse": "Mouse"}[self.rol]
        try:
            while not self._dur:
                if istemci is None or not durumlar:
                    sonuc = self._baglan()
                    if sonuc is None:
                        self._uyan.wait(5.0)
                        self._uyan.clear()
                        continue
                    istemci, cihazlar = sonuc
                    durumlar = [{
                        "cihaz": d,
                        "direct": self._mod_bul(d, "Direct"),
                        "off": self._mod_bul(d, "Off"),
                        "aktif": None,
                        "direct_taze": False,
                    } for d in cihazlar]
                    uygulanan_surum = 0
                    adlar = ", ".join(str(d.get("name", "")) for d in cihazlar)
                    led = sum(len(d.get("leds", [])) for d in cihazlar)
                    self._durum_yaz(bagli=True, hazir=True, metin="Bağlı",
                                    cihaz=adlar, led=led)
                    self._log(T(f"{ad_tr} ışıkları bağlandı (OpenRGB): {adlar} ({led} LED)",
                                f"{ad_en} lights connected (OpenRGB): {adlar} ({led} LEDs)"))

                with self._kilit:
                    surum = self._surum
                    senkron = self.senkron
                    kasa_acik = self.kasa_acik
                    renk = self._renk

                if self.rol != "case" and not senkron:
                    self._uyan.wait(0.25)
                    self._uyan.clear()
                    continue

                if surum != uygulanan_surum:
                    renk_acik = bool(renk[0] or renk[1] or renk[2])
                    if self.rol == "case":
                        hedef_acik = bool(kasa_acik) and (not senkron or renk_acik)
                    else:
                        hedef_acik = renk_acik
                    try:
                        for st in durumlar:
                            cihaz = st["cihaz"]
                            cid = cihaz["id"]
                            n = max(1, len(cihaz.get("leds", [])))
                            if not hedef_acik:
                                if st["off"] is not None:
                                    if st["aktif"] is not False:
                                        istemci.mod_guncelle(cid, {**st["off"], "colors": []})
                                        time.sleep(0.03)
                                else:
                                    # Off modu yoksa Direct modda siyah yaz
                                    if st["aktif"] is not False:
                                        if st["direct"] is not None:
                                            istemci.mod_guncelle(cid, {**st["direct"], "colors": []})
                                            time.sleep(0.05)
                                        istemci.led_guncelle(cid, [(0, 0, 0)] * n)
                                st["aktif"] = False
                                st["direct_taze"] = False
                            else:
                                if st["aktif"] is not True or not st["direct_taze"]:
                                    if st["direct"] is not None:
                                        istemci.mod_guncelle(cid, {**st["direct"], "colors": []})
                                        time.sleep(0.05)
                                        st["direct_taze"] = True
                                istemci.led_guncelle(cid, [tuple(renk)] * n)
                                st["aktif"] = True
                        uygulanan_surum = surum
                        with self._kilit:
                            self._durum["yazim"] = int(self._durum.get("yazim", 0)) + 1
                        self._durum_yaz(acik=hedef_acik,
                                        renk=tuple(renk) if hedef_acik else (0, 0, 0))
                    except Exception as e:
                        self._log_throttle(T(f"{ad_tr} ışığı yazılamadı (OpenRGB): {e}",
                                             f"Could not write {ad_en.lower()} light (OpenRGB): {e}"),
                                           bekle=30.0)
                        try:
                            istemci.kapat()
                        except Exception:
                            pass
                        istemci, durumlar = None, []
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
            if istemci is not None and durumlar and self._cikista_kapat:
                try:
                    for st in durumlar:
                        cihaz = st["cihaz"]
                        if st["off"] is not None and st["aktif"] is not False:
                            istemci.mod_guncelle(cihaz["id"], {**st["off"], "colors": []})
                            time.sleep(0.03)
                        elif st["off"] is None and st["aktif"] is not False:
                            n = max(1, len(cihaz.get("leds", [])))
                            if st["direct"] is not None:
                                istemci.mod_guncelle(cihaz["id"], {**st["direct"], "colors": []})
                            istemci.led_guncelle(cihaz["id"], [(0, 0, 0)] * n)
                except Exception:
                    pass
            if istemci is not None:
                try:
                    istemci.kapat()
                except Exception:
                    pass


class KasaIsik(OpenRgbIsik):
    """Kasa ışıkları (OpenRGB). Eski KasaIsik API'si korunur."""

    def __init__(self, log_cb=None, baslangic: dict | None = None):
        b = baslangic or {}
        secimler = b.get("openrgb_secimler") if isinstance(b.get("openrgb_secimler"), dict) else None
        super().__init__(log_cb=log_cb, baslangic=b, rol="case",
                         secim=str(b.get("openrgb_case_device") or ""), secimler=secimler)

    def ayarlar(self) -> dict:
        with self._kilit:
            return {"kasa_senkron": self.senkron, "kasa_acik": self.kasa_acik,
                    "kasa_renk": list(self._renk)}
