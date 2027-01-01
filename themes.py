"""GlowDeck PC taraflı animasyonlu temalar.

Her tema `f(t)` biçiminde bir fonksiyondur; `t` saniye cinsinden (hız çarpanıyla
biriktirilmiş) zamandır. Dönüş: (hue 0-360, sat 0-1000, parlaklik 1-100).
Parlaklık, uygulamadaki ana parlaklık tavanıyla ayrıca çarpılır.

Temalar kesintisiz **döngü**dür: paletin son durağı başlangıç durağıyla aynıdır ve
faz tek yönde ilerler; renk sona gelip başa sıçramaz, gidiş-dönüş yapmaz. Parlaklık
ise yalnızca yavaş bir nefesle değişir (ani parlama/flaş yok).

Temalar şeridin kendi efektleri değildir: PC renk/parlaklık çerçevelerini
~30 kare/sn yazar, böylece yumuşak geçişler ve özel paletler mümkün olur.
"""
from __future__ import annotations

import colorsys
import math

TAU = math.tau


def _rgb_to_hsv_par(r: float, g: float, b: float, par: float = 1.0) -> tuple[float, float, float]:
    r = max(0.0, min(255.0, r))
    g = max(0.0, min(255.0, g))
    b = max(0.0, min(255.0, b))
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return ((h * 360.0) % 360.0,
            max(0.0, min(1000.0, s * 1000.0)),
            max(1.0, min(100.0, v * 100.0 * par)))


def _dongu_faz(t: float, periyot: float) -> float:
    """0→1 arasında tek yönlü, kesintisiz döngü fazı.

    Paletler daireseldir (son durak = ilk durak); faz 1.0'dan 0.0'a geçerken
    renk aynı kaldığı için görünür bir sıçrama olmaz.
    """
    return (t / periyot) % 1.0


def _nefes(t: float, taban: float = 0.72, genislik: float = 0.05,
           hiz: float = 0.55, faz: float = 0.0) -> float:
    """Yavaş, yumuşak parlaklık nefesi (ani parlama yok)."""
    return taban + genislik * math.sin(t * hiz + faz)


def _karistir(stops: list[tuple[float, tuple[int, int, int]]], p: float):
    """Palet duraklarında yumuşak RGB geçişi (p 0..1)."""
    p = max(0.0, min(1.0, p))
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if p <= p1:
            k = 0.0 if p1 <= p0 else (p - p0) / (p1 - p0)
            return (c0[0] + (c1[0] - c0[0]) * k,
                    c0[1] + (c1[1] - c0[1]) * k,
                    c0[2] + (c1[2] - c0[2]) * k)
    return tuple(float(x) for x in stops[-1][1])


# --- paletler ---------------------------------------------------------------

# Tüm paletler DAİRESELDİR: son durak (1.00) ilk durağın (0.00) aynısıdır.
# Böylece faz 1→0'a geçerken renk aynı kalır; tema kesintisiz bir döngü çizer.
DUNE_STOPS = [
    # NOT: Dune yalnızca sıcak tonlardan (hue ~0-40°) oluşur. Palete mavi eklenirse
    # RGB geçişi mavi↔sıcak arasında zorunlu olarak pembe/mor (hue ~320°) veya
    # nötr gri-beyaz bir ara renk üretir; bu yüzden gece fazı da koyu kor/kahvedir.
    (0.00, (44, 14, 8)),      # gece çölü (koyu kor kahvesi)
    (0.12, (104, 30, 14)),    # şafak öncesi kızıl
    (0.26, (168, 52, 22)),    # kızıl kum
    (0.42, (212, 88, 26)),    # baharat kehribarı (hue ~20°)
    (0.56, (250, 152, 12)),   # kehribar (hue ~35°, turuncu değil gerçek kehribar)
    (0.68, (255, 180, 40)),   # gerçek amber / altın kum (hue ~39°)
    (0.78, (255, 204, 96)),   # güneşli kum (beyazlamayan altın highlight)
    (0.88, (224, 130, 48)),   # ikindi bakırı
    (0.96, (120, 40, 18)),    # gün batımı kızılı
    (1.00, (44, 14, 8)),      # başa dönüş (gece çölü)
]

MATRIX_STOPS = [
    (0.00, (8, 40, 18)),      # koyu orman yeşili
    (0.14, (12, 92, 40)),     # koyu yeşil
    (0.30, (22, 150, 62)),    # neon yeşil
    (0.44, (64, 232, 112)),   # parlak dijital yeşil
    (0.56, (150, 255, 170)),  # açık mint (yağmur damlası)
    (0.68, (40, 190, 86)),    # yeşil
    (0.82, (14, 96, 42)),     # sönükleşen yeşil
    (1.00, (8, 40, 18)),      # başa dönüş
]

SYNTH_STOPS = [
    (0.00, (255, 38, 140)),   # neon pembe
    (0.18, (170, 52, 255)),   # mor
    (0.36, (70, 120, 255)),   # elektrik mavisi
    (0.50, (36, 200, 255)),   # cyan
    (0.64, (120, 90, 255)),   # menekşe
    (0.78, (255, 64, 205)),   # magenta
    (0.90, (255, 84, 128)),   # sıcak pembe
    (1.00, (255, 38, 140)),   # başa dönüş (neon pembe)
]

KOR_STOPS = [
    (0.00, (60, 10, 4)),      # karanlık köz
    (0.18, (130, 26, 6)),     # kor kırmızısı
    (0.36, (200, 58, 12)),    # alev turuncusu
    (0.52, (255, 120, 30)),   # parlak turuncu
    (0.64, (255, 180, 80)),   # sıcak sarı
    (0.76, (240, 110, 28)),   # dönen alev
    (0.88, (140, 32, 8)),     # sönükleşen kor
    (1.00, (60, 10, 4)),      # başa dönüş
]

OKYANUS_STOPS = [
    (0.00, (6, 26, 66)),      # derin gece mavisi
    (0.16, (10, 60, 120)),    # okyanus mavisi
    (0.32, (14, 110, 170)),   # parlak mavi
    (0.48, (24, 170, 196)),   # turkuaz
    (0.62, (90, 226, 232)),   # açık su mavisi
    (0.76, (22, 130, 190)),   # dönen dalga
    (0.90, (12, 64, 128)),    # derin mavi
    (1.00, (6, 26, 66)),      # başa dönüş
]

AURORA_STOPS = [
    (0.00, (30, 220, 140)),   # zümrüt yeşili
    (0.16, (28, 225, 215)),   # turkuaz
    (0.32, (70, 150, 255)),   # buz mavisi
    (0.48, (120, 92, 255)),   # mor
    (0.62, (190, 110, 255)),  # leylak
    (0.74, (102, 142, 255)),  # açık mavi
    (0.86, (40, 225, 190)),   # deniz yeşili
    (0.94, (34, 214, 150)),   # zümrüt
    (1.00, (30, 220, 140)),   # başa dönüş (zümrüt yeşili)
]


# --- temalar ----------------------------------------------------------------

def tema_dune(t: float) -> tuple[float, float, float]:
    """Arrakis: gece çölü → kızıl kum → baharat kehribarı → gerçek amber → altın kum →
    ikindi bakırı → gece çölü; kesintisiz 56 sn'lik döngü (beyazlamayan sıcak palet)."""
    p = _dongu_faz(t, 56.0)
    r, g, b = _karistir(DUNE_STOPS, p)
    par = _nefes(t, 0.72, 0.05, 0.42, 0.0)
    return _rgb_to_hsv_par(r, g, b, par)


def tema_matrix(t: float) -> tuple[float, float, float]:
    """Dijital yağmur: koyu yeşil → parlak neon yeşil → koyu yeşil; kesintisiz 24 sn döngü."""
    p = _dongu_faz(t, 24.0)
    r, g, b = _karistir(MATRIX_STOPS, p)
    par = _nefes(t, 0.72, 0.05, 0.80, 1.0)
    return _rgb_to_hsv_par(r, g, b, par)


def tema_synthwave(t: float) -> tuple[float, float, float]:
    """Retro dalga: pembe → mor → mavi → cyan → menekşe → magenta → pembe; 44 sn'lik döngü."""
    p = _dongu_faz(t, 44.0)
    r, g, b = _karistir(SYNTH_STOPS, p)
    par = _nefes(t, 0.74, 0.05, 0.90, 0.0)
    return _rgb_to_hsv_par(r, g, b, par)


def tema_kor(t: float) -> tuple[float, float, float]:
    """Kor: karanlık köz → alev turuncusu → sıcak sarı → sönükleşen kor; 26 sn'lik döngü."""
    p = _dongu_faz(t, 26.0)
    r, g, b = _karistir(KOR_STOPS, p)
    par = _nefes(t, 0.74, 0.05, 1.10, 2.0)
    return _rgb_to_hsv_par(r, g, b, par)


def tema_okyanus(t: float) -> tuple[float, float, float]:
    """Okyanus: derin gece mavisi → turkuaz → açık su mavisi → derin mavi; 46 sn'lik döngü."""
    p = _dongu_faz(t, 46.0)
    r, g, b = _karistir(OKYANUS_STOPS, p)
    par = _nefes(t, 0.70, 0.05, 0.55, 0.0)
    return _rgb_to_hsv_par(r, g, b, par)


def tema_aurora(t: float) -> tuple[float, float, float]:
    """Kutup ışıkları: zümrüt → turkuaz → buz mavisi → mor → leylak → deniz yeşili; 50 sn'lik döngü."""
    p = _dongu_faz(t, 50.0)
    r, g, b = _karistir(AURORA_STOPS, p)
    par = _nefes(t, 0.68, 0.05, 0.50, 0.3)
    return _rgb_to_hsv_par(r, g, b, par)


# --- kayıt (arayüz sırası) ---------------------------------------------------

TEMALAR = [
    {
        "id": "dune",
        "ad": "Dune",
        "alt": "Arrakis kum fırtınası",
        "aciklama": "Kehribar, altın kum, baharat turuncusu ve gece mavisi",
        "ad_en": "Dune",
        "alt_en": "Arrakis sandstorm",
        "aciklama_en": "Amber, golden sand, spice orange and night blue",
        "renkler": ["#0c1434", "#963438", "#e88226", "#ffe2a0"],
        "fonk": tema_dune,
    },
    {
        "id": "matrix",
        "ad": "Matrix",
        "alt": "Dijital yağmur",
        "aciklama": "Koyu yeşilden neon yeşile akan yumuşak döngü",
        "ad_en": "Matrix",
        "alt_en": "Digital rain",
        "aciklama_en": "Smooth loop flowing from deep green to neon green",
        "renkler": ["#082812", "#16963e", "#40e870", "#96ffaa"],
        "fonk": tema_matrix,
    },
    {
        "id": "synthwave",
        "ad": "Synthwave",
        "alt": "Retro neon dalga",
        "aciklama": "Neon pembe, mor ve cyan döngüsü; 80'ler havası",
        "ad_en": "Synthwave",
        "alt_en": "Retro neon wave",
        "aciklama_en": "Neon pink, purple and cyan loop; 80s vibes",
        "renkler": ["#ff268c", "#aa34ff", "#24c8ff", "#ff40cd"],
        "fonk": tema_synthwave,
    },
    {
        "id": "kor",
        "ad": "Kor",
        "alt": "Ateşin közleri",
        "aciklama": "Kor kırmızısından sıcak sarıya dönen yumuşak alev döngüsü",
        "ad_en": "Ember",
        "alt_en": "Embers of fire",
        "aciklama_en": "Gentle flame loop from ember red to warm yellow",
        "renkler": ["#3c0a04", "#c83a0c", "#ff781e", "#ffb450"],
        "fonk": tema_kor,
    },
    {
        "id": "okyanus",
        "ad": "Okyanus",
        "alt": "Derin deniz",
        "aciklama": "Turkuazdan çivit mavisine kabaran yumuşak dalgalar",
        "ad_en": "Ocean",
        "alt_en": "Deep sea",
        "aciklama_en": "Soft waves swelling from turquoise to indigo",
        "renkler": ["#061a42", "#0e6eaa", "#18aac4", "#5ae2e8"],
        "fonk": tema_okyanus,
    },
    {
        "id": "aurora",
        "ad": "Aurora",
        "alt": "Kutup ışıkları",
        "aciklama": "Yeşil, turkuaz ve mor ışık örtüleri gökyüzünde salınır",
        "ad_en": "Aurora",
        "alt_en": "Northern lights",
        "aciklama_en": "Green, turquoise and purple light curtains sway in the sky",
        "renkler": ["#1edc8c", "#1ce1d7", "#be6eff", "#28e1be"],
        "fonk": tema_aurora,
    },
]

TEMA_FONK = {t["id"]: t["fonk"] for t in TEMALAR}
TEMA_AD = {t["id"]: t["ad"] for t in TEMALAR}
TEMA_AD_EN = {t["id"]: t.get("ad_en", t["ad"]) for t in TEMALAR}


def hesapla(tema_id: str, t: float) -> tuple[float, float, float]:
    """Tema çıktısı: (hue, sat, parlaklik). Bilinmeyen id -> sıcak beyaz."""
    fonk = TEMA_FONK.get(tema_id)
    if fonk is None:
        return 35.0, 380.0, 100.0
    hue, sat, par = fonk(float(t))
    return (hue % 360.0,
            max(0.0, min(1000.0, float(sat))),
            max(1.0, min(100.0, float(par))))


# --- sabit renk animasyonları -------------------------------------------------
# Seçili sabit rengin (hue, sat) üzerinde parlaklığı oynatır; tema hızı (tema_hiz) geçerlidir.

def anim_nefes(t: float, h: float, s: float) -> tuple[float, float, float]:
    """Nefes — yumuşak al/ver, kesintisiz 4.8 sn döngü.

    Tepe noktasından (t=0) başlar; değer ve eğim döngü sınırında (t=4.8) aynıdır.
    Taban %24: çok düşük PWM seviyelerinde şeridin pır pır etmesini önler.
    """
    w = TAU / 4.8
    p = 0.5 + 0.5 * math.cos(w * t)
    return h, s, 24.0 + 76.0 * p


def anim_derin(t: float, h: float, s: float) -> tuple[float, float, float]:
    """Derin Nefes — yavaş, koyu, kesintisiz 8.4 sn yumuşak döngü.

    Tepe noktasından (t=0) başlar; smoothstep uçlarda yumuşak duraklama verir.
    Taban %16: başlangıçtaki düşük parlaklık pır pırtısını önler.
    """
    w = TAU / 8.4
    p = 0.5 + 0.5 * math.cos(w * t)
    p = p * p * (3.0 - 2.0 * p)
    return h, s, 16.0 + 84.0 * p


def anim_nabiz(t: float, h: float, s: float) -> tuple[float, float, float]:
    """Nabız — çift vuruşlu kalp atışı, kesintisiz 1.6 sn döngü.

    Her vuruş kendi içinde yumuşakça yükselip sıfıra dönen (değer ve eğim sıfır)
    kosinüs tümseğidir; döngü sınırında (t=1.6) taban parlaklıkta kesintisiz birleşir.
    Taban %16: düşük PWM pır pırtısı olmaz.
    """
    p = (t / 1.6) % 1.0
    v = 0.0
    for merkez, gen, guc in ((0.12, 0.12, 1.0), (0.34, 0.10, 0.62)):
        d = (p - merkez) / gen
        if -1.0 < d < 1.0:
            v = max(v, guc * (0.5 + 0.5 * math.cos(math.pi * d)))
    return h, s, 16.0 + 84.0 * v


def anim_mum(t: float, h: float, s: float) -> tuple[float, float, float]:
    """Mum — 6 sn'lik kesintisiz döngüde yumuşak, hafif titreşim.

    Tüm bileşenler 6 sn'lik döngünün tam harmonikleridir; döngü sonu (t=6)
    başıyla (t=0) aynı değer ve eğimde buluşur. Böylece döngü başa dönerken
    ani parlama/sıçrama olmaz.
    """
    w = TAU / 6.0
    v = (0.42 * math.sin(w * t + 0.40)
         + 0.28 * math.sin(2.0 * w * t + 1.30)
         + 0.18 * math.sin(4.0 * w * t + 2.20)
         + 0.12 * math.sin(6.0 * w * t + 0.70))
    p = max(0.0, min(1.0, 0.5 + 0.5 * v))
    p = p * p * (3.0 - 2.0 * p)  # uçlarda yumuşak dönüş
    return h, s, 54.0 + 42.0 * p


ANIMASYONLAR = [
    {"id": "breath", "ad": "Nefes", "ad_en": "Breath", "fonk": anim_nefes,
     "aciklama": "Seçili renk yumuşakça parlar ve söner (4,8 sn kesintisiz döngü)",
     "aciklama_en": "The selected color softly brightens and fades (4.8 s seamless loop)"},
    {"id": "deep", "ad": "Derin Nefes", "ad_en": "Deep Breath", "fonk": anim_derin,
     "aciklama": "Daha yavaş, daha koyu nefes (8,4 sn kesintisiz döngü)",
     "aciklama_en": "Slower, deeper breathing (8.4 s seamless loop)"},
    {"id": "pulse", "ad": "Nabız", "ad_en": "Pulse", "fonk": anim_nabiz,
     "aciklama": "Çift vuruşlu kalp atışı (1,6 sn kesintisiz döngü)",
     "aciklama_en": "Double-beat heartbeat (1.6 s seamless loop)"},
    {"id": "candle", "ad": "Mum", "ad_en": "Candle", "fonk": anim_mum,
     "aciklama": "Yumuşak, hafif titreşimli mum ışığı (6 sn'lik kesintisiz döngü)",
     "aciklama_en": "Soft, gently flickering candle light (6 s seamless loop)"},
]
ANIM_FONK = {a["id"]: a["fonk"] for a in ANIMASYONLAR}
ANIM_AD = {a["id"]: a["ad"] for a in ANIMASYONLAR}
ANIM_AD_EN = {a["id"]: a.get("ad_en", a["ad"]) for a in ANIMASYONLAR}


def anim_hesapla(anim_id: str, t: float, h: float, s: float) -> tuple[float, float, float]:
    fonk = ANIM_FONK.get(anim_id)
    if fonk is None:
        return h % 360, s, 100.0
    hh, ss, pp = fonk(t, h, s)
    return hh % 360, max(0.0, min(1000.0, ss)), max(1.0, min(100.0, pp))


if __name__ == "__main__":
    # Hızlı doğrulama: her tema 0..120 sn aralığında geçerli değer üretiyor mu?
    for tema in TEMALAR:
        degerler = [hesapla(tema["id"], i * 0.1) for i in range(1200)]
        for h, s, p in degerler:
            assert 0.0 <= h < 360.0 and 0.0 <= s <= 1000.0 and 1.0 <= p <= 100.0
        print(f"{tema['id']:10} parlaklik {min(p for _, _, p in degerler):5.1f}..{max(p for _, _, p in degerler):5.1f}  "
              f"hue {min(h for h, _, _ in degerler):5.1f}..{max(h for h, _, _ in degerler):5.1f}")
