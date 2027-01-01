# -*- coding: utf-8 -*-
"""GlowDeck BLE işçisi: arka plan iş parçacığında BLE bağlantısı + tema/animasyon.

`control.py` arayüzünden bağımsızdır (Tk import etmez); saf yardımcıları
`control_util.py` ve ayar şemasını `control_schema.py` üzerinden kullanır.
"""
from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from pathlib import Path

from strip import (Strip, build_brightness, build_color_hs, build_direction,
                    build_mode, build_speed, build_static)
import themes as temalar
from languages import T
from control_schema import KONTROL_VARSAYILAN
from control_util import (_hs_fark, _kapatma_cercevesi, _kisa, durum_cevir,
                          hsv_den_rgb, rgb_den_hs)

# PyInstaller ile paketlendiğinde ayar dosyası exe'nin yanında tutulur
if getattr(sys, "frozen", False):
    ROOT = Path(sys.executable).resolve().parent
else:
    ROOT = Path(__file__).resolve().parent
AYAR_DOSYA = ROOT / "settings.json"


class BleKontrol(threading.Thread):
    """Arka plan iş parçacığında BLE bağlantısı + tema animasyonu."""

    def __init__(self, mac: str | None, baslangic: dict, log_cb=None, kasa=None, cevre=None):
        super().__init__(daemon=True, name="glowdeck-ble")
        self.mac = mac or None
        self._log = log_cb or (lambda m: None)
        self.kasa = kasa  # KasaIsik: canlı renk kasa ışıklarına da iletilir
        self.cevre = cevre  # CevreIsik: klavye + fare ışıklarına da iletilir
        # Cihaz efekt modundaysa True: sabit renge dönerken build_static() gerekir.
        # Gereksiz build_static() cihazın kayıtlı rengini bir an gösterip pembe/flaş yapabiliyor.
        self._cihaz_efekt = False

        self._kilit = threading.Lock()
        self._kuyruk: list[tuple] = []
        self._dur = False
        self._birak = False
        self._ilk_baglanti = True  # ilk denemede "Bağlanıyor…", sonraki tekrarlarda "Bağlantı bekleniyor…" kalır
        self._kapat_istegi = False
        self._kapat_olayi = threading.Event()
        self._sistem_kapat_olayi = threading.Event()
        self._uyku_kapat_olayi = threading.Event()

        # paylaşılan durum (arayüz okur)
        self.paylasim = {"bagli": False, "metin": "Başlatılıyor…",
                         "son_rgb": (255, 190, 110), "yazim": 0, "ekran_takip": ""}

        # kalıcı durum
        self.tur = str(baslangic.get("tur") or "static")
        if self.tur not in ("static", "tema", "efekt", "ekran", "anim"):
            self.tur = "static"
        self.ekran_kaynak = "tum" if str(baslangic.get("ekran_kaynak") or "") == "tum" else "pencere"
        rgb = baslangic.get("rgb") or KONTROL_VARSAYILAN["rgb"]
        try:
            self.statik_rgb = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        except Exception:
            self.statik_rgb = (255, 190, 110)
        self.h, self.s = rgb_den_hs(*self.statik_rgb)
        self.parlaklik = max(1, min(100, int(baslangic.get("parlaklik", 100) or 100)))
        self.kapali = False
        self.tema_ad = baslangic.get("tema") if baslangic.get("tema") in temalar.TEMA_FONK else None
        if self.tema_ad is None and self.tur == "tema":
            self.tema_ad = "dune"
        self.tema_hiz = max(0.25, min(3.0, float(baslangic.get("tema_hiz", 1.0) or 1.0)))
        self.anim_ad = (baslangic.get("anim")
                        if baslangic.get("anim") in temalar.ANIM_FONK else None)
        if self.tur == "anim" and self.anim_ad is None:
            self.tur = "static"
        try:
            self.efekt = int(baslangic["efekt"]) if baslangic.get("efekt") is not None else None
        except Exception:
            self.efekt = None
        if self.efekt is not None and not (1 <= self.efekt <= 117):
            self.efekt = None
        if self.tur == "efekt" and self.efekt is None:
            self.tur = "static"
        if self.tur == "tema" and self.tema_ad is None:
            self.tur = "static"
        self.efekt_hiz = max(0, min(100, int(baslangic.get("efekt_hiz", 50) or 50)))
        self.yon_ileri = bool(baslangic.get("yon_ileri", True))

        # çalışma zamanı
        self._tema_t = 0.0
        self._son_t: float | None = None
        self._son_tema_hs: tuple[float, float] | None = None
        self._son_tema_par: int | None = None
        self._yazim = 0
        # ekran takibi (ambience.py'nin yakalama + baskın renk kodu yeniden kullanılır)
        self._yak = None
        self._ekran_sm: list[float] | None = None
        self._ekran_hs: tuple[int, int] | None = None
        self._ekran_hwnd: int | None = None
        self._ekran_son_hs: tuple[int, int] | None = None
        self._ekran_son_par: int | None = None
        self._ekran_takip_adi = ""

    # --- arayüz tarafı API --------------------------------------------------

    def komut_gonder(self, *komut) -> None:
        if self._kapat_istegi or self._dur:
            return
        with self._kilit:
            self._kuyruk.append(komut)

    def birak(self) -> None:
        with self._kilit:
            self._birak = True
            self._kuyruk.clear()

    def birak_mi(self) -> bool:
        return bool(self._birak)

    def devral(self) -> None:
        with self._kilit:
            self._birak = False

    def birak_bekle(self, sure: float = 2.5) -> bool:
        son = time.time() + sure
        while time.time() < son:
            with self._kilit:
                if not self.paylasim["bagli"]:
                    return True
            if self._dur:
                return True
            time.sleep(0.04)
        return False

    def durdur(self) -> None:
        self._dur = True
        try:
            self.join(timeout=2.5)
        except Exception:
            pass

    def kapat_ve_dur(self, bekle: float = 6.0) -> None:
        """Şeridi görünürde kapatıp (parlaklık 1/1000) bağlantıyı sonlandırır."""
        self._kapat_istegi = True
        with self._kilit:
            self._kuyruk.append(("kapat",))
        self._kapat_olayi.wait(bekle)
        self._dur = True
        try:
            self.join(timeout=2.5)
        except Exception:
            pass

    def sistem_kapat(self, zaman_asimi: float = 2.0) -> None:
        """Windows kapanma bildiriminde: şeridi hemen söndürür ve döngüyü durdurur.

        Kapanma izleyicisinin iş parçacığından çağrılır; yazma tamamlanana kadar
        (en fazla `zaman_asimi`) senkron bekler.
        """
        self._kapat_istegi = True
        self._sistem_kapat_olayi.clear()
        with self._kilit:
            self._kuyruk.append(("sistem_kapat",))
        self._sistem_kapat_olayi.wait(zaman_asimi)

    def uyku_kapat(self, zaman_asimi: float = 1.5) -> None:
        """Sistem uykuya girerken şeridi söndürür; uyanınca 'ac' komutuyla geri açılır."""
        self._uyku_kapat_olayi.clear()
        with self._kilit:
            self._kuyruk.append(("uyku_kapat",))
        self._uyku_kapat_olayi.wait(zaman_asimi)

    def paylasim_kopya(self) -> dict:
        with self._kilit:
            return dict(self.paylasim)

    def snapshot(self) -> dict:
        with self._kilit:
            return {
                "tur": self.tur, "rgb": list(self.statik_rgb),
                "parlaklik": self.parlaklik, "tema": self.tema_ad,
                "tema_hiz": self.tema_hiz, "efekt": self.efekt,
                "efekt_hiz": self.efekt_hiz, "anim": self.anim_ad,
                "yon_ileri": self.yon_ileri,
                "ekran_kaynak": self.ekran_kaynak,
            }

    # --- iç yardımcılar -----------------------------------------------------

    def _durum_yaz(self, bagli: bool | None = None, metin: str | None = None) -> None:
        with self._kilit:
            if bagli is not None:
                self.paylasim["bagli"] = bool(bagli)
            if metin is not None:
                self.paylasim["metin"] = metin

    def _yayin_rgb(self, rgb: tuple[int, int, int]) -> None:
        renk = (int(rgb[0]), int(rgb[1]), int(rgb[2]))
        with self._kilit:
            self.paylasim["son_rgb"] = renk
            self.paylasim["yazim"] = self._yazim
        if self.kasa is not None:
            try:
                self.kasa.renk_gonder(renk)
            except Exception:
                pass
        if self.cevre is not None:
            try:
                self.cevre.renk_gonder(renk)
            except Exception:
                pass

    # --- ekran takibi (ambience.py'deki yakalama + baskın renk kodu) --------

    def _ekran_kapat(self) -> None:
        if self._yak is not None:
            try:
                self._yak.kapat()
            except Exception:
                pass
        self._yak = None
        self._ekran_sm = None
        self._ekran_hs = None
        self._ekran_hwnd = None
        self._ekran_son_hs = None
        self._ekran_son_par = None
        self._ekran_takip_adi = ""
        with self._kilit:
            self.paylasim["ekran_takip"] = ""

    def _ekran_hazirla(self) -> None:
        if self._yak is not None:
            return
        import ambience as ambiyans
        monitor = 1
        try:
            a = json.loads(AYAR_DOSYA.read_text(encoding="utf-8"))
            monitor = int(a.get("monitor", 1) or 0)
        except Exception:
            pass
        self._yak = ambiyans.yakalayici_olustur(monitor)
        self._ekran_sm = None
        self._ekran_hs = None
        self._ekran_hwnd = None
        self._ekran_son_hs = None
        self._ekran_son_par = None
        self._log(T(f"Ekran yakalama hazır: {self._yak.bilgi}",
                    f"Screen capture ready: {self._yak.bilgi}"))

    async def _ekran_kare(self, dev: Strip, zorla: bool = False) -> None:
        import ambience as ambiyans
        try:
            self._ekran_hazirla()
            yak = self._yak
            if yak is None:
                raise RuntimeError("Ekran yakalayıcı yok")
            if self.ekran_kaynak == "pencere":
                region, ad, hwnd = ambiyans.onplan_pencere(yak.monitor)
            else:
                region, ad, hwnd = None, "Tüm ekran", -2
            if hwnd != self._ekran_hwnd:
                self._ekran_hwnd = hwnd
                self._ekran_sm = None
                self._ekran_hs = None
                zorla = True
                if ad != self._ekran_takip_adi:
                    self._ekran_takip_adi = ad
                    with self._kilit:
                        self.paylasim["ekran_takip"] = ad
                    self._log(T(f"Ekran takibi: {ad}", f"Screen tracking: {durum_cevir(ad)}"))
            pix = yak.al(region)
            if pix is None:
                return
            mod = "window" if self.ekran_kaynak == "pencere" else "dominant"
            r, g, b = ambiyans.renk_hesapla(pix, 64, 36, mod)
            if self._ekran_sm is None:
                self._ekran_sm = [float(r), float(g), float(b)]
            else:
                a = 0.45
                self._ekran_sm[0] += (r - self._ekran_sm[0]) * a
                self._ekran_sm[1] += (g - self._ekran_sm[1]) * a
                self._ekran_sm[2] += (b - self._ekran_sm[2]) * a
            sr, sg, sb = (int(round(v)) for v in self._ekran_sm)
            hue, sat, _par = ambiyans.rgb_to_frame(sr, sg, sb, 1.6, 4, True, self.parlaklik)
            if sat == 0:
                if self._ekran_hs is None:
                    hue, sat = 35, 360
                else:
                    hue, sat = self._ekran_hs
            else:
                self._ekran_hs = (hue, sat)
        except Exception as e:
            self._log(T(f"Ekran takibi hatası: {_kisa(e, 70)}",
                        f"Screen tracking error: {_kisa(e, 70)}"))
            self._ekran_kapat()
            self.tur = "static"
            await self._statik_yaz(dev)
            return

        par_top = max(1, min(100, int(self.parlaklik)))
        hs = (float(hue), float(sat))
        if (zorla or self._ekran_son_hs is None
                or _hs_fark((float(self._ekran_son_hs[0]), float(self._ekran_son_hs[1])), hs) >= 2.0):
            await dev._write(build_color_hs(hue, sat), response=False)
            self._ekran_son_hs = (hue, sat)
            self._yazim += 1
        if zorla or self._ekran_son_par != par_top:
            await dev._write(build_brightness(par_top), response=False)
            self._ekran_son_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(hue, sat, par_top))

    # --- asyncio gövdesi ----------------------------------------------------

    async def _calis(self) -> None:
        dev = Strip(self.mac)
        try:
            while not self._dur:
                if self._birak:
                    self._ekran_kapat()
                    if self.tur == "ekran":
                        self.tur = "static"
                    if dev.connected:
                        try:
                            await dev.disconnect()
                        except Exception:
                            pass
                    self._durum_yaz(bagli=False, metin="Ambiyans çalışıyor")
                    await asyncio.sleep(0.08)
                    continue

                if not dev.connected:
                    # Tekrar denemelerde durum metni "Bağlanıyor…" ↔ "Bağlantı bekleniyor…"
                    # arasında gidip gelmesin: "Bağlanıyor…" yalnızca ilk denemede görünür.
                    if self._ilk_baglanti:
                        self._durum_yaz(bagli=False, metin="Bağlanıyor…")
                    try:
                        # Tarama/bağlanma Windows BLE yığınında takılırsa işçi sonsuza
                        # dek beklemesin: tüm deneme 25 sn ile sınırlı.
                        await asyncio.wait_for(dev.connect(timeout=5.0), timeout=25.0)
                    except Exception as e:
                        self._ilk_baglanti = False
                        self._durum_yaz(bagli=False, metin="Bağlantı bekleniyor…")
                        self._log(T(f"Bağlanamadı: {_kisa(e, 70)}",
                                    f"Could not connect: {_kisa(e, 70)}"))
                        for _ in range(25):
                            if self._dur or self._birak:
                                break
                            await asyncio.sleep(0.1)
                        continue
                    if self._birak:
                        continue
                    self._ilk_baglanti = True
                    self._durum_yaz(bagli=True, metin="Bağlandı")
                    self._log(T(f"Bağlandı: {dev.address}", f"Connected: {dev.address}"))
                    try:
                        await self._tam_uygula(dev)
                    except Exception as e:
                        self._log(T(f"İlk uygulama hatası: {_kisa(e, 70)}",
                                    f"Initial apply error: {_kisa(e, 70)}"))
                        try:
                            await dev.disconnect()
                        except Exception:
                            pass
                        await asyncio.sleep(0.3)
                        continue
                    self._son_t = time.perf_counter()

                with self._kilit:
                    komutlar, self._kuyruk = self._kuyruk, []
                if self._birak:
                    continue
                try:
                    # Hızlı art arda renk tıklamalarında aradaki renkleri atla:
                    # yalnızca en son istenen renk uygulanır (gecikme birikmesin).
                    renk_indisleri = [i for i, k in enumerate(komutlar) if k and k[0] == "renk"]
                    if len(renk_indisleri) > 1:
                        atla = set(renk_indisleri[:-1])
                        komutlar = [k for i, k in enumerate(komutlar) if i not in atla]
                    for k in komutlar:
                        await self._komut(dev, k)
                    if self.tur == "tema" and self.tema_ad and not self.kapali:
                        await self._tema_kare(dev)
                    elif self.tur == "anim" and self.anim_ad and not self.kapali:
                        await self._anim_kare(dev)
                    elif self.tur == "ekran" and not self.kapali and not self._birak:
                        await self._ekran_kare(dev)
                except Exception as e:
                    self._log(T(f"BLE hatası: {_kisa(e, 70)}", f"BLE error: {_kisa(e, 70)}"))
                    self._durum_yaz(bagli=False, metin="Bağlantı koptu, yeniden bağlanıyor…")
                    try:
                        await dev.disconnect()
                    except Exception:
                        pass
                    await asyncio.sleep(0.3)
                    continue

                tema_aksin = self.tur == "tema" and bool(self.tema_ad) and not self.kapali
                anim_aksin = self.tur == "anim" and bool(self.anim_ad) and not self.kapali
                ekran_aksin = self.tur == "ekran" and not self.kapali
                await asyncio.sleep(1 / 30 if (tema_aksin or anim_aksin or ekran_aksin) else 0.025)
        finally:
            self._kapat_olayi.set()
            self._ekran_kapat()
            try:
                if dev.connected:
                    await dev.disconnect()
            except Exception:
                pass

    def run(self) -> None:
        try:
            asyncio.run(self._calis())
        except Exception as e:
            self._log(T(f"BLE işçisi durdu: {_kisa(e, 70)}", f"BLE worker stopped: {_kisa(e, 70)}"))

    # --- çerçeve gönderimleri ----------------------------------------------

    async def _yaz(self, dev: Strip, *cerceveler: bytes, tekrar: int = 2,
                   ara: float = 0.06) -> None:
        """Komut çerçevelerini güvenilir biçimde gönderir.

        Şeridin BLE modülü tek çerçeveleri ara sıra sessizce düşürebiliyor
        (yanıtsız yazmada daha sık). Bu yüzden statik/efekt/parlaklık gibi komut
        çerçeveleri kısa arayla birkaç kez tekrarlanır; aynı çerçevenin tekrarı
        zararsızdır. Tema/ekran animasyon kareleri hız için bunu kullanmaz.
        """
        son = len(cerceveler) - 1
        for fi, fr in enumerate(cerceveler):
            for i in range(max(1, tekrar)):
                await dev._write(fr)
                if i < tekrar - 1 or fi < son:
                    await asyncio.sleep(ara)

    async def _renk_moduna_gec(self, dev: Strip, zorla: bool = False) -> None:
        """Cihazı sabit renk moduna alır.

        Bağlantı kurulunca `zorla=True` ile çağrılır: uygulama kapalıyken ya da bağlantı
        düşüp yeniden kurulduğunda cihazın hangi modda olduğu bilinmez; efekt/müzik modunda
        kalmışsa renk çerçeveleri yok sayılır. Bu yüzden ilk bağlantıda statik mod çerçevesi
        her zaman gönderilir.
        """
        if zorla or self._cihaz_efekt:
            await self._yaz(dev, build_static())
            self._cihaz_efekt = False

    async def _statik_yaz(self, dev: Strip) -> None:
        # Rengi önce yaz: mod geçişi sırasında cihazın kayıtlı (pembe olabilen)
        # varsayılan rengi bir an görünmesin.
        cerceveler = [build_color_hs(self.h, self.s)]
        if self._cihaz_efekt:
            cerceveler += [build_static(), build_color_hs(self.h, self.s)]
            self._cihaz_efekt = False
        cerceveler.append(build_brightness(self.parlaklik))
        await self._yaz(dev, *cerceveler)
        self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))

    async def _efekt_yaz(self, dev: Strip) -> None:
        await self._yaz(dev, build_mode(int(self.efekt)),
                        build_speed(self.efekt_hiz),
                        build_direction(self.yon_ileri),
                        build_color_hs(self.h, self.s),
                        build_brightness(self.parlaklik))
        self._cihaz_efekt = True
        self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))

    async def _tema_kare(self, dev: Strip, zorla: bool = False) -> None:
        simdi = time.perf_counter()
        if self._son_t is None:
            self._son_t = simdi
        dt = min(0.25, max(0.0, simdi - self._son_t))
        self._son_t = simdi
        self._tema_t += dt * self.tema_hiz
        h, s, par = temalar.hesapla(self.tema_ad or "dune", self._tema_t)
        par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
        if zorla or self._son_tema_hs is None or _hs_fark(self._son_tema_hs, (h, s)) >= 1.0:
            await dev._write(build_color_hs(h, s), response=False)
            self._son_tema_hs = (h, s)
            self._yazim += 1
        if zorla or self._son_tema_par is None or self._son_tema_par != par_top:
            await dev._write(build_brightness(par_top), response=False)
            self._son_tema_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(h, s, par_top))

    async def _anim_kare(self, dev: Strip, zorla: bool = False) -> None:
        """Sabit renk hareketi (nefes/nabız/mum...): seçili rengin parlaklığını oynatır."""
        simdi = time.perf_counter()
        if self._son_t is None:
            self._son_t = simdi
        dt = min(0.25, max(0.0, simdi - self._son_t))
        self._son_t = simdi
        self._tema_t += dt * self.tema_hiz
        h, s, par = temalar.anim_hesapla(self.anim_ad or "breath", self._tema_t, self.h, self.s)
        par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
        if zorla or self._son_tema_hs is None or _hs_fark(self._son_tema_hs, (h, s)) >= 1.0:
            # Renk hareketinde ton/doygunluk sabittir; renk çerçevesi yalnızca başlarken
            # veya kullanıcı rengi değiştirince gider. Tek yanıtsız yazma BLE modülünde
            # sessizce düşebileceği için bu çerçeve tekrarlı ve yanıtlı yazılır.
            await self._yaz(dev, build_color_hs(h, s))
            self._son_tema_hs = (h, s)
            self._yazim += 1
        if zorla or self._son_tema_par is None or self._son_tema_par != par_top:
            if zorla:
                await self._yaz(dev, build_brightness(par_top))
            else:
                await dev._write(build_brightness(par_top), response=False)
            self._son_tema_par = par_top
            self._yazim += 1
        self._yayin_rgb(hsv_den_rgb(h, s, par_top))

    async def _tam_uygula(self, dev: Strip) -> None:
        if self.kapali:
            await self._yaz(dev, _kapatma_cercevesi())
            self._yayin_rgb((0, 0, 0))
            return
        if self.tur == "anim" and self.anim_ad:
            self._ekran_kapat()
            await self._renk_moduna_gec(dev, zorla=True)
            self._son_tema_hs = None
            self._son_tema_par = None
            self._son_t = time.perf_counter()
            await self._anim_kare(dev, zorla=True)
        elif self.tur == "tema" and self.tema_ad:
            self._ekran_kapat()
            await self._renk_moduna_gec(dev, zorla=True)
            self._son_tema_hs = None
            self._son_tema_par = None
            self._son_t = time.perf_counter()
            await self._tema_kare(dev, zorla=True)
        elif self.tur == "efekt" and self.efekt is not None:
            self._ekran_kapat()
            await self._efekt_yaz(dev)
        elif self.tur == "ekran":
            self._ekran_kapat()
            try:
                self._ekran_hazirla()
            except Exception as e:
                self._log(T(f"Ekran takibi başlatılamadı: {_kisa(e, 60)}",
                            f"Could not start screen tracking: {_kisa(e, 60)}"))
                self._ekran_kapat()
                self.tur = "static"
                await self._renk_moduna_gec(dev, zorla=True)
                await self._statik_yaz(dev)
                return
            await self._renk_moduna_gec(dev, zorla=True)
            await self._ekran_kare(dev, zorla=True)
        else:
            self._ekran_kapat()
            self.tur = "static"
            await self._renk_moduna_gec(dev, zorla=True)
            await self._statik_yaz(dev)

    async def _komut(self, dev: Strip, k: tuple) -> None:
        ad = k[0]
        if ad == "renk":
            r, g, b = int(k[1]), int(k[2]), int(k[3])
            self._ekran_kapat()
            animda = self.tur == "anim" and bool(self.anim_ad)
            self.tur = "anim" if animda else "static"
            self.statik_rgb = (r, g, b)
            self.h, self.s = rgb_den_hs(r, g, b)
            self.kapali = False
            if animda:
                # Renk hareketi sürerken yeni renk seçilirse hareket yeni renkle devam eder
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._anim_kare(dev, zorla=True)
            else:
                await self._statik_yaz(dev)
        elif ad == "parlaklik":
            pct = max(1, min(100, int(round(float(k[1])))))
            self.parlaklik = pct
            if self.kapali and pct > 1:
                self.kapali = False
                await self._tam_uygula(dev)
            elif self.kapali:
                pass
            elif self.tur == "tema" and self.tema_ad:
                # bir sonraki tema karesi yeni tavanla yazacak; hemen de yansıt
                if self._son_tema_hs is not None:
                    h, s, par = temalar.hesapla(self.tema_ad, self._tema_t)
                    par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
                    await dev._write(build_brightness(par_top), response=False)
                    self._son_tema_par = par_top
                    self._yayin_rgb(hsv_den_rgb(h, s, par_top))
            elif self.tur == "anim" and self.anim_ad:
                h, s, par = temalar.anim_hesapla(self.anim_ad, self._tema_t, self.h, self.s)
                par_top = max(1, min(100, int(round(par * self.parlaklik / 100.0))))
                await dev._write(build_brightness(par_top), response=False)
                self._son_tema_par = par_top
                self._yayin_rgb(hsv_den_rgb(h, s, par_top))
            elif self.tur == "ekran":
                await self._yaz(dev, build_brightness(self.parlaklik))
                self._ekran_son_par = self.parlaklik
                if self._ekran_hs is not None:
                    self._yayin_rgb(hsv_den_rgb(self._ekran_hs[0], self._ekran_hs[1], self.parlaklik))
            else:
                await self._yaz(dev, build_brightness(self.parlaklik))
                self._yayin_rgb(hsv_den_rgb(self.h, self.s, self.parlaklik))
        elif ad == "kapat":
            self.kapali = True
            await self._yaz(dev, _kapatma_cercevesi())
            self._yazim += 1
            self._yayin_rgb((0, 0, 0))
            self._kapat_olayi.set()
        elif ad in ("sistem_kapat", "uyku_kapat"):
            # Windows kapanma/uyku: ışığı söndür; kapanmada döngüyü de bitir.
            self.kapali = True
            self._ekran_kapat()
            try:
                await self._yaz(dev, _kapatma_cercevesi())
            except Exception:
                pass
            self._yazim += 1
            self._yayin_rgb((0, 0, 0))
            if ad == "sistem_kapat":
                self._dur = True
                self._sistem_kapat_olayi.set()
            else:
                self._uyku_kapat_olayi.set()
        elif ad == "ac":
            self.kapali = False
            await self._tam_uygula(dev)
        elif ad == "tema":
            tema_id = k[1]
            if not tema_id:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "tema"
                self.tema_ad = str(tema_id)
                self.kapali = False
                self._tema_t = 0.0
                self._son_t = time.perf_counter()
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._renk_moduna_gec(dev)
                await self._tema_kare(dev, zorla=True)
        elif ad == "anim":
            anim_id = k[1]
            if not anim_id or anim_id not in temalar.ANIM_FONK:
                self._ekran_kapat()
                self.tur = "static"
                self.anim_ad = None
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "anim"
                self.anim_ad = str(anim_id)
                self.kapali = False
                self._tema_t = 0.0
                self._son_t = time.perf_counter()
                self._son_tema_hs = None
                self._son_tema_par = None
                await self._renk_moduna_gec(dev)
                await self._anim_kare(dev, zorla=True)
        elif ad == "efekt":
            idx = k[1]
            if idx is None:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self._ekran_kapat()
                self.tur = "efekt"
                self.efekt = int(idx)
                self.kapali = False
                await self._efekt_yaz(dev)
        elif ad == "ekran":
            kaynak = k[1] if len(k) > 1 else None
            if kaynak is None:
                self._ekran_kapat()
                self.tur = "static"
                self.kapali = False
                await self._statik_yaz(dev)
            else:
                self.ekran_kaynak = "tum" if str(kaynak) == "tum" else "pencere"
                self._ekran_kapat()
                self.tur = "ekran"
                self.kapali = False
                try:
                    self._ekran_hazirla()
                except Exception as e:
                    self._log(T(f"Ekran takibi başlatılamadı: {_kisa(e, 60)}",
                                f"Could not start screen tracking: {_kisa(e, 60)}"))
                    self._ekran_kapat()
                    self.tur = "static"
                    await self._statik_yaz(dev)
                    return
                await self._renk_moduna_gec(dev)
                await self._ekran_kare(dev, zorla=True)
        elif ad == "ekran_kaynak":
            self.ekran_kaynak = "tum" if str(k[1]) == "tum" else "pencere"
            if self.tur == "ekran" and not self.kapali:
                self._ekran_hwnd = None
                self._ekran_sm = None
                self._ekran_hs = None
                self._ekran_son_hs = None
                self._ekran_son_par = None
                await self._ekran_kare(dev, zorla=True)
        elif ad == "efekt_hiz":
            self.efekt_hiz = max(0, min(100, int(round(float(k[1])))))
            if self.tur == "efekt" and not self.kapali:
                await self._yaz(dev, build_speed(self.efekt_hiz))
        elif ad == "tema_hiz":
            self.tema_hiz = max(0.25, min(3.0, float(k[1])))
        elif ad == "yon":
            self.yon_ileri = bool(k[1])
            if self.tur == "efekt" and not self.kapali:
                await self._yaz(dev, build_direction(self.yon_ileri))
        elif ad == "yeniden":
            await self._tam_uygula(dev)
