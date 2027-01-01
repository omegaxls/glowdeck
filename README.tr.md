# GlowDeck — PC kontrolü + ekran & müzik ambiyansı

[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ff69b4?logo=github)](https://github.com/sponsors/omegaxls)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[English](README.md) · **Türkçe**

**GlowDeck**, bir **BLE LED şeridini** (`GATT--DEMO` olarak görünür, ör.
`E4:98:BB:CC:FE:28`) **OpenRGB kasa ışıklarınla** (ASRock Monster Semruk Z790 ile test edildi,
256 LED) birlikte kontrol eden ve desteklenen bir **klavye** (AJAZZ AK820 Pro, 2.4 GHz alıcı ya da
kablolu) ile **farenin** (Pusat Ghost Pro Wireless) ışıklarını bu renge senkronlayan bağımsız bir
Windows uygulamasıdır. Tek koyu, yuvarlak köşeli pencere — Python kurulumu gerekmez, konsol
penceresi açılmaz, sistem tepsisinde yaşar. Tamamen iki dilli: başlıktan **Türkçe / English**
arasında anında geçebilirsin.

![GlowDeck ana pencere](docs/screenshot.png)

> Şerit tek bölgeli analog RGB'dir; tüm LED'ler aynı rengi gösterir. Bölgesel ambiyans için
> adreslenebilir şerit (WS2812B + ESP32/WLED) gerekir.
> Telefondaki şerit uygulaması şeride bağlıyken PC bağlanamaz; telefon uygulamasını kapat.
> Şeride eşlenmiş bir telefon (ya da başka bir BLE merkezi) arka planda bağlanırsa şerit kısa süre
> varsayılan rengine atlayıp geri dönebilir; PC şeridi kontrol ederken o telefonun Bluetooth'unu
> kapat.

## Özellikler

- **Ana pencere düzeni:** başlık (bağlantı, canlı renk, Ayarlar, dil, Çıkış), sahne çubuğu ve her
  zaman görünen güç + parlaklık şeridi üstte kalır; gerisi üç sekmede toplanır — **Renk** (sabit
  renk, RGB sürgüleri, palet, sabit renk hareketi ve kasa/klavye/fare durumu ile hızlı aç/kapat
  düğmelerini taşıyan Cihazlar kartı), **Temalar & Efektler** (tema kutuları, tema hızı, cihaz
  efektleri) ve **Ekran & Ambiyans** (ekrandan otomatik renk + ambiyans modları).
- **Işık:** Aç/Kapat (görünürde kapatma = parlaklık %0,1; cihazın güç kapatma komutu hiç
  kullanılmaz çünkü bu donanım ondan geri açılmıyor) ve parlaklık sürgüsü.
- **Kasa ışıkları (OpenRGB):** OpenRGB SDK sunucusuyla TCP 6742 üzerinden konuşur.
  `OpenRGB.exe` çalışmıyorsa gerektiğinde penceresiz başlatılır (`--server --server-port 6742`).
  Kasa ışıkları şeridin **canlı rengini takip eder**; kartta durum rozeti, **Kasa Aç/Kapat** ve
  **Takip: Açık/Kapalı** düğmeleri vardır. Tam çıkışta kasa ışıkları da söndürülür (OpenRGB `Off`
  modu). Monster Control Center (`MONSTERRGBLED`) ve Monster Tuning (`MonsterTuning.exe`,
  `AsrSvc.exe` üzerinden ASRock LED kontrolcüsünü meşgul eder) açıkken OpenRGB cihazı bulamaz;
  kapatın. OpenRGB 0 cihaz bulursa uygulama sunucudan yeniden tarama ister, kendi başlattığı
  OpenRGB sunucusunu yeniden başlatır (20 sn bekleme) ve **Kasa · Kontrolcü yok
  (MonsterTuning?)** durumunu gösterip `control.log`a ipucu yazar; MonsterTuning'i kapattıktan
  sonra cihazın yeniden bulunması için OpenRGB'yi (ya da uygulamayı) yeniden başlatın. OpenRGB
  bilinen konumlarda, `OPENRGB_EXE` ortam değişkeninde, `PATH` üzerinde ya da `settings.json` →
  `"openrgb_exe"` anahtarında aranır (`settings.json` yolu paketli exe'de de exe'nin yanından
  çözülür).
  **Cihaz seçimi:** Ayarlar → Cihazlar bölümü OpenRGB'deki tüm cihazları listeler ve otomatik rol
  tahminini (kasa / klavye / fare) gösterir. Kasa için **Otomatik**, **Tüm cihazlar (\*)** (klavye/fare
  olarak kullanılmayan her cihaz) ya da belirli bir cihaz adı seçilebilir; otomatik mod yine önce
  Monster/ASRock/Polychrome eşleşmesini, sonra ilk Direct modlu cihazı seçer. Böylece OpenRGB'nin
  desteklediği her anakart, RAM, ekran kartı, fan veya kasa kontrolcüsü çalışır (ASUS Aura, MSI
  Mystic Light, Gigabyte RGB Fusion, ASRock Polychrome, Corsair, NZXT, ...).
- **Klavye ve fare ışıkları:** **AJAZZ AK820 Pro** (2.4 GHz alıcı `0C45:FDFD`, kullanım sayfası
  `FF60`, arayüz 3; kablolu `0C45:8009/800A` yedeği) ve **Pusat Ghost Pro Wireless** (CompX
  `3554:F512` / `3554:F511`) ışıklarını şeridin canlı rengiyle eşler — sabit renk modu, aynı RGB, cihazın kendi
  parlaklık/hız değerleri, flash'a yazım yok (fare LED çerçevesi 3 saniyede en fazla bir kez ve
  renk 12 RGB'den fazla değişince gönderilir; farenin özgün LED baytları
  `peripheral-backup.json` dosyasına kaydedilir). Işık kartında **Klavye + Fare · Bağlı** satırı
  ile **Klavye: Açık/Kapalı** ve **Fare: Açık/Kapalı** senkron düğmeleri vardır; tam çıkışta
  klavye ve fare ışıkları da söndürülür. `hidapi` gerekir (kurulum paketinde/exe'de gömülüdür).
  Klavye/fare üretici yazılımları (`DeviceDriver.exe`, `Mouse Drive Beta.exe`) HID cihazı için
  kısa süre yarışabilir — bir yeniden deneme yeterlidir; uyuyan kablosuz fare sessizce beklenir ve
  uyandığında yeniden yakalanır.
  **Diğer popüler klavye/fareler (OpenRGB):** OpenRGB'nin Direct modda desteklediği her klavye ve
  fare — ör. Corsair (K70/K65/…), Razer (BlackWidow, Huntsman, DeathAdder, Basilisk, Viper), Logitech
  G (G915/G815/G512, G502/G Pro…), SteelSeries (Apex, Rival, Aerox), HyperX (Alloy, Pulsefire), ASUS
  ROG, MSI, Gigabyte, Cooler Master, Keychron, Glorious — şeridin rengiyle senkronlanır. OpenRGB adı
  klavye/fareye benzeyen cihazlar otomatik seçilir; diğer cihazlar Ayarlar → Cihazlar bölümünden
  atanabilir (kasa / klavye / fare; `control-settings.json` içinde `openrgb_case_device`,
  `openrgb_keyboard_device`, `openrgb_mouse_device` olarak saklanır). Klavye/fare senkron düğmeleri
  ve tam çıkışta söndürme onlar için de geçerlidir; yerel AJAZZ/Pusat HID sürücüleri OpenRGB ile
  birlikte çalışmaya devam eder.
- **Sabit renk hareketi:** dört kesintisiz yumuşak döngü (başa dönerken sıçrama/parlama yok;
  hepsi rahat bir seviyeden başlar ve düşük PWM'de şerit pır pır etmesin diye taban en az %16):
  **Nefes** — 4,8 sn'lik yumuşak parla/sön (%24–100, tepeden başlar); **Derin Nefes** — daha yavaş,
  daha koyu, uçlarda yumuşak duraklamalı 8,4 sn'lik nefes (%16–100, tepeden başlar); **Nabız** —
  1,6 sn'lik çift vuruşlu kalp atışı (%16–100, iki yumuşak tümsek); **Mum** — 6 sn'lik kesintisiz
  döngüde yumuşak, hafif titreşimli mum ışığı. Seçili sabit rengin yalnızca parlaklığını oynatır
  (ton/doygunluk aynı kalır). Hareket açıkken başka bir renk seçilirse hareket yeni renkle devam
  eder; tema hızı kaydıracı (0,5×–2,0×) geçerlidir; etkin düğmeye tekrar basmak ya da **Sabit renge
  dön** durdurur. Sahnelerde ve çıkışta kaydedilir.
- **Renk:** RGB sürgüler, canlı önizleme ve 15 renkli palet — Kırmızı `#FF0000`, Turuncu
  `#FF6E14`, **Amber `#FFA000`**, Sarı `#FFFF00`, Lime, Yeşil, **Turkuaz `#40E0D0`**, Cyan, Mavi,
  Çivit, Mor, Pembe, Beyaz, Sıcak beyaz, Gün ışığı (kutunun üzerine gelince rengin adı yazar).
- **Cihaz efektleri:** 1–117 arasından yalnızca adı bilinen/çalışan 62 mod listelenir (boş
  aralıklar gizli), hız (0–100) ve yön (ileri/geri).
- **Temalar (PC'den canlı animasyon, ~30 kare/sn):** Hepsi **kesintisiz döngüdür** — palet
  daireseldir, renk tek yönde akar ve sona gelince başa sıçramaz; parlaklık yalnızca yavaş bir
  nefesle değişir (ani parlama/flaş yok, kare başına değişim ~1–3/255).
  - **Dune** — koyu kor gecesi → kızıl kum → baharat kehribarı → **gerçek amber #FFB000** →
    altın kum (255,204,96; beyazlamaz) → ikindi bakırı → koyu kor gecesi (56 sn döngü; yalnızca
    sıcak tonlu palet — duraklar arasında pembe/mor/mavi geçiş oluşmaz)
  - **Matrix** — koyu yeşil → parlak neon yeşil → koyu yeşil (24 sn döngü)
  - **Synthwave** — pembe → mor → mavi → cyan → menekşe → magenta → pembe (44 sn döngü)
  - **Kor** — karanlık köz → alev turuncusu → sıcak sarı → sönükleşen kor (26 sn döngü)
  - **Okyanus** — derin mavi → turkuaz → açık su mavisi → derin mavi (46 sn döngü)
  - **Aurora** — zümrüt → turkuaz → buz mavisi → mor → leylak → deniz yeşili (50 sn döngü)
  - Tema hızı 0,5×–2,0×; "Sabit renge dön" ile durdurulur.
- **Ekrandan otomatik renk:** **Ön plan penceresinin** (masaüstü hariç) ya da **tüm ekranın** en
  baskın canlı rengini bulur ve şeride yazar. Yakalama DXGI/bettercam, gerekirse mss/GDI yedeği
  kullanır; arka plan süreci ya da gecikme yoktur. Bir renk, tema veya efekt seçince durur.
- **Ambiyans modları:** Pencere, Oyun, Film, Müzik, Dune, Ortalama, Baskın, Kenar — arka planda
  `ambience.py` süreci olarak çalışır (karttan Başlat/Durdur). **Müzik modu** (`music.py`)
  yumuşaktır: renk tonu saniyede en fazla ~45° kayar (zaman sabiti ~0,55 sn), doygunluk ve
  parlaklık üstel yumuşatmayla değişir, vuruş parlaması küçüktür (~+%12).
- **Sahneler ve liste:** Dört hazır sahne (**Oyun, Film, Gece, Rahatla**) ve en fazla dört özel
  sahne. Bir sahne; güncel rengi, parlaklığı, temayı/efekti, ayarları ve kasa ışıklarının
  açık/takip durumunu saklar. **＋ Kaydet** güncel durumu bir adla kaydeder; özel sahneleri silmek
  için sağ tıkla. **▶ Liste** tüm sahneleri Ayarlar'daki aralıkla sırayla uygular (varsayılan 30 sn;
  gece modu / zamanlanmış kapatma sırasında duraklar).
- **Zamanlama ve gece modu:** Belirli saatlerde otomatik **kapat / aç** ve isteğe bağlı **gece
  modu** (akşam sıcak, loş ışık; sabah gündüz durumunu geri yükler). Tüm saatler `SS:DD` (24 saat)
  biçimindedir ve gece yarısını aşabilir. Gündüz durumu hatırlanır; gece modundayken yeniden
  başlatmak ayarlarını kaybettirmez.
- **Global kısayollar** (uygulama arka planda olsa da çalışır; Ayarlar'dan kapatılabilir):
  - `Ctrl+Alt+L` — ışıkları aç / kapat
  - `Ctrl+Alt+N` — sonraki tema
  - `Ctrl+Alt+↑ / ↓` — parlaklık +10 / −10
  - `Ctrl+Alt+1 … 4` — 1.–4. sahneyi uygula (hazır + özel sırası)
- **Güncelleme denetimi:** Açılışta (isteğe bağlı) uygulama GitHub Releases'ten son etiketi sorar;
  daha yeni sürüm varsa alt çubukta bir bağlantı belirir ve sürüm sayfasını açar. Tepsi menüsü →
  *Güncellemeyi denetle* ile istenince de çalıştırılabilir.
- **TR / EN:** Her etiket, tema adı, efekt adı, mod, tepsi menüsü, diyalog ve log mesajı iki
  dillidir (`languages.py`, `T("Türkçe", "English")`). Kurulum sihirbazı ilk soruda dili sorar.
- **Canlı önizleme:** Sağ üstteki rozet şeride yazılan gerçek rengi (HEX) ya da ambiyans modunu
  gösterir.
- **Tepsi + arka plan:** Pencereyi kapatmak (**X**) uygulamayı kapatmaz; sistem tepsisine küçülür
  ve LED kontrolü (ekran takibi, temalar, ambiyans) kesintisiz sürer (son renkte donmaz). Tepsi
  simgesine tıklayınca ya da uygulama yeniden başlatılınca pencere geri gelir; aynı anda tek
  pencere çalışır. Tepsi menüsü: **Pencereyi Göster**, **Işıkları Aç / Kapat**, **Sahneler ▸**,
  **Güncellemeyi denetle**, **Çıkış (ışıkları kapat)**. Tam çıkışta arka plan ambiyansı da durur ve
  şerit söner (parlaklık 1/1000).
- **Ayarlar:** **⚙ Ayarlar** düğmesi zamanlama, gece modu, global kısayollar, sahne listesi aralığı
  ve güncelleme denetimi için koyu bir pencere açar.

Durum `control-settings.json`, işlem kaydı `control.log` dosyasında (exe'nin yanında) tutulur.

### 1.2.0'daki yenilikler

- **GlowDeck adı korunuyor** — uygulama, exe (`GlowDeck.exe`), kurulum paketi
  (`GlowDeckSetup-1.2.0.exe`), zamanlanmış görev (`GlowDeckAmbiyans`), pencere/tepsi başlıkları ve
  dosya adları **GlowDeck**; veri dosyaları (`control-settings.json`, `settings.json`) korunur;
  kaldırma `GlowDeckAmbiyans` zamanlanmış görevini de temizler.
- **Daha kompakt arayüz** — 1920x1080 gibi ekranlarda pencere, çalışma alanının en fazla ~%80'i
  kadar yüksek olacak şekilde otomatik ölçeklenir; kart boşlukları sıkıştırıldı, uzun açıklamalar
  ipucu balonuna taşındı; monitör çözünürlüğü/yerleşimi değişince (`WM_DISPLAYCHANGE`) arayüz
  yeniden sığdırılır.
- **Kapanma ve uyku düzeltmeleri** — ışıklar artık `WM_QUERYENDSESSION` aşamasında (Windows
  oturumu kapatmadan önce) paralel olarak söndürülür; uyku bildirimi pencereyi en fazla ~0,45 sn
  bekletir; kasa ve klavye/fare ışıkları da uykuda kapanır, uyanınca son renge döner.
- **Güvenilirlik** — BLE yazma zaman aşımında eski bağlantı temizlenir; log dosyaları 1 MB'ta
  döndürülür (`control.log.1`, `ambience.log.1`, `ble-writes.log.1`); ambiyans `--ayar`
  sıfırlarken `openrgb_exe` ve `mac` ayarlarını korur; tepsi ayarları Türkçe/İngilizce.
- **Kaldırma temizliği** — kaldırma sırasında `GlowDeckAmbiyans` (ve önceki adın) zamanlanmış görevi
  silinir.
- **Sürüm bilgisi ve imzalama hazırlığı** — `GlowDeck.exe` ProductName / FileVersion /
  CompanyName bilgisi taşır; kurulum dosyası `GlowDeckSetup-1.2.0.exe`. Proje Aralık 2026'da
  SignPath Foundation'ın ücretsiz imza programına başvurdu; Foundation daha fazla kamu görünürlüğü
  istediği için başvuru şu an onaylanmadı. Bu yüzden sürümler şimdilik **imzasız**; ileride
  onay alınırsa imzalama için politika (`CODE_SIGNING.md`) ve GitHub Actions iş akışı
  (`.github/workflows/release.yml`) hazır.

## Güvenlik, imzalama ve "Windows korumalı PC" uyarısı

Uygulama açık kaynaklıdır (MIT) ve kaynak kodu bu depodadır. Windows SmartScreen, imzasız ya da
henüz yeterli indirme geçmişi olmayan dosyalarda **"Bilinmeyen yayıncı"** uyarısı gösterir; bu bir
virüs tespiti değildir. Mevcut sürümler **imzasızdır**: proje Aralık 2026'da SignPath Foundation'ın
ücretsiz imza programına başvurdu, ancak Foundation yeterli kamu görünürlüğü olmadığı için başvuruyu
şu an onaylamadı; proje daha geniş tanınırlık kazandıktan sonra yeniden başvurabilir.

- **İndirdiğini doğrula (PowerShell):**

  ```powershell
  Get-AuthenticodeSignature .\GlowDeckSetup-1.2.0.exe | Format-List Status, SignerCertificate
  Get-FileHash .\GlowDeckSetup-1.2.0.exe -Algorithm SHA256
  ```

  SHA-256 değerini aynı sürümdeki `SHA256SUMS.txt` ile karşılaştır. Şu anki imzasız derlemelerde
  `Get-AuthenticodeSignature` **NotSigned** gösterir; ileride imzalı bir sürüm çıkarsa `Status`
  **Valid**, imzalayan **SignPath Foundation** olmalıdır.
- **VirusTotal:** her derlemenin tarama sonuçları (hash'ler, rapor bağlantıları ve sezgisel
  uyarılar) [VTRESULTS.md](VTRESULTS.md) dosyasında tutulur ve her sürümden sonra otomatik güncellenir.
  İmzasız PyInstaller ikililerindeki sezgisel uyarılar (ör. `Trojan:Win32/Wacatac`) bilinen yanlış
  pozitiflerdir; kaynak kodun tamamı bu depodadır.
- Checksum'ı doğruladıktan sonra kurulumda **Ek bilgi → Yine de çalıştır** adımı yeterlidir.
  Windows 11 Smart App Control açıksa imzasız uygulamaları engelleyebilir.
- Program yalnızca yerel BLE şeridi, `127.0.0.1:6742` OpenRGB sunucusu ve desteklenen HID
  cihazlarıyla konuşur; ağ üzerinden yalnızca GitHub Releases güncelleme denetimi yapar. Telemetri
  yoktur, ayarlar ve loglar bilgisayarında kalır.

**Code signing policy:** Proje, ileride onay alırsa resmi sürümleri [SignPath.io](https://signpath.io) /
[SignPath Foundation](https://signpath.org) ücretsiz imza programıyla imzalamayı planlıyor — ayrıntılar:
[CODE_SIGNING.md](CODE_SIGNING.md).

## Kurulum (Windows)

[Releases](../../releases/latest) sayfasından **`GlowDeckSetup-1.2.0.exe`** dosyasını indir (~30 MB).

- İlk sihirbaz sayfası dili sorar (Türkçe / English); sihirbazın tamamı seçilen dilde açılır.
- Yönetici izni gerekmez (`PrivilegesRequired=lowest`): `%LOCALAPPDATA%\Programs\GlowDeck`
  klasörüne kurulur; başlat menüsü girdisi ve masaüstü kısayolu (varsayılan işaretli) oluşur.
- Seçilen dil kurulum klasörüne `language.txt` olarak yazılır.
- Kurulum/güncelleme öncesi çalışan `GlowDeck.exe`'ye önce `--cikis` gönderilir (ışıklar
  güvenle kapanır), kapanmazsa `taskkill /F` yedeği devreye girer; kaldırmada da aynı kapatma
  yapılır. `settings.json` yoksa temiz `settings.default.json` şablonundan kopyalanır (ayarların
  güncellemelerden etkilenmez); `openrgb_exe` yolunu Ayarlar ya da `settings.json` içinden gir.
- Kaldırmada `GlowDeckAmbiyans` zamanlanmış görevi de silinir.
- Sessiz kurulum örneği:
  `GlowDeckSetup-1.2.0.exe /LANG=english /SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="C:\Test\GlowDeck"`

### Kaynak koddan çalıştırma

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\pythonw.exe -W ignore control.py
```

`requirements.txt` klavye/fare ışık senkronu için `hidapi` içerir; üretici yazılımı olmadan da
klavye ve fare HID cihazları doğrudan açılır.

Dil seçimi: `--dil tr|en` (ya da `--lang`) > `language.txt` > Windows arayüz dili.

## Ambiyans uygulaması (`ambience.py`)

Ambiyans süreci tek başına da çalışabilir (kontrol uygulaması paketliyken onu
`GlowDeck.exe --ambiyans --mod <mod>` ile başlatır):

- **Tepsi menüsü:** Durum (mod, fps, takip edilen pencere), **Mod ▸** (window, game, movie, music,
  dune, average, dominant, edge — `settings.json`a yazılır ve anında uygulanır), **Işıkları
  duraklat**, **Parlaklık tavanı ▸** (25/50/75/100), **Ayarlar…** (kaydırmalı panel: mod, fps,
  parlaklık, doygunluk, yumuşatma, eşik, minimum parlaklık, bayraklar, müzik kaynağı), **Çıkış**.
- **Masaüstü yardımcıları:** `start.bat` (gizli çalışır, tepsi simgesiyle), `game.bat` (`--mod game`),
  `stop.bat`, `autostart.bat` (iki oturum açılış görevi kurar: **`GlowDeckAmbiyans`** — oturum
  açılışından 20 sn sonra `autostart_mode` ile arka plan şerit ambiyansı; **`GlowDeckTepsi`** —
  35 sn sonra `--gizli` ile tepside GlowDeck; böylece kasa/klavye/fare ışıkları da açılışta yanar.
  Arka plan ambiyansı çalışırken şeridi o sürmeye devam eder, tepsi uygulaması canlı rengi yerel
  UDP `127.0.0.1:47650` üzerinden alıp kasa/klavye/fareye iletir; bir renge, temaya ya da efekte
  ilk dokunuşta uygulama şeridi eskisi gibi devralır), `autostart-remove.bat` (iki görevi de
  kaldırır), `GlowDeck.bat`.
- **Kilit / kapanma / uyku:** Ekran kilitlenince şerit kapatılır, kilit açılınca geri gelir
  (`settings.json` → `turn_off_on_lock: true`); kapanma/oturum kapatma ve uyku öncesi şerit söndürülür,
  uyanınca bağlantı ve son renk tazelenir.
- **Güç komutu notu:** Bu şerit `power off` sonrası geri açılmaz; "kapalı" görünüm parlaklık
  1/1000 (`0x0001`) yazılarak yapılır. Parlaklık ölçeği 0–1000'dir (`%100 = 1000 = 0x03E8`).

### `settings.json` (ambiyans)

| Anahtar | Anlamı |
|---|---|
| `mac` | cihaz adresi (boş → `GATT--DEMO` taranır; kayıtlı adres yanıt vermezse uygulama isimle taramaya düşer) |
| `mode` | `window` / `game` / `movie` / `music` / `dune` / `average` / `dominant` / `edge` (varsayılan `window`) |
| `monitor` | 1 = ana ekran, 2 = ikinci ekran, 0 = tüm ekranlar |
| `fps` / `fps_game` | ekran modlarında saniyede güncelleme (1–60, varsayılan 60) |
| `brightness` | parlaklık tavanı 0–100 (varsayılan 100) |
| `full_brightness` | `true`: ekran modlarında her zaman tavan; `false`: sahne parlaklığına göre kısılır |
| `saturation` | renk canlılığı çarpanı (1.0–2.0) |
| `smoothing` | 0.1–1.0; küçük = daha yumuşak geçiş |
| `min_brightness`, `threshold` | en düşük parlaklık (%) ve BLE'ye yazım eşiği |
| `turn_off_on_exit`, `turn_off_on_lock` | çıkışta / kilitliyken şeridi kapat |
| `music_source` | `loopback` = PC'nin çalan sesi (varsayılan), `input` = mikrofon |
| `music_input` | girdi aygıtı adı parçası (boş = varsayılan mikrofon) |
| `autostart_mode` | otomatik başlatma görevinin kullanacağı mod |
| `reconnect_seconds` | BLE yeniden bağlanma denemeleri arası saniye (varsayılan 3) |
| `openrgb_exe` | isteğe bağlı: kasa ışıkları için `OpenRGB.exe` tam yolu |

### Ambiyans modları

- `window` — **ön plandaki pencerenin** baskın canlı rengi (masaüstü hariç; masaüstündeyken tam
  ekrana düşer). Takip edilen kaynak tepsi durumunda ve `ambience.log` içinde görünür.
- `game` — aynı pencere baskın rengi; daha hızlı tepki, daha canlı ton.
- `movie` — **dış %18 kenar + baskın renk harmanı**; siyah barlar ve kenardaki gri pikseller
  sayılmaz, siyah sahnede son renk korunur; yumuşak tam ekran takip.
- `music` — ekranı değil **sesi** dinler: bas (25–250 Hz) kırmızı-turuncu, orta (250–2000 Hz)
  yeşil, tiz (2–10 kHz) mavi-mor; parlaklık ses seviyesiyle artar, bas vuruşunda kısa parlama;
  sessizlikte son renk en düşük parlaklıkta korunur. Kaynak: PC'nin çalan sesi (WASAPI loopback)
  ya da mikrofon.
- `dune` — Dune temasıyla aynı **yalnızca sıcak** Arrakis paletini 64 sn'lik yumuşak bir döngüde
  gezdirir: koyu kor gecesi → kızıl kum → baharat kehribarı → koyu amber → **gerçek amber #FFB000**
  (hue ~41°) → altın kum (255,197,60) → ikindi bakırı → gün batımı kızılı. Mavi/lacivert ve
  beyaz yoktur. Ekranın ortalama parlaklığı fazı hafifçe kaydırır (parlak ekran amber/altın kuma,
  karanlık ekran koyu kor/kızıla yakın kalır); parlaklık paletle birlikte %22–100 arasında nefes
  alır (`DUNE_PROFIL`: doygunluk 1,35, `full_brightness=False`, `min_brightness=22`).
- `average` — tüm ekranın ortalama rengi.
- `dominant` — tüm ekrandaki en baskın canlı renk.
- `edge` — tüm ekranın dış %18 çerçevesi.

Profil notu: `game`, `movie`, `music` ve `dune` modları `saturation` / `smoothing` / `threshold` /
`min_brightness` değerlerini kendi profiline göre ezer (`dune` ayrıca `full_brightness` değerini
`False` yapar, böylece parlaklık nefes alır); `brightness` tavanı her modda geçerlidir.

### Hız notları

- Ekran yakalama: kaynak koddan çalışırken DXGI/bettercam + OpenCV (~1–5 ms/kare, 60+ fps);
  paketli exe'de boyut için `cv2` dışlandığından mss/GDI yedeği kullanılır (~34 ms/kare → ~29 fps
  tavan).
- BLE: yanıtsız yazımda 60 kare 0.51 sn'de iletildi → ~118 kare/sn taşıma tavanı (yanıtlı yazım
  45 ms → 22/sn; bu yüzden `response=False`).
- Müzik: 48 kHz, 800 örnekli bloklar (16.7 ms = 60 Hz analiz).

## Komut satırı

- Kontrol uygulaması: `GlowDeck.exe` (masaüstü kısayolu / `GlowDeck.bat`) ya da geliştirme
  için `.venv\Scripts\python.exe control.py`
- Kontrol uygulamasını tamamen kapat (ışıklar söner): `GlowDeck.exe --cikis`
  (pencereyi X ile kapatmak yalnızca tepsiye küçültür)
- Tepside küçük başlat: `GlowDeck.exe --gizli` (diğer adlar: `--hidden`, `--tray`, `--minimized`);
  `GlowDeckTepsi` oturum açılış görevi bunu kullanır. Arka plan ambiyansı zaten çalışıyorsa gizli
  başlangıç onu korur (şeridi devralmaz) ve yalnızca kasa/klavye/fareyi senkronlar.
- Dil: `GlowDeck.exe --dil en` (ya da `--lang tr`); kalıcı seçim `language.txt`
- Exe derleme:

  ```powershell
  .venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name GlowDeck --icon glowdeck.ico --version-file version_info.txt `
    --hidden-import pystray._win32 --hidden-import PIL.ImageTk --hidden-import PIL._imagingtk `
    --hidden-import hid `
    --exclude-module cv2 --exclude-module PIL._avif --exclude-module PIL._webp `
    --exclude-module PIL._imagingcms --exclude-module setuptools --exclude-module pydoc `
    --exclude-module doctest --exclude-module numpy.f2py --exclude-module numpy.testing `
    control.py
  ```

  `dist\GlowDeck.exe` dosyasını proje köküne kopyala. Sürüm bilgisi `version_info.txt`
  dosyasındadır; `updater.py` içindeki `SURUM`, bu dosya ve `installer\GlowDeckSetup.iss` aynı
  sürümü göstermelidir (GitHub Actions iş akışı bunu denetler).
- Kurulum paketi:
  `"C:\Program Files\Inno Setup 7\ISCC.exe" installer\GlowDeckSetup.iss` → `release\GlowDeckSetup-1.2.0.exe`
  (önce exe'yi derleyip köke kopyala; betik: `installer\GlowDeckSetup.iss`, diller:
  `installer\lang_tr.txt`, `installer\lang_en.txt`). İmzalı sürüm GitHub Actions'da
  sürüm etiketiyle (`v1.2.0` ya da `v1.2.0-beta.1` gibi ön sürüm etiketi) derlenir; SignPath
  bilgileri tanımlı değilse iş akışı `SHA256SUMS.txt` ile imzasız bir sürüm yayınlar. SignPath
  ayarları için bkz. `CODE_SIGNING.md`.
- Ambiyans tek başına: `.venv\Scripts\python.exe ambience.py --mod game`
  (test: `--sure 10 --istatistik --tepsi-yok`)
- Tek renk / protokol testi: `.venv\Scripts\python.exe strip_cli.py kirmizi`
  (ayrıca `mavi`, `yesil`, `beyaz`, `off`, `on`, `color 255 40 0`, `brightness 100`, `mode water`,
  `speed 60`)

## Dosyalar

- `control.py` — **GlowDeck** ana uygulaması (renk, parlaklık, efekt, tema, sahne,
  zamanlama, kısayol, ekran takibi, ambiyans yönetimi, kasa ışıkları, TR/EN)
- `hotkeys.py` — Windows global kısayolları (`RegisterHotKey` iş parçacığı)
- `updater.py` — GitHub Releases sürüm denetimi
- `case_lights.py` — OpenRGB SDK istemcisi (TCP 6742) + `KasaIsik` arka plan sürücüsü (0 cihazda
  yeniden tarama/restart, MonsterTuning ipucu)
- `peripheral_lights.py` — klavye (AJAZZ AK820 Pro 2.4 GHz / kablolu) ve fare (Pusat Ghost Pro,
  CompX) HID ışık sürücüleri + `CevreIsik` yöneticisi; `peripheral-backup.json` farenin özgün LED
  baytlarını saklar (çalışırken oluşur, git'e girmez)
- `languages.py` — TR/EN altyapısı (`T()`, `language.txt`, `--dil/--lang`)
- `themes.py` — PC taraflı kesintisiz döngülü temalar (Dune, Matrix, Synthwave, Kor, Okyanus, Aurora)
- `ambience.py` — ambiyans ana döngüsü, modlar, ekran yakalama, kilit/uyku, tepsi
- `music.py` — müzik modu ses analizi (loopback / mikrofon), yumuşatılmış renk ve parlaklık
- `tray.py` — ambiyans tepsi simgesi + tkinter ayar paneli
- `strip.py` / `strip_cli.py` / `scan.py` — BLE protokolü, CLI ve cihaz tarama yardımcısı
- `settings.default.json` — temiz ambiyans varsayılanları (kurulumda `settings.json` olarak
  kopyalanır); yerel `settings.json`, `control-settings.json` ve `control.log` çalışırken oluşur ve
  git'e girmez
- `version_info.txt` — exe'nin Windows sürüm bilgisi (ProductName, FileVersion, CompanyName)
- `installer/` — Inno Setup betiği (`GlowDeckSetup.iss`) ve dil dosyaları
- `CODE_SIGNING.md`, `.github/workflows/release.yml`, `.github/signpath/artifact-configuration.xml`
  — imzalama durumu/politikası, derleme/imzalama/yayın iş akışı ve SignPath yapılandırması
- `docs/screenshot.png` — README'de kullanılan ana pencere ekran görüntüsü
- `.github/ISSUE_TEMPLATE/` — hata bildirimi / özellik isteği şablonları
- `start.bat`, `game.bat`, `stop.bat`, `stop.vbs`, `start-hidden.vbs`, `autostart*.bat/.ps1`,
  `GlowDeck.bat` — başlatıcılar ve otomatik başlatma yardımcıları
- `.github/FUNDING.yml`, `LICENSE` (MIT), `CONTRIBUTING.md`

## Nasıl geliştirildi (AI açıklaması)

Bu proje **OpenCode** (AI kodlama ajanı) ile birlikte geliştirildi; kullanılan model:
**DeepSeek V4.1 Flash 1214**. Kod, testler, arayüz ve dokümantasyonun büyük kısmı bu model
tarafından üretildi; her adım gerçek donanımla (BLE LED şerit + ASRock Monster Semruk Z790
kasa ışıkları + AJAZZ AK820 Pro klavye + Pusat Ghost Pro Wireless fare) test edilip doğrulandı.

## Destek Ol

Proje hoşuna gittiyse geliştirmeye devam etmem için destek olabilirsin:

- ❤️ **GitHub Sponsors:** [github.com/sponsors/omegaxls](https://github.com/sponsors/omegaxls)
  (tek seferlik ya da aylık; depo sayfasındaki **Sponsor** düğmesi `.github/FUNDING.yml` ile gelir)
- ⭐ **Yıldız ver** — görünürlüğü artırır.
- 🐞 **Hata bildir / fikir ver:** issue aç (Windows sürümü, cihaz modeli ve `control.log` son
  satırları çok yardımcı olur).
- 🌍 **Çeviri / kod:** yanlış çeviri, yeni tema ya da düzeltme için PR gönder (bkz.
  `CONTRIBUTING.md`).

### Destekçiler

GlowDeck'ü destekleyen herkese teşekkürler! 💜

_Henüz sponsor yok — [ilk sen ol](https://github.com/sponsors/omegaxls)._

## Lisans

[MIT](LICENSE) © omegaxls
