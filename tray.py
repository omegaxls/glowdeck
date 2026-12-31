"""GlowDeck tepsi simgesi + ayar paneli.

Sağ alttaki tepsi simgesine sağ tık: mod seç, duraklat, parlaklık, Ayarlar..., Çıkış.
Ayarlar penceresi tkinter ile açılır; Kaydet'e basınca settings.json yazılır ve
çalışan ambiyans anında yenilenir (kontrol["ayar_yenile"] = True).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from languages import T
from settings_schema import ayar_duzelt

MODLAR = [
    ("window", T("Pencere (ön plan)", "Window (foreground)")),
    ("game", T("Oyun", "Game")),
    ("movie", T("Film", "Movie")),
    ("music", T("Müzik", "Music")),
    ("dune", T("Dune (Arrakis)", "Dune (Arrakis)")),
    ("average", T("Ortalama", "Average")),
    ("dominant", T("Baskın", "Dominant")),
    ("edge", T("Kenar", "Edge")),
]
MOD_ETIKET = dict(MODLAR)
ETIKET_MOD = {v: k for k, v in MODLAR}
KAYNAKLAR = [("loopback", T("PC sesi (loopback)", "PC audio (loopback)")),
             ("input", T("Mikrofon / giriş", "Microphone / input"))]
KAYNAK_ETIKET = dict(KAYNAKLAR)
ETIKET_KAYNAK = {v: k for k, v in KAYNAKLAR}
PARLAKLIKLAR = (25, 50, 75, 100)


def _pystray_import():
    try:
        import pystray
        from PIL import Image, ImageDraw
        return pystray, Image, ImageDraw
    except Exception:
        return None, None, None


class Tepsi:
    def __init__(self, ayar_yolu: Path, kontrol: dict):
        self.ayar_yolu = Path(ayar_yolu)
        self.kontrol = kontrol
        self._pencere_acik = False
        self._icon = None

    # --- ayar dosyası -----------------------------------------------------

    def _ayar_oku(self) -> dict:
        try:
            return ayar_duzelt(json.loads(self.ayar_yolu.read_text(encoding="utf-8")))
        except Exception:
            return {}

    def _ayar_yaz(self, ayar: dict) -> None:
        gecici = self.ayar_yolu.with_suffix(".json.tmp")
        gecici.write_text(json.dumps(ayar, indent=4, ensure_ascii=False), encoding="utf-8")
        os.replace(gecici, self.ayar_yolu)

    def _durum(self) -> dict:
        return self.kontrol.get("durum") or {}

    def _aktif_mod(self) -> str:
        d = self._durum()
        return str(d.get("mode") or d.get("mod") or self._ayar_oku().get("mode") or "window")

    # --- menü eylemleri ---------------------------------------------------

    def _mod_sec(self, mod: str):
        def eylem(icon, item):
            a = self._ayar_oku()
            a["mode"] = mod
            a["autostart_mode"] = mod  # yeniden başlatmada da aynı mod açılsın
            self._ayar_yaz(a)
            self.kontrol["ayar_yenile"] = True
        return eylem

    def _parlaklik_sec(self, deger: int):
        def eylem(icon, item):
            a = self._ayar_oku()
            a["brightness"] = int(deger)
            self._ayar_yaz(a)
            self.kontrol["ayar_yenile"] = True
        return eylem

    def _duraklat(self, icon, item):
        self.kontrol["duraklat"] = not bool(self.kontrol.get("duraklat"))

    def _ayarlar(self, icon, item):
        if self._pencere_acik:
            return
        self._pencere_acik = True
        threading.Thread(target=self._ayar_penceresi, name="glowdeck-ayar", daemon=True).start()

    def _cikis(self, icon, item):
        self.kontrol["cikis"] = True

    def _durum_metni(self, item=None) -> str:
        d = self._durum()
        if not d:
            return T("Durum: başlatılıyor...", "Status: starting...")
        aktif = d.get("mode") or d.get("mod")
        etiket = MOD_ETIKET.get(aktif, aktif)
        parcalar = [str(etiket), f"{d.get('fps', '?')} fps"]
        takip = d.get("takip")
        if takip and takip not in ("tam ekran", "müzik (ses)"):
            parcalar.append(T(f"takip: {str(takip)[:30]}", f"tracking: {str(takip)[:30]}"))
        elif takip == "tam ekran" and (d.get("mode") or d.get("mod")) in ("window", "game"):
            parcalar.append(T("takip: tam ekran", "tracking: full screen"))
        if not d.get("bagli", True):
            parcalar.append(T("bağlantı yok", "disconnected"))
        if d.get("kilitli"):
            parcalar.append(T("ekran kilitli", "screen locked"))
        if d.get("duraklat"):
            parcalar.append(T("duraklatıldı", "paused"))
        return T("Durum: ", "Status: ") + " · ".join(parcalar)

    # --- simge ------------------------------------------------------------

    def _simge_olustur(self):
        pystray, Image, ImageDraw = _pystray_import()
        if Image is None:
            return None
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((3, 3, 61, 61), radius=14, fill=(14, 18, 24, 255),
                            outline=(52, 66, 84, 255), width=2)
        renkler = [(255, 70, 70), (80, 220, 120), (86, 150, 255)]
        for i, renk in enumerate(renkler):
            cx = 17 + i * 15
            d.ellipse((cx - 7, 25, cx + 7, 39), fill=renk)
            d.ellipse((cx - 3, 28, cx + 1, 32), fill=(255, 255, 255, 150))
        return img

    def basla(self) -> bool:
        pystray, _, _ = _pystray_import()
        if pystray is None:
            return False
        mod_items = [
            pystray.MenuItem(
                etiket,
                self._mod_sec(mod),
                checked=lambda item, m=mod: self._aktif_mod() == m,
                radio=True,
            )
            for mod, etiket in MODLAR
        ]
        par_items = []
        for deger in PARLAKLIKLAR:
            par_items.append(pystray.MenuItem(
                f"%{deger}",
                self._parlaklik_sec(deger),
                checked=lambda item, v=deger: int(self._ayar_oku().get("brightness", 100) or 0) == v,
                radio=True,
            ))
        menu = pystray.Menu(
            pystray.MenuItem(self._durum_metni, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(T("Mod", "Mode"), pystray.Menu(*mod_items)),
            pystray.MenuItem(T("Işıkları duraklat (geçici kapat)", "Pause lights (temporarily off)"),
                             self._duraklat,
                             checked=lambda item: bool(self.kontrol.get("duraklat"))),
            pystray.MenuItem(T("Parlaklık tavanı", "Brightness cap"), pystray.Menu(*par_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(T("Ayarlar...", "Settings..."), self._ayarlar),
            pystray.MenuItem(T("Çıkış (ambiyansı tamamen kapat)", "Exit (stop ambience completely)"),
                             self._cikis),
        )
        self._icon = pystray.Icon("glowdeck_ambiyans", self._simge_olustur(), "GlowDeck", menu)
        threading.Thread(target=self._icon.run, name="glowdeck-tepsi-loop", daemon=True).start()
        return True

    def durdur(self) -> None:
        try:
            if self._icon is not None:
                self._icon.stop()
        except Exception:
            pass
        self._icon = None

    # --- ayar penceresi (tkinter) ------------------------------------------

    def _ayar_penceresi(self) -> None:
        try:
            self._tk_calistir()
        except Exception:
            pass
        finally:
            self._pencere_acik = False

    def _tk_calistir(self) -> None:
        import tkinter as tk

        BG = "#11161d"
        KART = "#1a222c"
        FG = "#e7eef6"
        SOLUK = "#8fa3b8"
        VURGU = "#4fb3ff"

        ayar = dict(self._ayar_oku())
        root = tk.Tk()
        root.title(T("GlowDeck — Ayarlar", "GlowDeck — Settings"))
        root.configure(bg=BG)
        root.resizable(False, False)
        try:
            root.attributes("-topmost", True)
            root.after(250, lambda: root.attributes("-topmost", False))
        except Exception:
            pass

        genislik, yukseklik = 470, 660
        x = max(0, (root.winfo_screenwidth() - genislik) // 2)
        y = max(0, (root.winfo_screenheight() - yukseklik) // 2)
        root.geometry(f"{genislik}x{yukseklik}+{x}+{y}")

        baslik = tk.Label(root, text="GLOWDECK", bg=BG, fg=VURGU,
                          font=("Segoe UI", 15, "bold"))
        baslik.pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(root, text=T("Değişiklikler Kaydet'e basınca anında uygulanır.",
                              "Changes are applied immediately when you press Save."),
                 bg=BG, fg=SOLUK, font=("Segoe UI", 9)).pack(anchor="w", padx=18, pady=(2, 8))

        govde = tk.Frame(root, bg=KART, highlightbackground="#2a3644", highlightthickness=1)
        govde.pack(fill="both", expand=True, padx=14, pady=(0, 8))
        govde.columnconfigure(1, weight=1)

        satir = 0

        def etiket(metin: str):
            nonlocal satir
            l = tk.Label(govde, text=metin, bg=KART, fg=FG, font=("Segoe UI", 10), anchor="w")
            l.grid(row=satir, column=0, sticky="w", padx=(14, 8), pady=(9, 2))
            return l

        def olcek(anahtar: str, alt: float, ust: float, adim: float) -> tk.DoubleVar:
            var = tk.DoubleVar(value=float(ayar.get(anahtar, alt)))
            s = tk.Scale(govde, from_=alt, to=ust, resolution=adim, orient=tk.HORIZONTAL,
                         variable=var, bg=KART, fg=VURGU, troughcolor="#0c1117",
                         highlightthickness=0, bd=0, sliderrelief=tk.FLAT,
                         activebackground=VURGU, font=("Segoe UI", 9), length=250,
                         showvalue=True)
            s.grid(row=satir, column=1, sticky="ew", padx=(8, 14), pady=(6, 2))
            return var

        def olcek_satiri(metin: str, anahtar: str, alt: float, ust: float, adim: float) -> tk.DoubleVar:
            nonlocal satir
            etiket(metin)
            var = olcek(anahtar, alt, ust, adim)
            satir += 1
            return var

        # Mod
        etiket(T("Mod", "Mode"))
        mod_var = tk.StringVar(value=MOD_ETIKET.get(ayar.get("mode", "window"),
                                                    MOD_ETIKET["window"]))
        mod_menu = tk.OptionMenu(govde, mod_var, *[e for _, e in MODLAR])
        mod_menu.config(bg="#223041", fg=FG, activebackground=VURGU, activeforeground="#0b0f14",
                        highlightthickness=0, bd=0, font=("Segoe UI", 10), anchor="w",
                        width=22, relief=tk.FLAT)
        mod_menu["menu"].config(bg="#1c2632", fg=FG, activebackground=VURGU,
                                activeforeground="#0b0f14", font=("Segoe UI", 10))
        mod_menu.grid(row=satir, column=1, sticky="w", padx=(8, 14), pady=(7, 2))
        satir += 1

        # Müzik kaynağı
        etiket(T("Müzik kaynağı", "Music source"))
        kaynak_var = tk.StringVar(value=KAYNAK_ETIKET.get(ayar.get("music_source", "loopback"),
                                                         KAYNAK_ETIKET["loopback"]))
        kaynak_menu = tk.OptionMenu(govde, kaynak_var, *[e for _, e in KAYNAKLAR])
        kaynak_menu.config(bg="#223041", fg=FG, activebackground=VURGU, activeforeground="#0b0f14",
                           highlightthickness=0, bd=0, font=("Segoe UI", 10), anchor="w",
                           width=22, relief=tk.FLAT)
        kaynak_menu["menu"].config(bg="#1c2632", fg=FG, activebackground=VURGU,
                                   activeforeground="#0b0f14", font=("Segoe UI", 10))
        kaynak_menu.grid(row=satir, column=1, sticky="w", padx=(8, 14), pady=(7, 2))
        satir += 1

        fps_var = olcek_satiri(T("FPS (ekran modları)", "FPS (screen modes)"), "fps", 5, 60, 1)
        fps_oyun_var = olcek_satiri(T("Oyun modu FPS", "Game mode FPS"), "fps_game", 5, 60, 1)
        parlaklik_var = olcek_satiri(T("Parlaklık tavanı (%)", "Brightness cap (%)"), "brightness", 5, 100, 1)
        doygunluk_var = olcek_satiri(T("Renk doygunluğu", "Color saturation"), "saturation", 1.0, 2.0, 0.05)
        yumusatma_var = olcek_satiri(T("Yumuşatma (küçük = yavaş geçiş)",
                                       "Smoothing (smaller = slower transition)"),
                                     "smoothing", 0.1, 1.0, 0.05)
        esik_var = olcek_satiri(T("Değişim eşiği", "Change threshold"), "threshold", 0, 20, 1)
        min_par_var = olcek_satiri(T("En düşük parlaklık (%)", "Minimum brightness (%)"),
                                   "min_brightness", 1, 30, 1)

        # bayraklar
        tk.Frame(govde, bg="#2a3644", height=1).grid(row=satir, column=0, columnspan=2,
                                                    sticky="ew", padx=14, pady=(10, 4))
        satir += 1
        tam_var = tk.BooleanVar(value=bool(ayar.get("full_brightness", True)))
        kilit_var = tk.BooleanVar(value=bool(ayar.get("turn_off_on_lock", True)))
        cikis_var = tk.BooleanVar(value=bool(ayar.get("turn_off_on_exit", False)))
        for metin, var in (
            (T("Her zaman tam parlaklık", "Always full brightness"), tam_var),
            (T("Ekran kilitlenince ışıkları kapat", "Turn lights off when screen is locked"), kilit_var),
            (T("Çıkışta şeridi kapat", "Turn strip off on exit"), cikis_var),
        ):
            cb = tk.Checkbutton(govde, text=metin, variable=var, bg=KART, fg=FG,
                                selectcolor="#223041", activebackground=KART, activeforeground=FG,
                                highlightthickness=0, font=("Segoe UI", 10), anchor="w")
            cb.grid(row=satir, column=0, columnspan=2, sticky="w", padx=(10, 14), pady=2)
            satir += 1

        not_text = T("Not: Oyun, Film, Müzik ve Dune profilleri doygunluk / yumuşatma gibi bazı değerleri\n"
                     "kendine göre ayarlar. Parlaklık tavanı tüm modlarda geçerlidir.",
                     "Note: Game, Movie, Music and Dune profiles override some values such as saturation /\n"
                     "smoothing. The brightness cap applies to every mode.")
        tk.Label(govde, text=not_text, bg=KART, fg=SOLUK, justify="left",
                 font=("Segoe UI", 8)).grid(row=satir, column=0, columnspan=2, sticky="w",
                                            padx=14, pady=(8, 10))
        satir += 1

        alt = tk.Frame(root, bg=BG)
        alt.pack(fill="x", padx=14, pady=(0, 12))
        durum_var = tk.StringVar(value="")

        def kaydet():
            try:
                a = dict(self._ayar_oku())
                a["mode"] = ETIKET_MOD.get(mod_var.get(), "window")
                a["autostart_mode"] = a["mode"]
                a["music_source"] = ETIKET_KAYNAK.get(kaynak_var.get(), "loopback")
                a["fps"] = int(round(float(fps_var.get())))
                a["fps_game"] = int(round(float(fps_oyun_var.get())))
                a["brightness"] = int(round(float(parlaklik_var.get())))
                a["saturation"] = round(float(doygunluk_var.get()), 2)
                a["smoothing"] = round(float(yumusatma_var.get()), 2)
                a["threshold"] = int(round(float(esik_var.get())))
                a["min_brightness"] = int(round(float(min_par_var.get())))
                a["full_brightness"] = bool(tam_var.get())
                a["turn_off_on_lock"] = bool(kilit_var.get())
                a["turn_off_on_exit"] = bool(cikis_var.get())
                self._ayar_yaz(a)
                self.kontrol["ayar_yenile"] = True
                durum_var.set(T("Kaydedildi — hemen uygulandı ✓", "Saved — applied immediately ✓"))
            except Exception as e:
                durum_var.set(T(f"Hata: {e}", f"Error: {e}"))

        tk.Button(alt, text=T("Kaydet", "Save"), command=kaydet, bg=VURGU, fg="#08121a",
                  activebackground="#8fd0ff", activeforeground="#08121a", relief=tk.FLAT,
                  font=("Segoe UI", 10, "bold"), padx=18, pady=6, cursor="hand2").pack(side="right")
        tk.Button(alt, text=T("Kapat", "Close"), command=root.destroy, bg="#223041", fg=FG,
                  activebackground="#32465d", activeforeground=FG, relief=tk.FLAT,
                  font=("Segoe UI", 10), padx=16, pady=6, cursor="hand2").pack(side="right", padx=8)
        tk.Label(alt, textvariable=durum_var, bg=BG, fg="#7ee787",
                 font=("Segoe UI", 9)).pack(side="left")

        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.mainloop()
