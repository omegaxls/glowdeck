"""Müzik modu: PC'nin çalan sesini (loopback) ya da mikrofonu dinleyip
LED şeridi için anlık (hue, sat, parlaklık) üretir.

- Bas (25-250 Hz) -> kırmızı-turuncu
- Orta (250-2000 Hz) -> yeşil
- Tiz (2000-10000 Hz) -> mavi-mor
- Ses seviyesi -> parlaklık; bass vuruşu (beat) -> kısa parlama
- Sessizlikte son renk korunur, şerit en düşük parlaklığa iner.
"""
from __future__ import annotations

import colorsys
import math
import threading
import time
from collections import deque

import numpy as np

ORNEKLEME = 48000
BLOK = 800  # 48000 / 800 = 60 kare/sn


class MuzikDinleyici:
    """Arka plan iş parçacığında sesi işler; `oku()` son hedefi döndürür."""

    # Yumuşatma sabitleri (zaman sabitleri saniye; blok süresine göre ölçeklenir).
    # Renk tonu yavaşça hedefe kayar ve saniyede en fazla HUE_MAX_HIZ derece döner;
    # parlaklık ses seviyesini yumuşakça izler, vuruş parlaması küçük ve yumuşaktır.
    HUE_TAU = 0.55          # ton hedefe yaklaşma süresi
    HUE_MAX_HIZ = 45.0      # en fazla renk kayması (derece/sn)
    SAT_TAU = 0.60          # doygunluk yumuşatması
    SEV_TAU = 0.18          # ses seviyesi (parlaklık isteği) yumuşatması
    PAR_AC_TAU = 0.28       # parlaklık artarken
    PAR_SON_TAU = 0.70      # parlaklık azalırken (daha yumuşak sönüş)
    VURUS_AC_TAU = 0.07     # vuruş parlaması yükselişi
    VURUS_SON_TAU = 0.28    # vuruş parlaması sönüşü
    VURUS_ETKI = 0.12       # vuruşun parlaklığa katkısı (eskiden 0.30)
    SESSIZ_TAU = 0.60       # sessizlikte en düşük parlaklığa iniş

    def __init__(self, kaynak: str = "loopback", girdi: str = "", tavan: int = 100,
                 min_par: int = 2, doygunluk: float = 1.8, log=None):
        self.kaynak = kaynak or "loopback"      # "loopback" (PC sesi) | "girdi" (mikrofon)
        self.girdi = girdi or ""                # girdi modunda aygıt adı parçası ("" = varsayılan)
        self.tavan = max(1, min(100, int(tavan)))
        self.min_par = max(1, int(min_par))
        self.doygunluk = float(doygunluk)
        self._log = log or (lambda m: None)

        self._dur = False
        self._thread: threading.Thread | None = None
        self._kilit = threading.Lock()
        self._hedef: tuple[int, int, int] | None = None
        self._hue: float | None = None
        self._sat: float = 600.0
        self._par: float | None = None
        self._vurus = 0.0
        self._sev_sm: float | None = None
        self._gecmis: deque[float] = deque(maxlen=45)   # ~0.75 sn bass geçmişi
        self.sr = ORNEKLEME
        self.kaynak_adi = ""
        self.seviye = 0.0

    # --- yaşam döngüsü ----------------------------------------------------

    def basla(self) -> None:
        if self._thread is not None:
            return
        self._dur = False
        self._thread = threading.Thread(target=self._calis, name="glowdeck-muzik", daemon=True)
        self._thread.start()

    def durdur(self) -> None:
        self._dur = True
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=1.5)
        self._thread = None

    def oku(self) -> tuple[int, int, int] | None:
        with self._kilit:
            return self._hedef

    # --- kaynak açma ------------------------------------------------------

    def _calis(self) -> None:
        while not self._dur:
            try:
                if self.kaynak == "loopback":
                    self._loopback()
                else:
                    self._girdi()
            except Exception as e:
                if self._dur:
                    break
                if self.kaynak == "loopback" and not self.kaynak_adi:
                    self._log(f"Muzik loopback acilamadi ({e}); mikrofona geciliyor")
                    self.kaynak = "girdi"
                else:
                    self._log(f"Muzik kaynagi hatasi ({e}); 1 sn sonra tekrar")
                time.sleep(1.0)

    def _loopback(self) -> None:
        import soundcard as sc
        hoparlor = sc.default_speaker()
        if hoparlor is None:
            raise RuntimeError("varsayilan cikis yok")
        mic = sc.get_microphone(id=str(hoparlor.name), include_loopback=True)
        if mic is None:
            raise RuntimeError("loopback aygiti yok")
        ad = f"{hoparlor.name} (PC sesi, loopback)"
        with mic.recorder(samplerate=ORNEKLEME, channels=1, blocksize=BLOK) as rec:
            self.sr = ORNEKLEME
            if self.kaynak_adi != ad:
                self.kaynak_adi = ad
                self._log(f"Muzik kaynagi: {ad}")
            while not self._dur:
                veri = rec.record(numframes=BLOK)
                self._isle(np.asarray(veri, dtype=np.float64).reshape(-1))

    def _girdi(self) -> None:
        import sounddevice as sd
        aygit = None
        if self.girdi:
            for i, d in enumerate(sd.query_devices()):
                if d.get("max_input_channels", 0) > 0 and self.girdi.lower() in str(d.get("name", "")).lower():
                    aygit = i
                    break
        if aygit is None:
            aygit = sd.default.device[0]
            if aygit is None or int(aygit) < 0:
                raise RuntimeError("varsayilan girdi yok")
        bilgi = sd.query_devices(aygit)
        son_hata = None
        for sr in (ORNEKLEME, 44100):
            try:
                self.sr = sr
                with sd.InputStream(device=aygit, channels=1, samplerate=sr, blocksize=BLOK,
                                    dtype="float32") as akis:
                    ad = f"{bilgi['name']} (girdi, {sr} Hz)"
                    if self.kaynak_adi != ad:
                        self.kaynak_adi = ad
                        self._log(f"Muzik kaynagi: {ad}")
                    while not self._dur:
                        veri, _ = akis.read(BLOK)
                        self._isle(np.asarray(veri, dtype=np.float64).reshape(-1))
                return
            except Exception as e:
                son_hata = e
        raise RuntimeError(f"girdi acilamadi: {son_hata}")

    # --- sinyal işleme ----------------------------------------------------

    def _isle(self, blok: np.ndarray) -> None:
        n = len(blok)
        if n < 32:
            return
        dt = max(0.001, n / max(1.0, float(self.sr)))

        def katsayi(tau: float) -> float:
            """Blok süresine göre üstel yumuşatma katsayısı (0..1)."""
            return 1.0 - math.exp(-dt / max(1e-3, tau))

        rms = float(np.sqrt(np.mean(blok * blok)))
        db = 20.0 * math.log10(rms + 1e-9)
        seviye = (db + 52.0) / 42.0            # -52 dB -> 0, -10 dB -> 1
        seviye = 0.0 if seviye < 0.0 else (1.0 if seviye > 1.0 else seviye)

        # seviyeyi yumuşat: parlaklık hoplamasın, nefes gibi değişsin
        if self._sev_sm is None:
            self._sev_sm = seviye
        else:
            self._sev_sm += (seviye - self._sev_sm) * katsayi(self.SEV_TAU)
        seviye_yum = self._sev_sm

        spektrum = np.abs(np.fft.rfft(blok * np.hanning(n)))
        guc = spektrum * spektrum
        frekans = np.fft.rfftfreq(n, 1.0 / self.sr)
        bas = float(guc[(frekans >= 25.0) & (frekans < 250.0)].sum())
        orta = float(guc[(frekans >= 250.0) & (frekans < 2000.0)].sum())
        tiz = float(guc[(frekans >= 2000.0) & (frekans < 10000.0)].sum())
        toplam = bas + orta + tiz + 1e-18

        # vuruş: bass enerjisi son ~0.75 sn ortalamasının belirgin üstünde
        ort = (sum(self._gecmis) / len(self._gecmis)) if self._gecmis else 0.0
        vurus_hedef = 1.0 if (len(self._gecmis) >= 20 and bas > 1.7 * (ort + 1e-18)
                              and seviye > 0.2) else 0.0
        self._vurus += (vurus_hedef - self._vurus) * katsayi(
            self.VURUS_AC_TAU if vurus_hedef > self._vurus else self.VURUS_SON_TAU)
        self._gecmis.append(bas)

        if seviye <= 0.02:
            # sessizlik: son rengi koru, en düşük parlaklığa yumuşakça in
            with self._kilit:
                self.seviye = 0.0
                hedef = float(self.min_par)
                if self._par is None:
                    self._par = hedef
                else:
                    self._par += (hedef - self._par) * katsayi(self.SESSIZ_TAU)
                    if self._par < hedef:
                        self._par = hedef
                par = max(self.min_par, int(round(self._par)))
                if self._hue is None:
                    # henüz hiç ses duyulmadı: beyaz yerine kısık kırmızı ton (neredeyse kapalı)
                    self._hedef = (0, int(round(self._sat)), par)
                else:
                    self._hedef = (int(round(self._hue)) % 360, int(round(self._sat)), par)
            return

        # renk karışımı: bas kırmızı-turuncu, orta yeşil, tiz mavi-mor
        pb, po, pt = bas / toplam, orta / toplam, tiz / toplam
        r = pb * 1.00 + po * 0.10 + pt * 0.25
        g = pb * 0.20 + po * 0.85 + pt * 0.20
        b = pb * 0.05 + po * 0.35 + pt * 1.00
        h, _s, _v = colorsys.rgb_to_hsv(r, g, b)
        hue = h * 360.0

        hedef_sat = 1000.0 * min(1.0, (0.80 + 0.20 * seviye_yum) * self.doygunluk)
        self._sat += (hedef_sat - self._sat) * katsayi(self.SAT_TAU)

        if self._hue is None:
            self._hue = hue
        else:
            # tonu yavaşça hedefe kaydır ve hızını sınırla (hızlı renk zıplaması olmasın)
            fark = ((hue - self._hue + 180.0) % 360.0) - 180.0
            adim = fark * katsayi(self.HUE_TAU)
            sinir = self.HUE_MAX_HIZ * dt
            adim = max(-sinir, min(sinir, adim))
            self._hue = (self._hue + adim) % 360.0

        hedef_par = self.tavan * (0.03 + 0.80 * seviye_yum
                                  + self.VURUS_ETKI * self._vurus * min(1.0, seviye_yum * 1.4))
        hedef_par = max(float(self.min_par), min(float(self.tavan), hedef_par))
        if self._par is None:
            self._par = hedef_par
        else:
            tau = self.PAR_AC_TAU if hedef_par > self._par else self.PAR_SON_TAU
            self._par += (hedef_par - self._par) * katsayi(tau)

        with self._kilit:
            self.seviye = seviye
            self._hedef = (int(round(self._hue)) % 360, int(round(self._sat)),
                           max(self.min_par, int(round(self._par))))
