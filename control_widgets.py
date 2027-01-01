# -*- coding: utf-8 -*-
"""GlowDeck özel Tk widget'ları: yuvarlak kart, düğme, hap, kaydırak, ipucu, form parçaları.

Stil değerlerini `control_style.py`'den canlı okur (ölçek/font değişince yeni
widget'lar güncel değerleri kullanır).
"""
from __future__ import annotations

import tkinter as tk

from control_style import (ACCENT, ACCENT_DIM, ACCENT_DIM_HOVER, BG, BORDER,
                            BORDER_HOVER, CARD, CARD2, CARD3, CARD_HOVER, DIM, FG,
                            MUTED, TRACK, WARN, _AYNI, S, f_g, f_m)
from control_util import _karistir, hex_rgb, rgb_hex


def _yuvarlak_yol(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                  r: float, renk: str) -> None:
    """Yuvarlak köşeli dikdörtgeni tek renkle doldurur."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r <= 0.5:
        cv.create_rectangle(x0, y0, x1, y1, fill=renk, outline="")
        return
    cv.create_rectangle(x0 + r, y0, x1 - r, y1, fill=renk, outline="")
    cv.create_rectangle(x0, y0 + r, x1, y1 - r, fill=renk, outline="")
    cv.create_oval(x0, y0, x0 + 2 * r, y0 + 2 * r, fill=renk, outline="")
    cv.create_oval(x1 - 2 * r, y0, x1, y0 + 2 * r, fill=renk, outline="")
    cv.create_oval(x0, y1 - 2 * r, x0 + 2 * r, y1, fill=renk, outline="")
    cv.create_oval(x1 - 2 * r, y1 - 2 * r, x1, y1, fill=renk, outline="")


def _yuvarlak_ciz(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                  r: float, fill: str, outline: str | None = None,
                  kalinlik: int = 1) -> None:
    """Yuvarlak köşeli dikdörtgen; istenirse ince çerçeveli."""
    if outline:
        k = max(1, int(kalinlik))
        for i in range(k):
            _yuvarlak_yol(cv, x0 + i, y0 + i, x1 - i, y1 - i, max(0.0, r - i), outline)
        _yuvarlak_yol(cv, x0 + k, y0 + k, x1 - k, y1 - k, max(0.0, r - k), fill)
    else:
        _yuvarlak_yol(cv, x0, y0, x1, y1, r, fill)


def _font_olcusu(font, metin: str) -> int:
    try:
        from tkinter import font as tkfont
        return tkfont.Font(font=font).measure(metin)
    except Exception:
        return len(metin) * 7


# Titreşimsiz (anti-aliased) yuvarlak biçimler: Tk Canvas çizimleri kenarları testere dişi
# gibi bırakıyordu; PIL ile büyük çizip küçülterek pürüzsüz görüntü üretiyoruz.
_FOTO_CACHE: dict = {}
_FOTO_MODUL = None


def _foto_modulu():
    global _FOTO_MODUL
    if _FOTO_MODUL is None:
        try:
            from PIL import Image, ImageDraw, ImageTk
            _FOTO_MODUL = (Image, ImageDraw, ImageTk)
        except Exception:
            _FOTO_MODUL = False
    return _FOTO_MODUL or None


def _yuvarlak_foto(w, h, r, dolgu: str, bg: str, kenar: str | None = None,
                   kalinlik: int = 1):
    """Köşeleri yumuşatılmış yuvarlak dikdörtgen görüntüsü (yoksa None)."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    w, h = max(1, int(round(w))), max(1, int(round(h)))
    r = max(0.0, min(float(r), w / 2.0, h / 2.0))
    kalinlik = max(1, int(kalinlik))
    anahtar = ("yuvarlak", w, h, round(r, 2), dolgu, bg, kenar, kalinlik)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    if len(_FOTO_CACHE) > 600:
        _FOTO_CACHE.clear()
    olcek = 4 if max(w, h) <= 240 else (3 if max(w, h) <= 720 else 2)
    W, H, R = w * olcek, h * olcek, r * olcek
    try:
        img = Image.new("RGB", (W, H), bg)
        d = ImageDraw.Draw(img)
        if kenar:
            k = max(1, int(round(kalinlik * olcek)))
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=R, fill=kenar)
            d.rounded_rectangle((k, k, W - 1 - k, H - 1 - k),
                                radius=max(0.0, R - k), fill=dolgu)
        else:
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=R, fill=dolgu)
        img = img.resize((w, h), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


def _daire_foto(cap: int, renk: str):
    """Köşeleri yumuşatılmış küçük daire (saydam zeminli)."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    cap = max(1, int(cap))
    anahtar = ("daire", cap, renk)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    olcek = 4
    B = cap * olcek
    try:
        img = Image.new("RGBA", (B, B), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse((0, 0, B - 1, B - 1), fill=renk)
        img = img.resize((cap, cap), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


def _logo_foto(boyut: int):
    """Başlıktaki marka simgesi: yuvarlak koyu kare + ışıyan üç renkli nokta."""
    mod = _foto_modulu()
    if not mod:
        return None
    Image, ImageDraw, ImageTk = mod
    boyut = max(8, int(boyut))
    anahtar = ("logo", boyut)
    onbellek = _FOTO_CACHE.get(anahtar)
    if onbellek is not None:
        return onbellek
    olcek = 4
    B = boyut * olcek
    try:
        img = Image.new("RGB", (B, B), BG)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, B - 1, B - 1), radius=int(14 * olcek),
                            fill="#12152a", outline="#3b3f7a", width=olcek)
        zemin = (18, 21, 42)
        r = 5 * olcek
        for i, rk in enumerate(((255, 180, 84), (255, 92, 168), (124, 108, 255))):
            cx = B * (0.26 + i * 0.24)
            cy = B * 0.5
            hal = _karistir(zemin, rk, 0.30)
            d.ellipse((cx - r * 1.8, cy - r * 1.8, cx + r * 1.8, cy + r * 1.8), fill=hal)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=rk)
        img = img.resize((boyut, boyut), Image.LANCZOS)
        foto = ImageTk.PhotoImage(img)
    except Exception:
        return None
    _FOTO_CACHE[anahtar] = foto
    return foto


class YuvarlakKart(tk.Frame):
    """Yuvarlak köşeli, ince çerçeveli kart. İçerik çerçevesi: `.ic`."""

    def __init__(self, master, bg=BG, dolgu=CARD, cizgi=BORDER, yaricap=16,
                 ic_bosluk=(16, 13), **kw):
        super().__init__(master, bg=bg, **kw)
        self._bg = bg
        self._dolgu = dolgu
        self._cizgi = cizgi
        self._r = yaricap
        self._cv = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0, takefocus=0)
        self._cv.place(x=0, y=0, relwidth=1, relheight=1)
        self.ic = tk.Frame(self, bg=dolgu)
        px, py = ic_bosluk
        self.ic.pack(fill="both", expand=True, padx=S(px), pady=S(py))
        self.bind("<Configure>", self._ciz)

    def _ciz(self, _olay=None) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        self._cv.delete("all")
        foto = _yuvarlak_foto(w, h, S(self._r), self._dolgu, self._bg, self._cizgi, 1)
        if foto is not None:
            self._kart_foto = foto
            self._cv.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self._cv, 0, 0, w - 1, h - 1, S(self._r),
                          fill=self._dolgu, outline=self._cizgi)

    def kenar_ayarla(self, cizgi: str | None) -> None:
        if cizgi != self._cizgi:
            self._cizgi = cizgi
            self._ciz()


class Dugme(tk.Canvas):
    """Yuvarlak köşeli düz düğme (hover, seçili ve devre dışı durumları)."""

    def __init__(self, master, metin: str = "", komut=None, bg=CARD, renk=CARD3,
                 hover=CARD_HOVER, yazi=FG, kenar: str | None = BORDER, font=None,
                 yukseklik: int = 34, genislik: int | None = None,
                 yaricap: int | None = None, px: int = 16):
        self._font = font or f_g(10, True)
        self._px = S(px)
        self._otomatik = genislik is None
        gen = S(genislik) if genislik is not None else _font_olcusu(self._font, metin) + 2 * self._px
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, width=gen,
                         height=S(yukseklik), cursor="hand2", takefocus=0)
        self._bg = bg
        self._metin = metin
        self._komut = komut
        self._renk = renk
        self._hover = hover or renk
        self._yazi = yazi
        self._kenar = kenar
        self._yetkisiz = False
        self._hoverda = False
        self._basili = False
        self._yaricap = yaricap if yaricap is not None else int(yukseklik / 2)
        self._yukseklik = yukseklik
        self.bind("<Configure>", lambda e: self._ciz())
        self.bind("<Enter>", self._gir)
        self.bind("<Leave>", self._cik)
        self.bind("<Button-1>", self._bas)
        self.bind("<ButtonRelease-1>", self._birak)
        self._ciz()

    def _ciz(self) -> None:
        w, h = self.winfo_width(), self.winfo_height()
        if w <= 1:
            w = int(self["width"])
        if h <= 1:
            h = int(self["height"])
        self.delete("all")
        if self._yetkisiz:
            renk, yazi, kenar = CARD2, DIM, None
        else:
            renk = self._hover if (self._hoverda or self._basili) else self._renk
            yazi, kenar = self._yazi, self._kenar
        r = min(S(self._yaricap), h / 2.0)
        foto = _yuvarlak_foto(w, h, r, renk, self._bg, kenar, S(1))
        if foto is not None:
            self._dugme_foto = foto
            self.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self, 0, 0, w - 1, h - 1, r, fill=renk, outline=kenar)
        self.create_text(w / 2.0, h / 2.0, text=self._metin, fill=yazi, font=self._font)

    def _gir(self, _olay=None) -> None:
        if self._yetkisiz:
            return
        self._hoverda = True
        self._ciz()

    def _cik(self, _olay=None) -> None:
        self._hoverda = False
        self._basili = False
        self._ciz()

    def _bas(self, _olay=None) -> None:
        if self._yetkisiz:
            return
        self._basili = True
        self._ciz()

    def _birak(self, olay=None) -> None:
        if self._yetkisiz:
            return
        basiliydi = self._basili
        self._basili = False
        self._ciz()
        if basiliydi and olay is not None:
            if 0 <= olay.x <= self.winfo_width() and 0 <= olay.y <= self.winfo_height():
                if self._komut is not None:
                    self._komut()

    def ayarla(self, metin=_AYNI, renk=_AYNI, hover=_AYNI, yazi=_AYNI, kenar=_AYNI,
               yetkisiz=_AYNI, komut=_AYNI) -> None:
        if metin is not _AYNI and metin != self._metin:
            self._metin = str(metin)
            if self._otomatik:
                self.configure(width=_font_olcusu(self._font, self._metin) + 2 * self._px)
        if renk is not _AYNI:
            self._renk = renk
            if hover is _AYNI:
                self._hover = renk
        if hover is not _AYNI:
            self._hover = hover or self._renk
        if yazi is not _AYNI:
            self._yazi = yazi
        if kenar is not _AYNI:
            self._kenar = kenar
        if yetkisiz is not _AYNI:
            self._yetkisiz = bool(yetkisiz)
            if self._yetkisiz:
                self._hoverda = False
                self._basili = False
        if komut is not _AYNI:
            self._komut = komut
        try:
            self.configure(cursor="arrow" if self._yetkisiz else "hand2")
        except Exception:
            pass
        self._ciz()

    def sec(self, secili: bool, renk_sec=ACCENT_DIM, hover_sec=ACCENT_DIM_HOVER,
            yazi_sec="#dcd9ff", kenar_sec=ACCENT, renk=CARD2, hover=CARD3,
            yazi=MUTED, kenar=BORDER) -> None:
        """Seçili / seçili değil görünümünü tek çağrıda uygular."""
        if secili:
            self.ayarla(renk=renk_sec, hover=hover_sec, yazi=yazi_sec, kenar=kenar_sec)
        else:
            self.ayarla(renk=renk, hover=hover, yazi=yazi, kenar=kenar)


class Pil(tk.Canvas):
    """Başlıktaki hap biçimli durum / canlı renk rozeti."""

    def __init__(self, master, bg=BG, yukseklik: int = 34, genislik: int | None = None,
                 nokta: bool = False, font=None, dolgu=CARD, yazi=FG,
                 kenar=BORDER, metin: str = ""):
        self._otomatik = genislik is None
        self._font = font or f_g(9, True)
        self._nokta = nokta
        self._yukseklik_px = S(yukseklik)
        self._genislik_px = S(genislik) if genislik is not None else S(140)
        super().__init__(master, bg=bg, highlightthickness=0, bd=0,
                         width=self._genislik_px, height=self._yukseklik_px, takefocus=0)
        self._bg = bg
        self._dolgu, self._yazi, self._kenar = dolgu, yazi, kenar
        self._nokta_renk = WARN
        self._metin = metin
        self.bind("<Configure>", lambda e: self._ciz())

    def _gerekli_genislik(self) -> int:
        gen = _font_olcusu(self._font, self._metin) + S(30)
        if self._nokta:
            gen += S(15)
        return gen

    def ayarla(self, metin: str, dolgu=_AYNI, yazi=_AYNI, kenar=_AYNI,
               nokta_renk=_AYNI) -> None:
        self._metin = str(metin)
        if dolgu is not _AYNI:
            self._dolgu = dolgu
        if yazi is not _AYNI:
            self._yazi = yazi
        if kenar is not _AYNI:
            self._kenar = kenar
        if nokta_renk is not _AYNI:
            self._nokta_renk = nokta_renk
        if self._otomatik:
            gen = self._gerekli_genislik()
            if gen != self._genislik_px:
                self._genislik_px = gen
                self.configure(width=gen)
        self._ciz()
        if self._otomatik:
            try:
                self.after_idle(self._genislik_duzelt)
            except Exception:
                pass

    def _genislik_duzelt(self) -> None:
        """Gerçek çizilmiş yazı kutusuna göre hap genişliğini gerekiyorsa büyütür.

        tkfont ölçümü bazı DPI/font ortamlarında çizimden dar kalabiliyor; bu
        yüzden nihai genişlik canvas'taki gerçek metin bbox'ından alınır.
        """
        if not self._otomatik:
            return
        try:
            tid = None
            for i in self.find_all():
                if self.type(i) == "text":
                    tid = i
            if tid is None:
                return
            bb = self.bbox(tid)
            if not bb:
                return
            x = S(15) + (S(15) if self._nokta else 0)
            gerekli = int(bb[2] + x)
            if gerekli > self._genislik_px:
                self._genislik_px = gerekli
                self.configure(width=gerekli)
                self._ciz()
        except Exception:
            pass

    def _ciz(self) -> None:
        gercek_w = self.winfo_width()
        w = gercek_w if gercek_w > 1 else self._genislik_px
        h = self.winfo_height()
        if h <= 1:
            h = self._yukseklik_px
        self.delete("all")
        foto = _yuvarlak_foto(w, h, h / 2.0, self._dolgu, self._bg, self._kenar, 1)
        if foto is not None:
            self._pil_foto = foto
            self.create_image(0, 0, image=foto, anchor="nw")
        else:
            _yuvarlak_ciz(self, 0, 0, w - 1, h - 1, h / 2.0, fill=self._dolgu,
                          outline=self._kenar)
        x = S(15)
        if self._nokta:
            cy = h / 2.0
            daire = _daire_foto(S(8), self._nokta_renk)
            if daire is not None:
                self._nokta_foto = daire
                self.create_image(x - S(4), cy - S(4), image=daire, anchor="nw")
            else:
                self.create_oval(x - S(4), cy - S(4), x + S(4), cy + S(4),
                                 fill=self._nokta_renk, outline="")
            x += S(15)
        tid = self.create_text(x, h / 2.0, text=self._metin, fill=self._yazi,
                               font=self._font, anchor="w")
        # Bazı DPI/font ortamlarında tkfont ölçümü çizimden dar kalabiliyor;
        # gerçek çizim kutusuna (bbox) göre genişliği büyüt ya da yazıyı sığdır.
        try:
            bb = self.bbox(tid)
        except Exception:
            bb = None
        if bb and self._otomatik:
            # Canvas pack tarafından sıkıştırıldıysa yazı taşmasın: sığacak kadar küçült.
            kullanilabilir = max(1, w - 2 * x)
            metin_w = max(1, bb[2] - bb[0])
            if metin_w > kullanilabilir and isinstance(self._font, tuple) and len(self._font) >= 2:
                boyut = self._font[1]
                if isinstance(boyut, int):
                    k = max(0.5, kullanilabilir / metin_w)
                    yeni = max(6, int(round(abs(boyut) * k)))
                    if yeni < abs(boyut):
                        self.itemconfigure(tid, font=(self._font[0], -yeni) + tuple(self._font[2:]))


class Kaydirak(tk.Canvas):
    """İnce, yuvarlak, koyu temalı sürgü; isteğe bağlı renk gradyanı."""

    def __init__(self, master, alt=0.0, ust=100.0, deger=50.0, adim=1.0,
                 komut=None, renk=ACCENT, bg=CARD, genislik=200, yukseklik=28,
                 gradyan=None):
        super().__init__(master, bg=bg, highlightthickness=0, bd=0, relief="flat",
                         width=S(genislik), height=S(yukseklik), cursor="hand2", takefocus=0)
        self.alt, self.ust, self.adim = float(alt), float(ust), float(adim)
        self.komut = komut
        self.renk = renk
        self.gradyan = gradyan
        self._bg = bg
        self.deger = self._sinirla(deger)
        self._suruyor = False
        self._hoverda = False
        self.bind("<Configure>", lambda e: self._ciz())
        self.bind("<Button-1>", self._bas)
        self.bind("<B1-Motion>", self._surukle)
        self.bind("<ButtonRelease-1>", self._birak)
        self.bind("<Enter>", self._gir)
        self.bind("<Leave>", self._cik)
        self._ciz()

    def _gir(self, _olay=None) -> None:
        self._hoverda = True
        self._ciz()

    def _cik(self, _olay=None) -> None:
        self._hoverda = False
        self._ciz()

    def _sinirla(self, d: float) -> float:
        d = max(self.alt, min(self.ust, float(d)))
        if self.adim > 0:
            d = self.alt + round((d - self.alt) / self.adim) * self.adim
            d = max(self.alt, min(self.ust, d))
        return d

    def _oran(self) -> float:
        aralik = self.ust - self.alt
        return 0.0 if aralik <= 0 else (self.deger - self.alt) / aralik

    def _olcu(self) -> tuple[int, int]:
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 1:
            w = int(self["width"])
        if h <= 1:
            h = int(self["height"])
        return w, h

    def _ciz_foto(self, w: int, h: int) -> bool:
        """Sürgüyü PIL ile titreşimsiz çizer (ince ray, yumuşak topuz, hâle)."""
        mod = _foto_modulu()
        if not mod:
            return False
        Image, ImageDraw, ImageTk = mod
        ss = 4 if w <= 260 else 3
        W, H = w * ss, h * ss
        pad = S(10) * ss
        cy = H / 2.0
        kal = S(5) * ss
        x = pad + (W - 2 * pad) * self._oran()
        try:
            img = Image.new("RGB", (W, H), self._bg)
            d = ImageDraw.Draw(img)
            y0, y1 = cy - kal / 2.0, cy + kal / 2.0
            if self.gradyan:
                x0 = float(pad)
                x1 = float(W - pad)
                gw = max(1, int(round(x1 - x0)))
                c0, c1 = rgb_hex(self.gradyan[0]), rgb_hex(self.gradyan[1])
                serit = Image.new("RGB", (gw, 1))
                serit.putdata([_karistir(c0, c1, i / max(1, gw - 1)) for i in range(gw)])
                kh = max(1, int(round(kal)))
                serit = serit.resize((gw, kh), Image.NEAREST)
                maske = Image.new("L", (gw, kh), 0)
                ImageDraw.Draw(maske).rounded_rectangle(
                    (0, 0, gw - 1, kh - 1), radius=min(kh, gw) / 2.0, fill=255)
                img.paste(serit, (int(round(x0)), int(round(y0))), maske)
            else:
                rr = kal / 2.0
                d.rounded_rectangle((pad, y0, W - pad, y1), radius=rr, fill=TRACK)
                if x > pad + kal / 2.0:
                    d.rounded_rectangle((pad, y0, x, y1),
                                        radius=min(rr, max(1.0, (x - pad) / 2.0)),
                                        fill=self.renk)
            d = ImageDraw.Draw(img)
            r = (S(7) if not self._suruyor else S(8)) * ss
            r = min(r, H / 2.0 - S(2) * ss)
            zemin = rgb_hex(self._bg)
            renk = rgb_hex(self.renk)
            if self._suruyor or self._hoverda:
                r2 = r + S(6) * ss
                d.ellipse((x - r2, cy - r2, x + r2, cy + r2),
                          fill=hex_rgb(_karistir(zemin, renk, 0.38)))
            halka = r + max(1, S(2)) * ss
            d.ellipse((x - halka, cy - halka, x + halka, cy + halka), fill=self.renk)
            d.ellipse((x - r, cy - r, x + r, cy + r), fill="#ffffff")
            foto = ImageTk.PhotoImage(img.resize((w, h), Image.LANCZOS))
        except Exception:
            return False
        self._kay_foto = foto
        self.delete("all")
        self.create_image(0, 0, image=foto, anchor="nw")
        return True

    def _ciz(self) -> None:
        w, h = self._olcu()
        w, h = max(1, int(w)), max(1, int(h))
        if self._ciz_foto(w, h):
            return
        self.delete("all")
        pad = S(10)
        cy = h / 2.0
        kal = S(5)
        x = pad + (w - 2 * pad) * self._oran()
        if self.gradyan:
            c0 = rgb_hex(self.gradyan[0])
            c1 = rgb_hex(self.gradyan[1])
            x0, x1 = float(pad), float(w - pad)
            for i in range(int(x0), int(x1) + 1):
                t = (i - x0) / max(1.0, x1 - x0)
                self.create_line(i, cy - kal / 2.0, i, cy + kal / 2.0,
                                 fill=hex_rgb(_karistir(c0, c1, t)), width=1)
            rr = kal / 2.0
            self.create_oval(x0 - rr, cy - rr, x0 + rr, cy + rr, fill=hex_rgb(c0), outline="")
            self.create_oval(x1 - rr, cy - rr, x1 + rr, cy + rr, fill=hex_rgb(c1), outline="")
        else:
            self.create_line(pad, cy, w - pad, cy, width=kal, fill=TRACK, capstyle=tk.ROUND)
            if x > pad + 1:
                self.create_line(pad, cy, x, cy, width=kal, fill=self.renk, capstyle=tk.ROUND)
        r = S(8) if not self._suruyor else S(9)
        if self._suruyor or self._hoverda:
            self.create_oval(x - r - S(4), cy - r - S(4), x + r + S(4), cy + r + S(4),
                             fill=self.renk, outline="")
        self.create_oval(x - r, cy - r, x + r, cy + r, fill="#ffffff", outline="#ffffff",
                         width=S(2))

    def _deger_hesapla(self, x: int) -> float:
        w, _h = self._olcu()
        pad = S(10)
        oran = 0.0 if w - 2 * pad <= 0 else (x - pad) / (w - 2 * pad)
        oran = max(0.0, min(1.0, oran))
        return self._sinirla(self.alt + oran * (self.ust - self.alt))

    def _uygula(self, x: int) -> None:
        yeni = self._deger_hesapla(x)
        if abs(yeni - self.deger) > 1e-9:
            self.deger = yeni
            self._ciz()
            if self.komut is not None:
                self.komut(self.deger)

    def _bas(self, olay) -> None:
        self._suruyor = True
        self._uygula(olay.x)
        self._ciz()

    def _surukle(self, olay) -> None:
        self._uygula(olay.x)

    def _birak(self, olay) -> None:
        self._suruyor = False
        self._uygula(olay.x)
        self._ciz()

    def ayarla(self, deger: float, tetikle: bool = False) -> None:
        yeni = self._sinirla(deger)
        self.deger = yeni
        self._ciz()
        if tetikle and self.komut is not None:
            self.komut(self.deger)


def _gradyan_ciz(canvas: tk.Canvas, renkler: list[str]) -> None:
    """Tema kartındaki LED şeridi: ince ışık çubuğu + yumuşak hâle."""
    w = canvas.winfo_width()
    h = canvas.winfo_height()
    if w <= 1:
        w = int(canvas["width"]) if str(canvas["width"]).isdigit() else S(200)
    if h <= 1:
        h = S(34)
    canvas.delete("all")
    duraklar = [rgb_hex(r) for r in renkler]
    zemin = rgb_hex(CARD2)
    cy = h / 2.0
    kal = max(4.0, h * 0.22)

    def renk_bul(p: float):
        konum = max(0.0, min(1.0, p)) * (len(duraklar) - 1)
        j = min(len(duraklar) - 2, int(konum))
        return _karistir(duraklar[j], duraklar[j + 1], konum - j)

    for x in range(w):
        col = renk_bul(x / max(1, w - 1))
        canvas.create_line(x, cy - kal / 2.0, x, cy + kal / 2.0, fill=hex_rgb(col), width=1)
        for mesafe, oran in ((kal / 2.0 + 2, 0.40), (kal / 2.0 + 5, 0.20), (kal / 2.0 + 8, 0.08)):
            soluk = hex_rgb(_karistir(zemin, col, oran))
            canvas.create_line(x, cy - kal / 2.0 - mesafe + 1, x, cy - kal / 2.0 - mesafe + 3,
                               fill=soluk, width=1)
            canvas.create_line(x, cy + kal / 2.0 + mesafe - 3, x, cy + kal / 2.0 + mesafe - 1,
                               fill=soluk, width=1)


class _Ipucu:
    """Basit araç ipucu (tooltip)."""

    def __init__(self, widget: tk.Widget, metin: str):
        self.widget = widget
        self.metin = metin
        self.pencere: tk.Toplevel | None = None
        widget.bind("<Enter>", self._goster, add="+")
        widget.bind("<Leave>", self._gizle, add="+")
        widget.bind("<Button-1>", self._gizle, add="+")

    def _goster(self, _olay=None) -> None:
        if self.pencere is not None:
            return
        try:
            x = self.widget.winfo_rootx() + S(8)
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + S(6)
            p = tk.Toplevel(self.widget)
            p.wm_overrideredirect(True)
            p.wm_geometry(f"+{x}+{y}")
            p.configure(bg=BORDER_HOVER)
            tk.Label(p, text=self.metin, bg=CARD2, fg=FG, font=f_g(8),
                     padx=S(9), pady=S(5), justify="left").pack(padx=1, pady=1)
            self.pencere = p
        except Exception:
            self.pencere = None

    def _gizle(self, _olay=None) -> None:
        if self.pencere is not None:
            try:
                self.pencere.destroy()
            except Exception:
                pass
            self.pencere = None


def _girdi(ebeveyn, genislik: int, degisken=None) -> tk.Entry:
    """Koyu temaya uygun tek satırlık giriş kutusu."""
    return tk.Entry(ebeveyn, width=genislik, textvariable=degisken, bg=CARD2, fg=FG,
                    insertbackground=FG, relief="flat", highlightthickness=1,
                    highlightbackground=BORDER, highlightcolor=ACCENT, font=f_m(10))


def _onay(ebeveyn, metin: str, degisken) -> tk.Checkbutton:
    """Koyu temaya uygun onay kutusu."""
    return tk.Checkbutton(ebeveyn, text=metin, variable=degisken, bg=CARD, fg=FG,
                          activebackground=CARD, activeforeground=FG, selectcolor=CARD2,
                          highlightthickness=0, bd=0, anchor="w", font=f_g(10))


def _pencere_ortala(win: tk.Toplevel, ebeveyn: tk.Misc) -> None:
    """Küçük iletişim penceresini ana pencerenin ortasına yerleştirir."""
    try:
        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()
        x = ebeveyn.winfo_rootx() + (ebeveyn.winfo_width() - w) // 2
        y = ebeveyn.winfo_rooty() + (ebeveyn.winfo_height() - h) // 2
        win.geometry(f"{w}x{h}+{max(0, x)}+{max(0, y)}")
    except Exception:
        pass


def _ipucu_ekle(widget: tk.Widget, metin: str) -> None:
    widget._ipucu = _Ipucu(widget, metin)  # type: ignore[attr-defined]
