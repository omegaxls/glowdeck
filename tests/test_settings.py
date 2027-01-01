# -*- coding: utf-8 -*-
"""GlowDeck ayar şeması testleri (donanım gerektirmez).

Çalıştırma:
    .venv\\Scripts\\python.exe -X utf8 -m unittest tests.test_settings -v
"""
import copy
import json
import sys
import unittest
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK) not in sys.path:
    sys.path.insert(0, str(KOK))

import ambience
import settings_schema as ss

SABLON_DOSYA = KOK / "settings.default.json"


class ModDuzeltTestleri(unittest.TestCase):
    def test_eski_mod_adlari_cevrilir(self):
        for eski, yeni in ss.ESKI_MODLAR.items():
            with self.subTest(eski=eski):
                self.assertEqual(ss.mod_duzelt(eski), yeni)

    def test_yeni_mod_adlari_degismez(self):
        for yeni in ss.ESKI_MODLAR.values():
            with self.subTest(mod=yeni):
                self.assertEqual(ss.mod_duzelt(yeni), yeni)

    def test_buyuk_kucuk_harf_ve_bosluk_normalize_edilir(self):
        self.assertEqual(ss.mod_duzelt("  PENCERE "), "window")
        self.assertEqual(ss.mod_duzelt("Dune"), "dune")
        self.assertEqual(ss.mod_duzelt("OYUN"), "game")

    def test_bos_ve_none_varsayilana_duser(self):
        self.assertEqual(ss.mod_duzelt(None), "window")
        self.assertEqual(ss.mod_duzelt(""), "window")
        self.assertEqual(ss.mod_duzelt("   "), "window")
        self.assertEqual(ss.mod_duzelt(None, "dune"), "dune")
        self.assertEqual(ss.mod_duzelt("  ", "edge"), "edge")

    def test_bos_varsayilan_parametresi_bos_doner(self):
        # ambience._mod_arg bu kullanımla geçersiz modu yakalıyor
        self.assertEqual(ss.mod_duzelt("", ""), "")


class KaynakDuzeltTestleri(unittest.TestCase):
    def test_eski_girdi_degeri_input_olur(self):
        self.assertEqual(ss.kaynak_duzelt("girdi"), "input")
        self.assertEqual(ss.kaynak_duzelt(" GIRDI "), "input")

    def test_loopback_ve_input_degismez(self):
        self.assertEqual(ss.kaynak_duzelt("loopback"), "loopback")
        self.assertEqual(ss.kaynak_duzelt("input"), "input")
        self.assertEqual(ss.kaynak_duzelt("Loopback"), "loopback")

    def test_bos_ve_none_loopbacka_duser(self):
        for deger in (None, "", "   "):
            with self.subTest(deger=deger):
                self.assertEqual(ss.kaynak_duzelt(deger), "loopback")


class AyarDuzeltTestleri(unittest.TestCase):
    def test_none_ve_bos_sozluk(self):
        self.assertEqual(ss.ayar_duzelt(None), {})
        self.assertEqual(ss.ayar_duzelt({}), {})

    def test_eski_anahtarlar_yeni_adlara_tasinir(self):
        ham = {
            "mod": "oyun", "fps_oyun": 30, "parlaklik": 50, "tam_parlaklik": False,
            "doygunluk": 1.2, "yumusatma": 0.2, "min_parlaklik": 6, "esik": 9,
            "cikista_kapat": True, "kilitte_kapat": False, "yeniden_baglan_sn": 7,
            "muzik_kaynak": "girdi", "muzik_girdi": "USB Mic",
            "otomatik_baslat_mod": "film",
        }
        self.assertEqual(ss.ayar_duzelt(ham), {
            "mode": "game", "fps_game": 30, "brightness": 50, "full_brightness": False,
            "saturation": 1.2, "smoothing": 0.2, "min_brightness": 6, "threshold": 9,
            "turn_off_on_exit": True, "turn_off_on_lock": False, "reconnect_seconds": 7,
            "music_source": "input", "music_input": "USB Mic", "autostart_mode": "movie",
        })

    def test_eski_anahtarlar_sonucta_kalmaz(self):
        e = ss.ayar_duzelt({eski: 1 for eski in ss.ESKI_ANAHTARLAR})
        for eski in ss.ESKI_ANAHTARLAR:
            self.assertNotIn(eski, e)

    def test_yeni_anahtar_eski_anahtari_ezer(self):
        e = ss.ayar_duzelt({"brightness": 80, "parlaklik": 20})
        self.assertEqual(e["brightness"], 80)
        self.assertNotIn("parlaklik", e)

    def test_yalniz_eski_anahtar_tasinir(self):
        e = ss.ayar_duzelt({"parlaklik": 20})
        self.assertEqual(e, {"brightness": 20})

    def test_girdi_sozlugu_degistirilmez(self):
        ham = {"mod": "oyun", "parlaklik": 10, "muzik_kaynak": "girdi"}
        kopya = copy.deepcopy(ham)
        ss.ayar_duzelt(ham)
        self.assertEqual(ham, kopya)

    def test_bilinmeyen_anahtarlar_korunur(self):
        e = ss.ayar_duzelt({"openrgb_exe": "C:/OpenRGB.exe", "ozel_alan": 5})
        self.assertEqual(e, {"openrgb_exe": "C:/OpenRGB.exe", "ozel_alan": 5})

    def test_eksik_anahtar_varsayilan_uretmez(self):
        # Varsayılanları ambience.ayar_yukle ekler; şema yeni anahtar uydurmaz.
        self.assertEqual(ss.ayar_duzelt({"brightness": 50}), {"brightness": 50})

    def test_mod_ve_autostart_mode_normalize_edilir(self):
        e = ss.ayar_duzelt({"mode": " Pencere ", "autostart_mode": "EDGE"})
        self.assertEqual(e["mode"], "window")
        self.assertEqual(e["autostart_mode"], "edge")

    def test_autostart_mode_none_varsayilana_duser(self):
        e = ss.ayar_duzelt({"autostart_mode": None})
        self.assertEqual(e["autostart_mode"], "window")
        self.assertEqual(ss.ayar_duzelt({"autostart_mode": "bilinmeyen"})["autostart_mode"], "window")
        self.assertEqual(ss.ayar_duzelt({"mode": None})["mode"], "window")
        self.assertEqual(ss.ayar_duzelt({"mode": "xyz"})["mode"], "window")

    def test_music_source_normalize_edilir(self):
        self.assertEqual(ss.ayar_duzelt({"music_source": "girdi"})["music_source"], "input")
        self.assertEqual(ss.ayar_duzelt({"music_source": "Loopback"})["music_source"], "loopback")
        self.assertEqual(ss.ayar_duzelt({"music_source": None})["music_source"], "loopback")


class DogrulamaTestleri(unittest.TestCase):
    def test_sozluk_olmayan_girdi_guvenli(self):
        for deger in ([1, 2], "metin", 5, 3.14, True):
            with self.subTest(deger=deger):
                self.assertEqual(ss.ayar_duzelt(deger), {})

    def test_bilinmeyen_mod_ve_kaynak_varsayilana_duser(self):
        self.assertEqual(ss.mod_duzelt("xyz"), "window")
        self.assertEqual(ss.mod_duzelt("xyz", ""), "")
        self.assertEqual(ss.mod_duzelt(123), "window")
        self.assertEqual(ss.kaynak_duzelt("hoparlor"), "loopback")
        self.assertEqual(ss.kaynak_duzelt(123), "loopback")

    def test_yeni_anahtar_none_ise_eski_deger_kullanilir(self):
        e = ss.ayar_duzelt({"brightness": None, "parlaklik": 20})
        self.assertEqual(e["brightness"], 20)
        self.assertNotIn("parlaklik", e)
        # yeni anahtar geçerliyse yine o kazanır
        e = ss.ayar_duzelt({"brightness": 80, "parlaklik": 20})
        self.assertEqual(e["brightness"], 80)

    def test_sayilar_araliga_kirpilir_ve_tip_dogrulanir(self):
        durumlar = [
            ({"brightness": 150}, "brightness", 100),
            ({"brightness": -5}, "brightness", 0),
            ({"brightness": "abc"}, "brightness", 100),
            ({"brightness": True}, "brightness", 100),
            ({"fps": 0}, "fps", 1),
            ({"fps": 99}, "fps", 60),
            ({"fps": "30"}, "fps", 30),
            ({"fps": 30.6}, "fps", 31),
            ({"fps_game": 1}, "fps_game", 1),
            ({"fps_game": 500}, "fps_game", 60),
            ({"saturation": 5}, "saturation", 2.0),
            ({"saturation": 0.1}, "saturation", 1.0),
            ({"saturation": "1.5"}, "saturation", 1.5),
            ({"smoothing": 0}, "smoothing", 0.1),
            ({"smoothing": 2}, "smoothing", 1.0),
            ({"smoothing": None}, "smoothing", 0.45),
            ({"min_brightness": 0}, "min_brightness", 1),
            ({"min_brightness": 500}, "min_brightness", 100),
            ({"threshold": -3}, "threshold", 0),
            ({"threshold": 999}, "threshold", 255),
            ({"reconnect_seconds": 0}, "reconnect_seconds", 1),
            ({"reconnect_seconds": 999}, "reconnect_seconds", 60),
            ({"reconnect_seconds": "hizli"}, "reconnect_seconds", 3),
            ({"monitor": -1}, "monitor", 0),
            ({"monitor": 99}, "monitor", 8),
            ({"monitor": "2"}, "monitor", 2),
        ]
        for ham, anahtar, beklenen in durumlar:
            with self.subTest(ham=ham):
                self.assertEqual(ss.ayar_duzelt(ham)[anahtar], beklenen)

    def test_bayraklar_guvenle_donusturulur(self):
        self.assertIs(ss.ayar_duzelt({"full_brightness": "false"})["full_brightness"], False)
        self.assertIs(ss.ayar_duzelt({"full_brightness": "true"})["full_brightness"], True)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_exit": 1})["turn_off_on_exit"], True)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_exit": 0})["turn_off_on_exit"], False)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_lock": "evet"})["turn_off_on_lock"], True)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_lock": "hayir"})["turn_off_on_lock"], False)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_exit": "belki"})["turn_off_on_exit"], False)
        self.assertIs(ss.ayar_duzelt({"turn_off_on_lock": None})["turn_off_on_lock"], True)
        self.assertIs(ss.ayar_duzelt({"full_brightness": None})["full_brightness"], True)

    def test_metinler_guvenle_donusturulur(self):
        self.assertEqual(ss.ayar_duzelt({"mac": None})["mac"], "")
        self.assertEqual(ss.ayar_duzelt({"mac": 123})["mac"], "123")
        self.assertEqual(ss.ayar_duzelt({"music_input": "  USB Mic  "})["music_input"], "USB Mic")
        self.assertEqual(ss.ayar_duzelt({"openrgb_exe": None})["openrgb_exe"], "")

    def test_varsayilan_verilince_eksikler_doldurulur(self):
        e = ss.ayar_duzelt({"mode": "oyun", "brightness": 250}, ambience.VARSAYILAN)
        self.assertEqual(set(e), set(ambience.VARSAYILAN))
        self.assertEqual(e["mode"], "game")
        self.assertEqual(e["brightness"], 100)
        self.assertEqual(e["smoothing"], ambience.VARSAYILAN["smoothing"])
        # bozuk girdi bile varsayılanların kopyasını döndürür
        self.assertEqual(ss.ayar_duzelt(["bozuk"], ambience.VARSAYILAN), ambience.VARSAYILAN)
        self.assertIsNot(ss.ayar_duzelt(None, ambience.VARSAYILAN), ambience.VARSAYILAN)

    def test_ayar_yukle_eksik_anahtarlari_tamamlar(self):
        import tempfile
        eski_dosya = ambience.AYAR_DOSYA
        try:
            with tempfile.TemporaryDirectory() as d:
                ambience.AYAR_DOSYA = Path(d) / "settings.json"
                ambience.AYAR_DOSYA.write_text('{"mode": "oyun", "parlaklik": 55, "esik": 999}',
                                               encoding="utf-8")
                a = ambience.ayar_yukle()
                self.assertEqual(a["mode"], "game")
                self.assertEqual(a["brightness"], 55)
                self.assertEqual(a["threshold"], 255)
                self.assertEqual(a["fps"], ambience.VARSAYILAN["fps"])
                self.assertEqual(a["autostart_mode"], "window")
                # düzeltilmiş dosya İngilizce ve tam olarak geri yazılır
                kayitli = json.loads(ambience.AYAR_DOSYA.read_text(encoding="utf-8"))
                self.assertEqual(kayitli, a)
                self.assertNotIn("parlaklik", kayitli)
        finally:
            ambience.AYAR_DOSYA = eski_dosya


class SablonTestleri(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with SABLON_DOSYA.open(encoding="utf-8") as f:
            cls.sablon = json.load(f)

    def test_sablon_yeni_anahtarlarin_hepsini_icerir(self):
        eksik = set(ss.ESKI_ANAHTARLAR.values()) - set(self.sablon)
        self.assertEqual(eksik, set())

    def test_sablonda_eski_anahtar_yok(self):
        for eski in ss.ESKI_ANAHTARLAR:
            with self.subTest(anahtar=eski):
                self.assertNotIn(eski, self.sablon)

    def test_sablon_normalizasyonla_degismez(self):
        self.assertEqual(ss.ayar_duzelt(self.sablon), self.sablon)

    def test_sablon_mod_ve_kaynak_degerleri_gecerli(self):
        self.assertIn(self.sablon["mode"], ambience.MODLAR)
        self.assertIn(self.sablon["autostart_mode"], ambience.MODLAR)
        self.assertIn(self.sablon["music_source"], ("loopback", "input"))

    def test_sablon_tipleri(self):
        for anahtar in ("full_brightness", "turn_off_on_exit", "turn_off_on_lock"):
            with self.subTest(anahtar=anahtar):
                self.assertIsInstance(self.sablon[anahtar], bool)
        for anahtar in ("monitor", "fps", "fps_game", "brightness", "min_brightness",
                        "threshold", "reconnect_seconds"):
            with self.subTest(anahtar=anahtar):
                self.assertIsInstance(self.sablon[anahtar], int)
                self.assertNotIsInstance(self.sablon[anahtar], bool)
        for anahtar in ("saturation", "smoothing"):
            with self.subTest(anahtar=anahtar):
                self.assertIsInstance(self.sablon[anahtar], float)
        for anahtar in ("mac", "mode", "autostart_mode", "music_source", "music_input", "openrgb_exe"):
            with self.subTest(anahtar=anahtar):
                self.assertIsInstance(self.sablon[anahtar], str)

    def test_sablon_degerleri_arayuz_araliklarinda(self):
        # tray.py olcek_satiri (anahtar, alt, üst) aralıkları
        araliklar = {
            "fps_game": (5, 60),
            "brightness": (5, 100),
            "saturation": (1.0, 2.0),
            "smoothing": (0.1, 1.0),
            "threshold": (0, 20),
            "min_brightness": (1, 30),
        }
        for anahtar, (alt, ust) in araliklar.items():
            with self.subTest(anahtar=anahtar):
                self.assertGreaterEqual(self.sablon[anahtar], alt)
                self.assertLessEqual(self.sablon[anahtar], ust)
        self.assertGreater(self.sablon["fps"], 0)


class TutarlilikTestleri(unittest.TestCase):
    def test_eski_ve_yeni_anahtarlar_cakismaz(self):
        self.assertTrue(set(ss.ESKI_ANAHTARLAR).isdisjoint(ss.ESKI_ANAHTARLAR.values()))

    def test_mod_esleme_ambience_modlariyla_uyumlu(self):
        self.assertEqual(set(ss.ESKI_MODLAR.values()), set(ambience.MODLAR))

    def test_kaynak_esleme_gecerli_degerler(self):
        self.assertEqual(set(ss.ESKI_KAYNAKLAR.values()), {"input", "loopback"})

    def test_sablon_autostart_modu_kod_varsayilaniyla_ayni(self):
        # settings.default.json ile ambience.VARSAYILAN aynı otomatik başlatma modunu söylemeli
        with SABLON_DOSYA.open(encoding="utf-8") as f:
            sablon = json.load(f)
        self.assertEqual(sablon["autostart_mode"], ambience.VARSAYILAN["autostart_mode"])


if __name__ == "__main__":
    unittest.main()
