"""Çevre birimi ışıkları — AJAZZ AK820 Pro (klavye) ve Pusat Ghost Pro (fare).

İki cihaz da HID üzerinden (hidapi) sürülür; şeridin canlı rengini alıp kendi
LED'lerine yazar. OpenRGB bu iki cihazı tanımadığı için protokoller doğrudan
uygulanır:

Klavye (AJAZZ AK820 Pro):
  - 2.4G alıcı 0C45:FDFD, usage page FF60, interface 3: 32 baytlık çerçeve
    [order=05][len=16][chunk=0][ilk 14 bayt + AA 55][sıfırlar][checksum].
    Alıcı ilk 3 baytı yankılayarak onaylar.
  - Kablolu 0C45:8009 / 0C45:800A, usage page FF13, interface 3: 64 baytlık
    feature report; BEGIN(18), LIGHTING(13), veri, COMMIT(02). SAVE(F0)
    gönderilmez; böylece canlı senkronda flash'a sürekli yazılmaz.

Fare (Pusat Ghost Pro, CompX 3554:F512/F511):
  - usage page FF02, usage 0002: 17 baytlık paket
    [08][cmd][00][addr hi][addr lo][len][veri 10][checksum].
  - 0xA0 LED çubuğu: [mode=03][r][g][b][speed][brightness][ck]; 0xA7 enable.
  - Fare ayarları kalıcı bellekte (flash) tutulur; bu yüzden renk yalnızca
    belirgin değiştiğinde ve en fazla FARE_MIN_ARALIK saniyede bir yazılır.

Kullanım:
    cevre = CevreIsik(log_cb=print, baslangic={"klavye_senkron": True, "fare_senkron": True})
    cevre.start()
    cevre.renk_gonder((255, 160, 24))
    cevre.senkron_ayarla(klavye=True, fare=False)
    cevre.durdur(kapat=True)      # çıkışta ışıkları söndür
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

try:
    import case_lights as _openrgb
except Exception:
    _openrgb = None

try:
    from languages import T
except Exception:  # tek başına kullanımda dil desteği zorunlu değil
    def T(tr, en=None):
        return tr

if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
YEDEK_DOSYA = ROOT / "peripheral-backup.json"

# --- klavye kimlikleri / sabitleri ------------------------------------------
KLAVYE_VID = 0x0C45
KLAVYE_DONGLE_PID = 0xFDFD
KLAVYE_KABLO_PIDLER = (0x8009, 0x800A)
KLAVYE_RF_UP = 0xFF60
KLAVYE_KABLO_UP = 0xFF13

KLAVYE_EFEKT_KAPALI = 0x00
KLAVYE_EFEKT_SABIT = 0x01
KLAVYE_RF_LIGHTING = 0x05
KLAVYE_RF_CERCEVE = 32
KLAVYE_RF_VERI = 16

KOMUT_BEGIN = 0x18
KOMUT_COMMIT = 0x02
KOMUT_LIGHTING = 0x13
KOMUT_SAVE = 0xF0
KABLO_BEKLEME = 0.035      # resmi sürücü komut öncesi/sonrası 35 ms bekler

# --- fare kimlikleri / sabitleri ---------------------------------------------
FARE_VID = 0x3554
FARE_PID = 0xF512
# Aynı CompX protokolünü kullanan iki ürün kimliği: F512 ve F511 (bağlantı/firmware moduna göre değişir)
FARE_PIDLER = (0xF512, 0xF511)
FARE_UP = 0xFF02
FARE_US = 0x0002

FARE_CMD_OKU = 0x08
FARE_CMD_YAZ = 0x07
FARE_LED_ADDR = 0xA0
FARE_LED_ENABLE = 0xA7
FARE_LED_MOD_SABIT = 0x03
FARE_MIN_ARALIK = 3.0      # saniye: flash aşınmasını önlemek için en sık yazım
FARE_ESIK = 12             # en az bu kadar RGB farkı yoksa yeniden yazma


def _hid_al():
    try:
        import hid  # hidapi
        return hid
    except Exception:
        return None


def _rgb_temizle(deger, varsayilan=(255, 190, 110)) -> tuple[int, int, int]:
    try:
        r, g, b = (int(deger[0]), int(deger[1]), int(deger[2]))
        return (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
    except Exception:
        return varsayilan


def _renk_farki(a, b) -> int:
    if a is None or b is None:
        return 255
    return max(abs(int(a[0]) - int(b[0])), abs(int(a[1]) - int(b[1])),
               abs(int(a[2]) - int(b[2])))


# --- klavye paketleri ---------------------------------------------------------

def klavye_isik_paketi(rgb, parlaklik: int = 5) -> bytes:
    """64 baytlık lighting paketi: renk (0,0,0) ise efekt Kapalı, değilse Sabit."""
    r, g, b = _rgb_temizle(rgb, (0, 0, 0))
    p = bytearray(64)
    if r or g or b:
        p[0] = KLAVYE_EFEKT_SABIT
        p[1], p[2], p[3] = r, g, b
        p[8] = 0                                   # gökkuşağı kapalı
        p[9] = max(0, min(5, int(parlaklik)))      # parlaklık 0-5
        p[10] = 0                                  # hız (sabit renkte kullanılmaz)
        p[11] = 0
    else:
        p[0] = KLAVYE_EFEKT_KAPALI
    p[14] = 0xAA
    p[15] = 0x55
    return bytes(p)


def klavye_rf_cercevesi(rgb) -> bytes:
    """2.4G alıcı için 32 baytlık çerçeve (order 05 = lighting)."""
    paket = klavye_isik_paketi(rgb)
    kisa = paket[:14] + b"\xAA\x55"
    f = bytearray(KLAVYE_RF_CERCEVE)
    f[0] = KLAVYE_RF_LIGHTING
    f[1] = len(kisa)
    f[2] = 0
    f[3:3 + len(kisa)] = kisa
    f[31] = sum(f[:31]) & 0xFF
    return bytes(f)


def klavye_kablo_komutu(cmd: int, arg: int = 0, sayi: int = 0) -> bytes:
    """64 baytlık kontrol paketi: [04][cmd][arg][0...][8..9=count LE]."""
    p = bytearray(64)
    p[0] = 0x04
    p[1] = cmd & 0xFF
    p[2] = arg & 0xFF
    p[8] = sayi & 0xFF
    p[9] = (sayi >> 8) & 0xFF
    return bytes(p)


# --- fare paketleri -----------------------------------------------------------

def fare_paketi(cmd: int, addr: int = 0, veri: bytes = b"", uzunluk: int | None = None) -> bytes:
    """17 baytlık CompX paketi; son bayt (0x55 - toplam) & 0xFF."""
    p = bytearray(17)
    p[0] = 0x08
    p[1] = cmd & 0xFF
    p[3] = (addr >> 8) & 0xFF
    p[4] = addr & 0xFF
    p[5] = len(veri) if uzunluk is None else uzunluk
    p[6:6 + len(veri)] = veri[:10]
    p[16] = (0x55 - sum(p[:16])) & 0xFF
    return bytes(p)


def fare_led_grubu(rgb, hiz: int = 7, parlaklik: int = 9) -> bytes:
    """0xA0 LED çubuğu grubu (7 bayt, son bayt kontrol baytı): mode, r, g, b, hız, parlaklık, ck."""
    r, g, b = _rgb_temizle(rgb, (0, 0, 0))
    govde = [FARE_LED_MOD_SABIT, r, g, b, int(hiz) & 0xFF, int(parlaklik) & 0xFF]
    ck = (0x55 - sum(govde)) & 0xFF
    return bytes(govde + [ck])


# --- klavye sürücüsü ----------------------------------------------------------

class KlavyeIsik(threading.Thread):
    """AJAZZ AK820 Pro ışıklarını şeridin rengine eşler (2.4G alıcı veya kablo)."""

    MIN_ARALIK = 0.08          # saniyede en fazla ~12 yazım (ara kareler birleşir)

    def __init__(self, log_cb=None, baslangic: dict | None = None):
        super().__init__(daemon=True, name="glowdeck-klavye")
        self._log = log_cb or (lambda m: None)
        self._kilit = threading.Lock()
        self._uyan = threading.Event()
        self._dur = False
        self._cikista_kapat = False
        b = baslangic or {}
        self.senkron = bool(b.get("klavye_senkron", True))
        self._renk = _rgb_temizle(b.get("renk") or b.get("klavye_renk"), (255, 190, 110))
        self._surum = 1
        self._durum = {
            "bagli": False, "hazir": False, "metin": "Klavye aranıyor…",
            "acik": None, "renk": (0, 0, 0), "yazim": 0, "yol": "",
        }

    # --- arayüz API'si ------------------------------------------------------

    def renk_gonder(self, rgb) -> None:
        renk = _rgb_temizle(rgb, (0, 0, 0))
        with self._kilit:
            if not self.senkron:
                return
            if renk == self._renk:
                return
            self._renk = renk
            self._surum += 1
        self._uyan.set()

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
            return {"klavye_senkron": self.senkron, "klavye_renk": list(self._renk)}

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

    def _bekle(self, sure: float) -> None:
        """_uyan olayından etkilenmeyen bekleme (temadan gelen renkler uyandırmasın)."""
        son = time.time() + sure
        while not self._dur and time.time() < son:
            time.sleep(min(0.05, max(0.0, son - time.time())))

    def _ac(self):
        """Uygun klavyeyi bulur: (hid cihazı, 'rf' | 'kablo') veya None."""
        hid = _hid_al()
        if hid is None:
            return None
        try:
            liste = hid.enumerate()
        except Exception:
            return None
        rf = [d for d in liste if d.get("vendor_id") == KLAVYE_VID
              and d.get("product_id") == KLAVYE_DONGLE_PID and d.get("usage_page") == KLAVYE_RF_UP]
        # interface 3 cevap verir; 4 yankı vermez
        rf.sort(key=lambda d: 0 if d.get("interface_number") == 3 else 1)
        kablo = [d for d in liste if d.get("vendor_id") == KLAVYE_VID
                 and d.get("product_id") in KLAVYE_KABLO_PIDLER
                 and d.get("usage_page") == KLAVYE_KABLO_UP]
        kablo.sort(key=lambda d: 0 if d.get("interface_number") == 3 else 1)
        for d, yol in [(d, "rf") for d in rf[:1]] + [(d, "kablo") for d in kablo[:1]]:
            dev = hid.device()
            try:
                dev.open_path(d["path"])
                return dev, yol
            except Exception:
                try:
                    dev.close()
                except Exception:
                    pass
        return None

    def _rf_gonder(self, dev, cerceve: bytes) -> bool:
        yaz = b"\x00" + cerceve
        for _deneme in range(3):
            try:
                dev.write(yaz)
            except Exception:
                return False
            for _ in range(10):
                try:
                    yanit = dev.read(64, timeout_ms=15)
                except Exception:
                    yanit = None
                if yanit and len(yanit) >= 3 and bytes(yanit[:3]) == cerceve[:3]:
                    return True
        return False

    def _kablo_komut(self, dev, paket: bytes) -> bytes | None:
        time.sleep(KABLO_BEKLEME)
        try:
            dev.send_feature_report(b"\x00" + paket)
        except Exception:
            return None
        time.sleep(KABLO_BEKLEME)
        try:
            return bytes(dev.get_feature_report(0, 65))
        except Exception:
            return b""

    def _kablo_gonder(self, dev, rgb) -> bool:
        paket = klavye_isik_paketi(rgb)
        for _deneme in range(2):
            if self._kablo_komut(dev, klavye_kablo_komutu(KOMUT_BEGIN, 0, 1)) is None:
                return False
            if self._kablo_komut(dev, klavye_kablo_komutu(KOMUT_LIGHTING, 0, 1)) is None:
                return False
            time.sleep(KABLO_BEKLEME)
            try:
                dev.send_feature_report(b"\x00" + paket)
            except Exception:
                return False
            yanit = self._kablo_komut(dev, klavye_kablo_komutu(KOMUT_COMMIT, 0, 0))
            if yanit is None:
                return False
            # COMMIT yanıtı (report ID dahil) 5-6. baytlarda 16-bit toplamı verir
            if len(yanit) >= 7:
                gelen = int.from_bytes(yanit[5:7], "little")
                if gelen == (sum(paket) & 0xFFFF):
                    return True
            else:
                return True
        return False

    def _gonder(self, dev, yol: str, rgb) -> bool:
        if yol == "kablo":
            return self._kablo_gonder(dev, rgb)
        return self._rf_gonder(dev, klavye_rf_cercevesi(rgb))

    # --- iş parçacığı gövdesi -----------------------------------------------

    def run(self) -> None:
        dev = None
        yol = ""
        uygulanan_surum = 0
        hata_bildirildi = False
        yeni_baglanti = False
        son_hata_log = 0.0
        try:
            while not self._dur:
                if dev is None:
                    sonuc = self._ac()
                    if sonuc is None:
                        self._durum_yaz(bagli=False, hazir=False, metin="Klavye aranıyor…", yol="")
                        self._bekle(3.0)
                        continue
                    dev, yol = sonuc
                    uygulanan_surum = 0
                    hata_bildirildi = False
                    yeni_baglanti = True
                    self._durum_yaz(bagli=True, hazir=True, metin="Bağlı", yol=yol)

                with self._kilit:
                    surum = self._surum
                    senkron = self.senkron
                    renk = self._renk

                if not senkron or surum == uygulanan_surum:
                    self._uyan.wait(0.25)
                    self._uyan.clear()
                    continue

                try:
                    tamam = self._gonder(dev, yol, renk)
                    if not tamam:
                        raise RuntimeError("klavye yanıt vermedi")
                    uygulanan_surum = surum
                    if yeni_baglanti:
                        yeni_baglanti = False
                        self._log(T(f"Klavye ışıkları bağlandı: AJAZZ AK820 Pro ({'2.4G' if yol == 'rf' else 'kablo'})",
                                    f"Keyboard lights connected: AJAZZ AK820 Pro ({'2.4G' if yol == 'rf' else 'cable'})"))
                    with self._kilit:
                        self._durum["yazim"] = int(self._durum.get("yazim", 0)) + 1
                    self._durum_yaz(acik=bool(renk[0] or renk[1] or renk[2]), renk=tuple(renk))
                except Exception as e:
                    # Klavye uykudayken 3,5 sn'de bir yeniden denenir; log 60 sn'de bir yazılır.
                    simdi = time.monotonic()
                    if not hata_bildirildi or simdi - son_hata_log >= 60.0:
                        hata_bildirildi = True
                        son_hata_log = simdi
                        self._log(T(f"Klavye ışığı yazılamadı ({e}); klavye uyuyor olabilir, yeniden denenecek",
                                    f"Could not write keyboard light ({e}); the keyboard may be asleep, will retry"))
                    try:
                        dev.close()
                    except Exception:
                        pass
                    dev, yol = None, ""
                    self._durum_yaz(bagli=False, metin="Klavye yanıt vermiyor", acik=None)
                    self._bekle(3.0)
                    continue

                # Ara kareleri birleştir: yazımlar arası en az MIN_ARALIK
                self._uyan.wait(self.MIN_ARALIK)
                self._uyan.clear()
        finally:
            if dev is not None:
                if self._cikista_kapat:
                    try:
                        self._gonder(dev, yol, (0, 0, 0))
                    except Exception:
                        pass
                try:
                    dev.close()
                except Exception:
                    pass


# --- fare sürücüsü ------------------------------------------------------------

class FareIsik(threading.Thread):
    """Pusat Ghost Pro LED çubuğunu şeridin rengine eşler (CompX HID, 3554:F512/F511)."""

    MIN_ARALIK = FARE_MIN_ARALIK
    ESIK = FARE_ESIK

    def __init__(self, log_cb=None, baslangic: dict | None = None, yedek_yolu: Path | None = None):
        super().__init__(daemon=True, name="glowdeck-fare")
        self._log = log_cb or (lambda m: None)
        self._kilit = threading.Lock()
        self._uyan = threading.Event()
        self._dur = False
        self._cikista_kapat = False
        b = baslangic or {}
        self.senkron = bool(b.get("fare_senkron", True))
        self._renk = _rgb_temizle(b.get("renk") or b.get("fare_renk"), (255, 190, 110))
        self._surum = 1
        self._yedek_yolu = Path(yedek_yolu) if yedek_yolu else YEDEK_DOSYA
        self._yedek: dict | None = None       # {"hiz": 7, "parlaklik": 9}
        self._son_yazilan: tuple[int, int, int] | None = None
        self._son_zaman = 0.0
        self._uygulanan_surum = 0
        self._durum = {
            "bagli": False, "hazir": False, "metin": "Fare aranıyor…",
            "acik": None, "renk": (0, 0, 0), "yazim": 0,
        }

    # --- arayüz API'si ------------------------------------------------------

    def renk_gonder(self, rgb) -> None:
        renk = _rgb_temizle(rgb, (0, 0, 0))
        with self._kilit:
            if not self.senkron:
                return
            if renk == self._renk:
                return
            self._renk = renk
            self._surum += 1
        self._uyan.set()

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
            return {"fare_senkron": self.senkron, "fare_renk": list(self._renk)}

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

    def _bekle(self, sure: float) -> None:
        """_uyan olayından etkilenmeyen bekleme (temadan gelen renkler uyandırmasın)."""
        son = time.time() + sure
        while not self._dur and time.time() < son:
            time.sleep(min(0.05, max(0.0, son - time.time())))

    def _ac(self):
        hid = _hid_al()
        if hid is None:
            return None
        try:
            liste = hid.enumerate()
        except Exception:
            return None
        aday = [d for d in liste if d.get("vendor_id") == FARE_VID and d.get("product_id") in FARE_PIDLER
                and d.get("usage_page") == FARE_UP and d.get("usage") == FARE_US]
        if not aday:
            aday = [d for d in liste if d.get("vendor_id") == FARE_VID and d.get("product_id") in FARE_PIDLER
                    and d.get("usage_page") == FARE_UP]
        for d in aday[:1]:
            dev = hid.device()
            try:
                dev.open_path(d["path"])
                return dev
            except Exception:
                try:
                    dev.close()
                except Exception:
                    pass
        return None

    def _istek(self, dev, paket: bytes, bekle: float = 0.7) -> bytes | None:
        try:
            dev.write(paket)
        except Exception:
            return None
        bitis = time.time() + bekle
        while time.time() < bitis:
            try:
                yanit = dev.read(64, timeout_ms=120)
            except Exception:
                yanit = None
            if yanit:
                b = bytes(yanit)
                if len(b) >= 7 and b[1] == paket[1]:
                    return b[:17] if len(b) >= 17 else b
            if self._dur and not self._cikista_kapat:
                break
        return None

    def _cevrimici(self, dev) -> bool:
        """Farenin alıcıya bağlı ve uyanık olup olmadığını sorar (cmd 0x03).

        Fare uyurken alıcı 'online' sorusuna [6]=0 diye cevap verir; bu durumda
        flash okuma/yazma istekleri yanıtsız kalır.
        """
        yanit = self._istek(dev, fare_paketi(0x03, 0, b"", 0), 0.3)
        return bool(yanit is not None and len(yanit) >= 7 and yanit[6] != 0)

    def _oku(self, dev, addr: int, uzunluk: int) -> bytes | None:
        yanit = self._istek(dev, fare_paketi(FARE_CMD_OKU, addr, b"", uzunluk))
        if yanit is None or len(yanit) < 6 + uzunluk:
            return None
        return bytes(yanit[6:6 + uzunluk])

    def _yaz(self, dev, addr: int, veri: bytes) -> bool:
        yanit = self._istek(dev, fare_paketi(FARE_CMD_YAZ, addr, veri, len(veri)))
        return yanit is not None

    def _yedek_hazirla(self, dev) -> bool:
        """0xA0/0xA7 özgün değerlerini okur; ilk seferde diske yedekler."""
        if self._yedek is not None:
            return True
        a0 = self._oku(dev, FARE_LED_ADDR, 7)
        if a0 is None or len(a0) < 6:
            return False
        hiz, parlaklik = int(a0[4]), int(a0[5])
        self._yedek = {"hiz": hiz, "parlaklik": parlaklik}
        if not self._yedek_yolu.exists():
            try:
                a7 = self._oku(dev, FARE_LED_ENABLE, 2) or b"\x01\x54"
                self._yedek_yolu.write_text(json.dumps({
                    "a0": a0.hex(" "), "a7": bytes(a7[:2]).hex(" "),
                }, indent=2), encoding="utf-8")
            except Exception:
                pass
        # LED çubuğu kapalıysa aç (0xA7=01, kontrol baytı 0x54)
        a7 = self._oku(dev, FARE_LED_ENABLE, 1)
        if a7 is not None and len(a7) >= 1 and a7[0] != 0x01:
            self._yaz(dev, FARE_LED_ENABLE, b"\x01\x54")
        return True

    def _gonder(self, dev, rgb) -> bool:
        if not self._yedek_hazirla(dev):
            return False
        grup = fare_led_grubu(rgb, self._yedek.get("hiz", 7), self._yedek.get("parlaklik", 9))
        return self._yaz(dev, FARE_LED_ADDR, grup)

    # --- iş parçacığı gövdesi -----------------------------------------------

    def run(self) -> None:
        dev = None
        hata_bildirildi = False
        try:
            while not self._dur:
                if dev is None:
                    dev = self._ac()
                    if dev is None:
                        self._durum_yaz(bagli=False, hazir=False, metin="Fare aranıyor…")
                        self._bekle(3.0)
                        continue
                    if not self._cevrimici(dev):
                        # Alıcı var ama fare uyuyor: sessizce bekle, uyanınca bağlan
                        try:
                            dev.close()
                        except Exception:
                            pass
                        dev = None
                        self._durum_yaz(bagli=False, hazir=False, metin="Fare uyuyor…")
                        self._bekle(2.0)
                        continue
                    self._yedek_sifirla()
                    if not self._yedek_hazirla(dev):
                        # 'online' dese bile yapılandırma kanalı henüz açılmamış olabilir
                        # (fare tam uyanmamış): sessizce tekrar dene, bağlandı diye log basma.
                        try:
                            dev.close()
                        except Exception:
                            pass
                        dev = None
                        self._durum_yaz(bagli=False, hazir=False, metin="Fare uyuyor…")
                        self._bekle(1.5)
                        continue
                    self._uygulanan_surum = 0
                    self._son_yazilan = None
                    self._son_zaman = 0.0
                    hata_bildirildi = False
                    self._durum_yaz(bagli=True, hazir=True, metin="Bağlı")
                    self._log(T("Fare ışıkları bağlandı: Pusat Ghost Pro (CompX)",
                                "Mouse lights connected: Pusat Ghost Pro (CompX)"))

                with self._kilit:
                    surum = self._surum
                    senkron = self.senkron
                    renk = self._renk
                    hedef_acik = bool(renk[0] or renk[1] or renk[2])

                if not senkron or surum == self._uygulanan_surum:
                    self._uyan.wait(0.25)
                    self._uyan.clear()
                    continue

                # Renk belirgin değişmediyse flash'a yazma
                if _renk_farki(renk, self._son_yazilan) < self.ESIK:
                    self._uygulanan_surum = surum
                    continue

                # Yazımlar arası en az MIN_ARALIK (flash aşınması)
                kalan = self.MIN_ARALIK - (time.time() - self._son_zaman)
                if kalan > 0:
                    self._bekle(min(kalan, 0.5))
                    continue

                try:
                    if not self._gonder(dev, renk):
                        raise RuntimeError("fare yanıt vermedi")
                    if hata_bildirildi:
                        hata_bildirildi = False
                    self._uygulanan_surum = surum
                    self._son_yazilan = tuple(renk)
                    self._son_zaman = time.time()
                    with self._kilit:
                        self._durum["yazim"] = int(self._durum.get("yazim", 0)) + 1
                    self._durum_yaz(acik=hedef_acik, renk=tuple(renk))
                except Exception as e:
                    if not hata_bildirildi:
                        hata_bildirildi = True
                        self._log(T(f"Fare ışığı yazılamadı ({e}); fare uyuyor olabilir, yeniden denenecek",
                                    f"Could not write mouse light ({e}); the mouse may be asleep, will retry"))
                    try:
                        dev.close()
                    except Exception:
                        pass
                    dev = None
                    self._durum_yaz(bagli=False, metin="Fare yanıt vermiyor (uyuyor olabilir)", acik=None)
                    self._bekle(2.0)
                    continue
        finally:
            if dev is not None:
                if self._cikista_kapat:
                    try:
                        self._gonder(dev, (0, 0, 0))
                    except Exception:
                        pass
                try:
                    dev.close()
                except Exception:
                    pass

    def _yedek_sifirla(self) -> None:
        with self._kilit:
            self._yedek = None


# --- birleşik yönetici --------------------------------------------------------

class CevreIsik:
    """Klavye + fare sürücülerini tek arayüzle toplar (KasaIsik benzeri API).

    Yerel HID sürücüleri (AJAZZ AK820 Pro, Pusat Ghost Pro) her zaman çalışır.
    Ek olarak OpenRGB'nin tanıdığı popüler klavye/fareler de şeridin rengini takip
    eder: ad ipucuyla otomatik (ör. "Corsair K70", "Razer DeathAdder") ya da
    openrgb_keyboard_device / openrgb_mouse_device ile elle seçilir.
    """

    def __init__(self, log_cb=None, baslangic: dict | None = None, yedek_yolu: Path | None = None):
        b = baslangic or {}
        self.klavye = KlavyeIsik(log_cb=log_cb, baslangic=b)
        self.fare = FareIsik(log_cb=log_cb, baslangic=b, yedek_yolu=yedek_yolu)
        self.klavye_or = None
        self.fare_or = None
        if _openrgb is not None:
            secimler = {
                "case": str(b.get("openrgb_case_device") or "").strip(),
                "keyboard": str(b.get("openrgb_keyboard_device") or "").strip(),
                "mouse": str(b.get("openrgb_mouse_device") or "").strip(),
            }
            # OpenRGB yoksa ve elle seçim de yoksa boşuna thread açma
            try:
                var = any(secimler.values()) or _openrgb.port_acik() or _openrgb.openrgb_yolu() is not None
            except Exception:
                var = any(secimler.values())
            if var:
                ortak_renk = b.get("renk") or (255, 190, 110)
                self.klavye_or = _openrgb.OpenRgbIsik(
                    log_cb=log_cb,
                    baslangic={"senkron": bool(b.get("klavye_senkron", True)),
                               "renk": b.get("renk") or b.get("klavye_renk") or ortak_renk},
                    rol="keyboard", secim=secimler["keyboard"], secimler=secimler)
                self.fare_or = _openrgb.OpenRgbIsik(
                    log_cb=log_cb,
                    baslangic={"senkron": bool(b.get("fare_senkron", True)),
                               "renk": b.get("renk") or b.get("fare_renk") or ortak_renk},
                    rol="mouse", secim=secimler["mouse"], secimler=secimler)

    def start(self) -> None:
        self.klavye.start()
        self.fare.start()
        if self.klavye_or is not None:
            self.klavye_or.start()
            self.fare_or.start()

    def renk_gonder(self, rgb) -> None:
        self.klavye.renk_gonder(rgb)
        if self.klavye_or is not None:
            self.klavye_or.renk_gonder(rgb)
        self.fare.renk_gonder(rgb)
        if self.fare_or is not None:
            self.fare_or.renk_gonder(rgb)

    def klavye_renk_gonder(self, rgb) -> None:
        self.klavye.renk_gonder(rgb)
        if self.klavye_or is not None:
            self.klavye_or.renk_gonder(rgb)

    def fare_renk_gonder(self, rgb) -> None:
        self.fare.renk_gonder(rgb)
        if self.fare_or is not None:
            self.fare_or.renk_gonder(rgb)

    def senkron_ayarla(self, klavye: bool | None = None, fare: bool | None = None) -> None:
        if klavye is not None:
            self.klavye.senkron_ayarla(klavye)
            if self.klavye_or is not None:
                self.klavye_or.senkron_ayarla(klavye)
        if fare is not None:
            self.fare.senkron_ayarla(fare)
            if self.fare_or is not None:
                self.fare_or.senkron_ayarla(fare)

    @staticmethod
    def _birlestir(yerel: dict, openrgb: dict | None) -> dict:
        if yerel.get("bagli"):
            return yerel
        if openrgb is not None and openrgb.get("bagli"):
            d = dict(openrgb)
            d["kaynak"] = "openrgb"
            return d
        return yerel

    def durum(self) -> dict:
        ko = self.klavye_or.durum() if self.klavye_or is not None else None
        fo = self.fare_or.durum() if self.fare_or is not None else None
        return {"klavye": self._birlestir(self.klavye.durum(), ko),
                "fare": self._birlestir(self.fare.durum(), fo)}

    def ayarlar(self) -> dict:
        k = self.klavye.ayarlar()
        f = self.fare.ayarlar()
        return {"klavye_senkron": k["klavye_senkron"], "klavye_renk": k["klavye_renk"],
                "fare_senkron": f["fare_senkron"], "fare_renk": f["fare_renk"]}

    def durdur(self, kapat: bool = False, bekle: float = 2.5) -> None:
        for t in (self.klavye_or, self.fare_or, self.klavye, self.fare):
            if t is None:
                continue
            try:
                t.durdur(kapat=kapat, bekle=bekle)
            except Exception:
                pass
