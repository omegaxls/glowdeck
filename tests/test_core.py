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


if __name__ == "__main__":
    unittest.main()
