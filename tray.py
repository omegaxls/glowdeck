"""MR Star LED tepsi simgesi + ayar paneli.

Sağ alttaki tepsi simgesine sağ tık: mod seç, duraklat, parlaklık, Ayarlar..., Çıkış.
Ayarlar penceresi tkinter ile açılır; Kaydet'e basınca settings.json yazılır ve
çalışan ambiyans anında yenilenir (kontrol["ayar_yenile"] = True).
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

MODLAR = [
    ("pencere", "Pencere (ön plan)"),
    ("oyun", "Oyun"),
    ("film", "Film"),
    ("muzik", "Müzik"),
    ("dune", "Dune (Arrakis)"),
    ("ortalama", "Ortalama"),
    ("baskin", "Baskın"),
    ("kenar", "Kenar"),
]
MOD_ETIKET = dict(MODLAR)
ETIKET_MOD = {v: k for k, v in MODLAR}
KAYNAKLAR = [("loopback", "PC sesi (loopback)"), ("girdi", "Mikrofon / giriş")]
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
            return json.loads(self.ayar_yolu.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _ayar_yaz(self, ayar: dict) -> None:
        gecici = self.ayar_yolu.with_suffix(".json.tmp")
        gecici.write_text(json.dumps(ayar, indent=4, ensure_ascii=False), encoding="utf-8")
        os.replace(gecici, self.ayar_yolu)

    def _durum(self) -> dict:
        return self.kontrol.get("durum") or {}

    def _aktif_mod(self) -> str:
        return str(self._durum().get("mod") or self._ayar_oku().get("mod") or "pencere")

    # --- menü eylemleri ---------------------------------------------------

    def _mod_sec(self, mod: str):
        def eylem(icon, item):
            a = self._ayar_oku()
            a["mod"] = mod
            a["otomatik_baslat_mod"] = mod  # yeniden başlatmada da aynı mod açılsın
            self._ayar_yaz(a)
            self.kontrol["ayar_yenile"] = True
        return eylem

    def _parlaklik_sec(self, deger: int):
        def eylem(icon, item):
            a = self._ayar_oku()
            a["parlaklik"] = int(deger)
            self._ayar_yaz(a)
            self.kontrol["ayar_yenile"] = True
        return eylem

    def _duraklat(self, icon, item):
        self.kontrol["duraklat"] = not bool(self.kontrol.get("duraklat"))

    def _ayarlar(self, icon, item):
        if self._pencere_acik:
            return
        self._pencere_acik = True
        threading.Thread(target=self._ayar_penceresi, name="mrstar-ayar", daemon=True).start()

    def _cikis(self, icon, item):
        self.kontrol["cikis"] = True

    def _durum_metni(self, item=None) -> str:
        d = self._durum()
        if not d:
            return "Durum: başlatılıyor..."
        etiket = MOD_ETIKET.get(d.get("mod"), d.get("mod"))
        parcalar = [str(etiket), f"{d.get('fps', '?')} fps"]
        takip = d.get("takip")
        if takip and takip not in ("tam ekran", "müzik (ses)"):
            parcalar.append(f"takip: {str(takip)[:30]}")
        elif takip == "tam ekran" and d.get("mod") in ("pencere", "oyun"):
            parcalar.append("takip: tam ekran")
        if not d.get("bagli", True):
            parcalar.append("bağlantı yok")
        if d.get("kilitli"):
            parcalar.append("ekran kilitli")
        if d.get("duraklat"):
            parcalar.append("duraklatıldı")
        return "Durum: " + " · ".join(parcalar)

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
                checked=lambda item, v=deger: int(self._ayar_oku().get("parlaklik", 100) or 0) == v,
                radio=True,
            ))
        menu = pystray.Menu(
            pystray.MenuItem(self._durum_metni, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Mod", pystray.Menu(*mod_items)),
            pystray.MenuItem("Işıkları duraklat (geçici kapat)", self._duraklat,
                             checked=lambda item: bool(self.kontrol.get("duraklat"))),
            pystray.MenuItem("Parlaklık tavanı", pystray.Menu(*par_items)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Ayarlar...", self._ayarlar),
            pystray.MenuItem("Çıkış (ambiyansı tamamen kapat)", self._cikis),
        )
        self._icon = pystray.Icon("mrstar-led", self._simge_olustur(), "MR Star LED", menu)
        threading.Thread(target=self._icon.run, name="mrstar-tepsi-loop", daemon=True).start()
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
        root.title("MR Star LED — Ayarlar")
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

        baslik = tk.Label(root, text="MR STAR LED", bg=BG, fg=VURGU,
                          font=("Segoe UI", 15, "bold"))
        baslik.pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(root, text="Değişiklikler Kaydet'e basınca anında uygulanır.",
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
        etiket("Mod")
        mod_var = tk.StringVar(value=MOD_ETIKET.get(ayar.get("mod", "pencere"), "Pencere (ön plan)"))
        mod_menu = tk.OptionMenu(govde, mod_var, *[e for _, e in MODLAR])
        mod_menu.config(bg="#223041", fg=FG, activebackground=VURGU, activeforeground="#0b0f14",
                        highlightthickness=0, bd=0, font=("Segoe UI", 10), anchor="w",
                        width=22, relief=tk.FLAT)
        mod_menu["menu"].config(bg="#1c2632", fg=FG, activebackground=VURGU,
                                activeforeground="#0b0f14", font=("Segoe UI", 10))
        mod_menu.grid(row=satir, column=1, sticky="w", padx=(8, 14), pady=(7, 2))
        satir += 1

        # Müzik kaynağı
        etiket("Müzik kaynağı")
        kaynak_var = tk.StringVar(value=KAYNAK_ETIKET.get(ayar.get("muzik_kaynak", "loopback"),
                                                         "PC sesi (loopback)"))
        kaynak_menu = tk.OptionMenu(govde, kaynak_var, *[e for _, e in KAYNAKLAR])
        kaynak_menu.config(bg="#223041", fg=FG, activebackground=VURGU, activeforeground="#0b0f14",
                           highlightthickness=0, bd=0, font=("Segoe UI", 10), anchor="w",
                           width=22, relief=tk.FLAT)
        kaynak_menu["menu"].config(bg="#1c2632", fg=FG, activebackground=VURGU,
                                   activeforeground="#0b0f14", font=("Segoe UI", 10))
        kaynak_menu.grid(row=satir, column=1, sticky="w", padx=(8, 14), pady=(7, 2))
        satir += 1

        fps_var = olcek_satiri("FPS (ekran modları)", "fps", 5, 60, 1)
        fps_oyun_var = olcek_satiri("Oyun modu FPS", "fps_oyun", 5, 60, 1)
        parlaklik_var = olcek_satiri("Parlaklık tavanı (%)", "parlaklik", 5, 100, 1)
        doygunluk_var = olcek_satiri("Renk doygunluğu", "doygunluk", 1.0, 2.0, 0.05)
        yumusatma_var = olcek_satiri("Yumuşatma (küçük = yavaş geçiş)", "yumusatma", 0.1, 1.0, 0.05)
        esik_var = olcek_satiri("Değişim eşiği", "esik", 0, 20, 1)
        min_par_var = olcek_satiri("En düşük parlaklık (%)", "min_parlaklik", 1, 30, 1)

        # bayraklar
        tk.Frame(govde, bg="#2a3644", height=1).grid(row=satir, column=0, columnspan=2,
                                                    sticky="ew", padx=14, pady=(10, 4))
        satir += 1
        tam_var = tk.BooleanVar(value=bool(ayar.get("tam_parlaklik", True)))
        kilit_var = tk.BooleanVar(value=bool(ayar.get("kilitte_kapat", True)))
        cikis_var = tk.BooleanVar(value=bool(ayar.get("cikista_kapat", False)))
        for metin, var in (
            ("Her zaman tam parlaklık", tam_var),
            ("Ekran kilitlenince ışıkları kapat", kilit_var),
            ("Çıkışta şeridi kapat", cikis_var),
        ):
            cb = tk.Checkbutton(govde, text=metin, variable=var, bg=KART, fg=FG,
                                selectcolor="#223041", activebackground=KART, activeforeground=FG,
                                highlightthickness=0, font=("Segoe UI", 10), anchor="w")
            cb.grid(row=satir, column=0, columnspan=2, sticky="w", padx=(10, 14), pady=2)
            satir += 1

        not_text = ("Not: Oyun, Film, Müzik ve Dune profilleri doygunluk / yumuşatma gibi bazı değerleri\n"
                    "kendine göre ayarlar. Parlaklık tavanı tüm modlarda geçerlidir.")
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
                a["mod"] = ETIKET_MOD.get(mod_var.get(), "pencere")
                a["otomatik_baslat_mod"] = a["mod"]
                a["muzik_kaynak"] = ETIKET_KAYNAK.get(kaynak_var.get(), "loopback")
                a["fps"] = int(round(float(fps_var.get())))
                a["fps_oyun"] = int(round(float(fps_oyun_var.get())))
                a["parlaklik"] = int(round(float(parlaklik_var.get())))
                a["doygunluk"] = round(float(doygunluk_var.get()), 2)
                a["yumusatma"] = round(float(yumusatma_var.get()), 2)
                a["esik"] = int(round(float(esik_var.get())))
                a["min_parlaklik"] = int(round(float(min_par_var.get())))
                a["tam_parlaklik"] = bool(tam_var.get())
                a["kilitte_kapat"] = bool(kilit_var.get())
                a["cikista_kapat"] = bool(cikis_var.get())
                self._ayar_yaz(a)
                self.kontrol["ayar_yenile"] = True
                durum_var.set("Kaydedildi — hemen uygulandı ✓")
            except Exception as e:
                durum_var.set(f"Hata: {e}")

        tk.Button(alt, text="Kaydet", command=kaydet, bg=VURGU, fg="#08121a",
                  activebackground="#8fd0ff", activeforeground="#08121a", relief=tk.FLAT,
                  font=("Segoe UI", 10, "bold"), padx=18, pady=6, cursor="hand2").pack(side="right")
        tk.Button(alt, text="Kapat", command=root.destroy, bg="#223041", fg=FG,
                  activebackground="#32465d", activeforeground=FG, relief=tk.FLAT,
                  font=("Segoe UI", 10), padx=16, pady=6, cursor="hand2").pack(side="right", padx=8)
        tk.Label(alt, textvariable=durum_var, bg=BG, fg="#7ee787",
                 font=("Segoe UI", 9)).pack(side="left")

        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.mainloop()
