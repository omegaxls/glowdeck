# -*- coding: utf-8 -*-
"""GlowDeck çekirdek davranış testleri (donanım gerektirmez).

Çalıştırma:
    .venv\\Scripts\\python.exe -X utf8 -m unittest discover -s tests -v
"""
import socket
import sys
import time
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

import ambience
import case_lights
import control
import peripheral_lights
import themes


class ZamanlamaTestleri(unittest.TestCase):
    def test_hhmm_coz_ve_dakika(self):
        import control_schema as cs
        self.assertEqual(cs.hhmm_coz("9:5"), "09:05")
        self.assertEqual(cs.hhmm_coz("21.30"), "21:30")
        self.assertEqual(cs.hhmm_coz("2100"), "21:00")
        self.assertEqual(cs.hhmm_coz("24:00"), None)
        self.assertEqual(cs.hhmm_coz("abc"), None)
        self.assertEqual(cs.hhmm_coz(""), None)
        self.assertEqual(cs.hhmm_dakika("08:30", 0), 510)
        self.assertEqual(cs.hhmm_dakika("bozuk", 123), 123)

    def test_zaman_icinde_gece_yarisi_asimi(self):
        import control_schema as cs
        self.assertTrue(cs.zaman_icinde(30, 0, 60))
        self.assertFalse(cs.zaman_icinde(60, 0, 60))
        self.assertFalse(cs.zaman_icinde(30, 30, 30))
        self.assertTrue(cs.zaman_icinde(23 * 60, 21 * 60, 7 * 60))
        self.assertTrue(cs.zaman_icinde(6 * 60, 21 * 60, 7 * 60))
        self.assertFalse(cs.zaman_icinde(12 * 60, 21 * 60, 7 * 60))


class SahneleriOkumaTestleri(unittest.TestCase):
    def test_sahneleri_oku_gecersizleri_atar_ve_sinirlar(self):
        import control_schema as cs
        self.assertEqual(cs.sahneleri_oku(None), [])
        self.assertEqual(cs.sahneleri_oku("metin"), [])
        ham = [
            {"ad": "Bir", "tur": "static", "rgb": [1, 2, 3]},
            {"ad": "", "tur": "static"},
            "bozuk",
            {"ad": "İki", "tur": "anim", "anim": "candle"},
            {"ad": "Üç", "tur": "tema", "tema": "dune"},
            {"ad": "Dört", "tur": "static"},
            {"ad": "Beş", "tur": "static"},
        ]
        sonuc = cs.sahneleri_oku(ham)
        self.assertLessEqual(len(sonuc), cs.SAHNE_EN_FAZLA)
        self.assertEqual([s["ad"] for s in sonuc], ["Bir", "İki", "Üç", "Dört"])
        self.assertEqual(sonuc[1]["tur"], "anim")
        self.assertEqual(sonuc[1]["anim"], "candle")
        self.assertEqual(sonuc[0]["id"], "k1")

    def test_hazir_sahneler_gecerli(self):
        import control_schema as cs
        for s in cs.HAZIR_SAHNELER:
            t = cs.sahne_temizle(s)
            self.assertIsNotNone(t, s.get("id"))
            self.assertEqual(t["id"], s["id"])
        self.assertIn("tur", cs.KONTROL_VARSAYILAN)
        self.assertIn("anim", cs.KONTROL_VARSAYILAN)
        self.assertIn("gece_rgb", cs.VARSAYILAN_ZAMANLAMA)


class AnimasyonTestleri(unittest.TestCase):
    def test_animasyon_listesi_ve_araliklar(self):
        self.assertGreaterEqual(len(themes.ANIMASYONLAR), 4)
        for a in themes.ANIMASYONLAR:
            self.assertIn(a["id"], themes.ANIM_FONK)
            self.assertTrue(a["ad"] and a["ad_en"])
            for i in range(300):
                h, s, p = themes.anim_hesapla(a["id"], i * 0.05, 30.0, 800.0)
                self.assertGreaterEqual(p, 1.0, a["id"])
                self.assertLessEqual(p, 100.0, a["id"])
                self.assertTrue(0.0 <= h <= 360.0)
                self.assertTrue(0.0 <= s <= 1000.0)

    def test_hareket_ton_ve_doygunlugu_korur(self):
        for anim in ("breath", "deep", "pulse", "candle"):
            for t in (0.0, 0.7, 2.3, 4.9):
                h, s, _p = themes.anim_hesapla(anim, t, 123.0, 456.0)
                self.assertEqual((h, s), (123.0, 456.0), anim)

    def test_bilinmeyen_hareket_sabit_renge_duser(self):
        self.assertEqual(themes.anim_hesapla("yok", 1.0, 12.0, 34.0), (12.0, 34.0, 100.0))

    def test_mum_dongusu_kesintisiz(self):
        p0 = themes.anim_mum(0.0, 30.0, 800.0)[2]
        p6 = themes.anim_mum(6.0, 30.0, 800.0)[2]
        self.assertAlmostEqual(p0, p6, places=9)
        # Döngü ek yerinde (t=6) ani sıçrama yok
        once = themes.anim_mum(6.0 - 1.0 / 30.0, 30.0, 800.0)[2]
        sonra = themes.anim_mum(6.0 + 1.0 / 30.0, 30.0, 800.0)[2]
        self.assertLess(abs(sonra - once), 3.0)
        maks = 0.0
        for i in range(1, 720):
            a = themes.anim_mum((i - 1) / 120.0, 30.0, 800.0)[2]
            b = themes.anim_mum(i / 120.0, 30.0, 800.0)[2]
            maks = max(maks, abs(b - a))
        self.assertLess(maks, 2.5)

    def test_tum_hareketler_yumusak_dongu(self):
        donemler = {"breath": 4.8, "deep": 8.4, "pulse": 1.6, "candle": 6.0}
        maks_adim = {"breath": 1.5, "deep": 1.5, "pulse": 8.0, "candle": 1.0}
        for anim, periyot in donemler.items():
            with self.subTest(anim=anim):
                p0 = themes.anim_hesapla(anim, 0.0, 30.0, 800.0)[2]
                pP = themes.anim_hesapla(anim, periyot, 30.0, 800.0)[2]
                self.assertAlmostEqual(p0, pP, places=9)
                # Döngü ekini 30 fps kare adımıyla aşarken sıçrama yok
                once = themes.anim_hesapla(anim, periyot - 1.0 / 30.0, 30.0, 800.0)[2]
                sonra = themes.anim_hesapla(anim, periyot + 1.0 / 30.0, 30.0, 800.0)[2]
                self.assertLess(abs(sonra - once), maks_adim[anim] + 2.0)
                # 120 Hz'de en büyük kare adımı sınırlı (ani parlama/flaş yok)
                maks = 0.0
                en_az = 100.0
                for i in range(1, int(periyot * 120)):
                    a = themes.anim_hesapla(anim, (i - 1) / 120.0, 30.0, 800.0)[2]
                    b = themes.anim_hesapla(anim, i / 120.0, 30.0, 800.0)[2]
                    maks = max(maks, abs(b - a))
                    en_az = min(en_az, b)
                self.assertLess(maks, maks_adim[anim])
                # Hiçbir noktada düşük PWM pır pırtısına yol açacak kadar karanlık değil
                self.assertGreaterEqual(en_az, 15.9)
                self.assertGreaterEqual(p0, 15.9)

    def test_nefes_ve_derin_tepeden_baslar(self):
        for anim in ("breath", "deep"):
            self.assertAlmostEqual(themes.anim_hesapla(anim, 0.0, 30.0, 800.0)[2], 100.0, places=6)
        # Derin Nefes, Nefes'ten daha koyu tabana sahip
        self.assertLess(themes.anim_derin(4.2, 30.0, 800.0)[2], themes.anim_nefes(2.4, 30.0, 800.0)[2])


class SahneTestleri(unittest.TestCase):
    def test_anim_sahnesi_korunur(self):
        t = control._sahne_temizle(
            {"ad": "Test", "tur": "anim", "anim": "pulse", "rgb": [10, 20, 30], "parlaklik": 80},
            ad="Test")
        self.assertIsNotNone(t)
        self.assertEqual(t["tur"], "anim")
        self.assertEqual(t["anim"], "pulse")

    def test_gecersiz_anim_static_olur(self):
        t = control._sahne_temizle(
            {"ad": "Test", "tur": "anim", "anim": "yok", "rgb": [10, 20, 30]}, ad="Test")
        self.assertIsNotNone(t)
        self.assertEqual(t["tur"], "static")
        self.assertIsNone(t["anim"])

    def test_tema_sahnesi_anim_tasimaz(self):
        t = control._sahne_temizle(
            {"ad": "T", "tur": "tema", "tema": "dune", "anim": "breath"}, ad="T")
        self.assertIsNotNone(t)
        self.assertEqual(t["tur"], "tema")
        self.assertEqual(t["tema"], "dune")


class CihazRolTestleri(unittest.TestCase):
    def test_klavye_rolu(self):
        self.assertEqual(case_lights.cihaz_rol_tahmini({"name": "Corsair K70 RGB MK.2"}), "keyboard")
        self.assertEqual(case_lights.cihaz_rol_tahmini({"name": "SteelSeries Apex Pro TKL"}), "keyboard")

    def test_fare_rolu(self):
        self.assertEqual(case_lights.cihaz_rol_tahmini({"name": "Razer DeathAdder V3"}), "mouse")
        self.assertEqual(case_lights.cihaz_rol_tahmini({"name": "Logitech G502 HERO"}), "mouse")

    def test_kasa_rolu(self):
        self.assertEqual(
            case_lights.cihaz_rol_tahmini({"name": "ASRock Monster Semruk Z790 Gaming"}), "case")
        self.assertEqual(case_lights.cihaz_rol_tahmini({"name": "Bilinmeyen RGB Şerit"}), "case")

    def test_fare_pidleri(self):
        self.assertIn(0xF512, peripheral_lights.FARE_PIDLER)
        self.assertIn(0xF511, peripheral_lights.FARE_PIDLER)


class RenkKoprusuTestleri(unittest.TestCase):
    def test_udp_dinleyici_ve_ambiyans_yayini(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        dinleyici = control.AmbiyansRenkDinleyici(port=port)
        dinleyici.start()
        eski = ambience.RENK_UDP_PORT
        ambience.RENK_UDP_PORT = port
        try:
            time.sleep(0.25)
            ambience.renk_yayinla(120, 1000, 100)  # yeşil
            time.sleep(0.35)
            rgb, zaman = dinleyici.son()
            self.assertEqual(rgb, (0, 255, 0))
            self.assertLess(time.monotonic() - zaman, 1.0)
            ambience.renk_yayinla_rgb((0, 0, 0))
            time.sleep(0.3)
            self.assertEqual(dinleyici.son()[0], (0, 0, 0))
        finally:
            ambience.RENK_UDP_PORT = eski
            dinleyici.durdur()


class TemaTestleri(unittest.TestCase):
    def test_tum_temalar_gecerli_deger_uretir(self):
        for t in themes.TEMALAR:
            self.assertIn(t["id"], themes.TEMA_FONK)
            for i in range(120):
                h, s, p = themes.hesapla(t["id"], i * 0.1)
                self.assertTrue(0.0 <= h <= 360.0, t["id"])
                self.assertTrue(0.0 <= s <= 1000.0, t["id"])
                self.assertTrue(1.0 <= p <= 100.0, t["id"])


class YardimciTestleri(unittest.TestCase):
    def test_renk_donusumleri(self):
        import control_util as cu
        self.assertEqual(cu.hex_rgb((255, 128, 0)), "#ff8000")
        self.assertEqual(cu.hex_rgb((-5, 300, 16)), "#00ff10")
        self.assertEqual(cu.rgb_hex("#ff8000"), (255, 128, 0))
        self.assertEqual(cu.hsv_den_rgb(0, 1000, 100), (255, 0, 0))
        self.assertEqual(cu.hsv_den_rgb(120, 1000, 100), (0, 255, 0))
        h, s = cu.rgb_den_hs(0, 0, 255)
        self.assertAlmostEqual(h, 240.0, places=3)
        self.assertAlmostEqual(s, 1000.0, places=3)
        # control.py aynı fonksiyonları sunmaya devam ediyor
        self.assertIs(control.hsv_den_rgb, cu.hsv_den_rgb)
        self.assertIs(control.durum_cevir, cu.durum_cevir)

    def test_kisa_ve_hs_fark(self):
        import control_util as cu
        self.assertEqual(cu._kisa("abc", 10), "abc")
        self.assertEqual(cu._kisa("abcdefghij", 5), "abcd…")
        self.assertEqual(cu._kisa("a\nb"), "a b")
        self.assertEqual(cu._hs_fark((0.0, 0.0), (0.0, 0.0)), 0.0)
        # 350° ile 10° arası fark 20° olmalı (dairesel)
        self.assertAlmostEqual(cu._hs_fark((350.0, 0.0), (10.0, 0.0)), 16.0, places=6)
        self.assertAlmostEqual(cu._hs_fark((0.0, 100.0), (0.0, 0.0)), 4.0, places=6)

    def test_kapatma_cercevesi_sabit(self):
        import control_util as cu
        self.assertEqual(cu._kapatma_cercevesi(),
                         bytes([0xBC, 0x05, 0x06, 0x00, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x55]))


class BleIsciTestleri(unittest.TestCase):
    def test_worker_sinifi_ayni(self):
        import control_worker as cw
        self.assertIs(control.BleKontrol, cw.BleKontrol)
        self.assertTrue(issubclass(cw.BleKontrol, __import__("threading").Thread))

    def test_baslangic_durumu_ve_snapshot(self):
        import control_worker as cw
        b = cw.BleKontrol(None, {
            "tur": "anim", "anim": "candle", "rgb": [255, 87, 0],
            "parlaklik": 80, "tema_hiz": 1.5, "ekran_kaynak": "tum",
        })
        s = b.snapshot()
        self.assertEqual(s["tur"], "anim")
        self.assertEqual(s["anim"], "candle")
        self.assertEqual(s["rgb"], [255, 87, 0])
        self.assertEqual(s["parlaklik"], 80)
        self.assertEqual(s["tema_hiz"], 1.5)
        self.assertEqual(s["ekran_kaynak"], "tum")
        self.assertFalse(b.paylasim["bagli"])
        self.assertEqual(b.paylasim["metin"], "Başlatılıyor…")

    def test_gecersiz_baslangic_guvenli(self):
        import control_worker as cw
        b = cw.BleKontrol(None, {"tur": "anim", "anim": "yok", "efekt": 999,
                                 "parlaklik": 0, "ekran_kaynak": "xyz"})
        s = b.snapshot()
        self.assertEqual(s["tur"], "static")
        self.assertIsNone(s["anim"])
        self.assertIsNone(s["efekt"])
        # 0/None parlaklık varsayılan 100'e düşer (mevcut davranış), aşırı değer kırpılır
        self.assertEqual(s["parlaklik"], 100)
        self.assertEqual(s["ekran_kaynak"], "pencere")
        self.assertEqual(cw.BleKontrol(None, {"parlaklik": 250}).snapshot()["parlaklik"], 100)
        self.assertEqual(cw.BleKontrol(None, {"parlaklik": -5}).snapshot()["parlaklik"], 1)

    def test_anim_kare_renk_degisimini_guvenilir_yazar(self):
        import asyncio
        import control_worker as cw
        from strip import build_color_hs

        class SahteCihaz:
            def __init__(self):
                self.frames = []

            async def _write(self, frame, response=None):
                self.frames.append((frame, response))

        b = cw.BleKontrol(None, {"tur": "anim", "anim": "candle", "rgb": [255, 84, 0]})
        dev = SahteCihaz()
        asyncio.run(b._anim_kare(dev, zorla=True))
        eski_renk = build_color_hs(b.h, b.s)
        # Başlangıçta renk çerçevesi tekrarlı (2 kez) gider; parlaklık da tekrarlı gider
        self.assertEqual(sum(1 for f, _r in dev.frames if f == eski_renk), 2)
        dev.frames.clear()

        # Hareket sürerken yeni renk seçilir
        b.komut_gonder("renk", 150, 255, 64)
        kuyruk, b._kuyruk = b._kuyruk, []

        async def isle():
            for k in kuyruk:
                await b._komut(dev, k)

        asyncio.run(isle())
        yeni_renk = build_color_hs(b.h, b.s)
        self.assertNotEqual(yeni_renk, eski_renk)
        # Yeni renk tek yanıtsız yazılmaz; tekrarlı olarak yazılır
        self.assertEqual(sum(1 for f, _r in dev.frames if f == yeni_renk), 2)

        # Aynı renkle sonraki animasyon karesi gereksiz renk çerçevesi yazmaz
        dev.frames.clear()
        asyncio.run(b._anim_kare(dev))
        self.assertEqual(sum(1 for f, _r in dev.frames if f == yeni_renk), 0)

    def test_komut_kuyrugu_ve_birak(self):
        import control_worker as cw
        b = cw.BleKontrol(None, {})
        b.komut_gonder("renk", 1, 2, 3)
        b.komut_gonder("parlaklik", 50)
        self.assertEqual(len(b._kuyruk), 2)
        b.birak()
        self.assertTrue(b.birak_mi())
        self.assertEqual(b._kuyruk, [])
        b.devral()
        self.assertFalse(b.birak_mi())
        b.komut_gonder("ac")
        self.assertEqual(b._kuyruk, [("ac",)])
        b._dur = True
        b.komut_gonder("kapali")
        self.assertEqual(len(b._kuyruk), 1)


class StilWidgetTestleri(unittest.TestCase):
    def test_stil_olcek_ve_fontlar_canli(self):
        import control_style as stil
        import control_widgets as cw
        eski = stil.OLCEK
        try:
            stil.OLCEK = 1.0
            self.assertEqual(stil.S(100), 100)
            self.assertEqual(stil.S(0), 1)
            stil.OLCEK = 1.5
            self.assertEqual(stil.S(100), 150)
            px = stil.f_g(10)[1]
            self.assertEqual(px, -max(6, int(round(10 * (96.0 / 72.0) * 1.5))))
            self.assertEqual(stil.f_g(10)[0], stil.F_GOVDE)
            self.assertEqual(stil.f_m(10, True)[2], "bold")
        finally:
            stil.OLCEK = eski
        # control.py aynı stilleri ve widget sınıflarını sunar
        self.assertIs(control.S, stil.S)
        self.assertIs(control.Dugme, cw.Dugme)
        self.assertIs(control.Pil, cw.Pil)
        self.assertIs(control.Kaydirak, cw.Kaydirak)
        self.assertIs(control.YuvarlakKart, cw.YuvarlakKart)
        self.assertIs(control._Ipucu, cw._Ipucu)
        self.assertIs(control._gradyan_ciz, cw._gradyan_ciz)

    def test_karistir_yardimcisi(self):
        import control_util as cu
        self.assertEqual(cu._karistir((0, 0, 0), (100, 200, 50), 0.5), (50, 100, 25))
        self.assertEqual(cu._karistir((10, 20, 30), (40, 50, 60), 0.0), (10, 20, 30))
        self.assertEqual(cu._karistir((10, 20, 30), (40, 50, 60), 1.0), (40, 50, 60))
        self.assertIs(control._karistir, cu._karistir)


class OpenRgbSunucuTestleri(unittest.TestCase):
    def setUp(self):
        self._eski = (case_lights._sunucu_pid, case_lights._sunucu_bekleme,
                      case_lights._sunucu_son_deneme)
        case_lights._sunucu_pid = None
        case_lights._sunucu_bekleme = 0.0
        case_lights._sunucu_son_deneme = 0.0

    def tearDown(self):
        (case_lights._sunucu_pid, case_lights._sunucu_bekleme,
         case_lights._sunucu_son_deneme) = self._eski

    def test_port_acik_orgb_el_sikismasi_gonderir(self):
        gonderilen = []
        sinif = self

        class SahteSoket:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def settimeout(self, t):
                sinif.timeout = t

            def sendall(self, veri):
                gonderilen.append(veri)

            def recv(self, n):
                return b"ORGB" + b"\x00" * 12

        from unittest import mock
        with mock.patch.object(case_lights.socket, "create_connection", return_value=SahteSoket()):
            self.assertTrue(case_lights.port_acik())
        self.assertTrue(gonderilen and gonderilen[0][:4] == b"ORGB")
        with mock.patch.object(case_lights.socket, "create_connection", side_effect=OSError("yok")):
            self.assertFalse(case_lights.port_acik())

    def test_zaman_asiminda_openrgb_kapatilir_ve_geri_cekilir(self):
        from unittest import mock
        oldurulen = []
        popen_sayisi = []

        class SahteSurec:
            pid = 4242

            def poll(self):
                return None

            def wait(self, timeout=None):
                return 0

        def sahte_popen(*a, **k):
            popen_sayisi.append(a)
            return SahteSurec()

        with mock.patch.object(case_lights, "port_acik", return_value=False), \
             mock.patch.object(case_lights, "_port_dinleyen_pid", return_value=None), \
             mock.patch.object(case_lights, "_openrgb_pidleri", return_value=[]), \
             mock.patch.object(case_lights, "openrgb_yolu", return_value=Path("C:/sahte/OpenRGB.exe")), \
             mock.patch.object(case_lights.subprocess, "Popen", side_effect=sahte_popen), \
             mock.patch.object(case_lights, "_surec_oldur", side_effect=oldurulen.append):
            self.assertFalse(case_lights.sunucu_hazirla(zaman_asimi=0.05))
            self.assertEqual(oldurulen, [4242])
            self.assertIsNone(case_lights._sunucu_pid)
            self.assertEqual(case_lights._sunucu_bekleme, case_lights._SUNUCU_BEKLEME_ILK)
            # Hemen ikinci deneme yeni OpenRGB.exe başlatmamalı
            self.assertFalse(case_lights.sunucu_hazirla(zaman_asimi=0.05))
            self.assertEqual(len(popen_sayisi), 1)

    def test_takilmis_dinleyici_openrgb_kapatilir(self):
        from unittest import mock
        oldurulen = []

        aramalar = iter([777, 777, None])

        def sahte_dinleyen(port=case_lights.OPENRGB_PORT):
            return next(aramalar, None)

        with mock.patch.object(case_lights, "port_acik", return_value=False), \
             mock.patch.object(case_lights, "_port_dinleyen_pid", side_effect=sahte_dinleyen), \
             mock.patch.object(case_lights, "_openrgb_pidleri", return_value=[777]), \
             mock.patch.object(case_lights, "_surec_oldur", side_effect=oldurulen.append), \
             mock.patch.object(case_lights, "openrgb_yolu", return_value=None):
            self.assertFalse(case_lights.sunucu_hazirla(zaman_asimi=0.05))
        self.assertIn(777, oldurulen)


if __name__ == "__main__":
    unittest.main()
