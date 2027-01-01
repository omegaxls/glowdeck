# Contributing Guide / Katkı Rehberi

English first, Türkçe aşağıda.

## English

Thanks for your interest in GlowDeck! Every contribution is welcome:

### Bug reports
- Your Windows version (e.g. Windows 11 26100), LED strip / case model, and the feature you were
  using (theme, effect, screen tracking, case lights, ambience, scenes, schedule, hotkeys...).
- Steps to reproduce and the expected vs. actual behavior.
- The last lines of `control.log` (and `ambience.log` if present).

### Ideas & translations
- Open an issue for a new theme/mode idea, UI paper cuts, or missing/wrong translations.
  A screenshot helps a lot.

### Code
- Dev setup: Python 3.12 + `.venv` (see the README "Run from source" section).
- Before submitting:
  `.venv\Scripts\python.exe -m py_compile control.py control_schema.py control_util.py control_worker.py control_style.py control_widgets.py case_lights.py languages.py themes.py ambience.py music.py tray.py hotkeys.py updater.py strip.py strip_cli.py`
  and run the hardware-free tests: `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v`
  (then try the app from both Python and the built exe).
- Keep UI strings bilingual: `T("Türkçe", "English")` (see `languages.py`).
- File names and code identifiers are English; Turkish aliases are kept only for compatibility.
- Small, single-topic PRs are merged faster.

## Türkçe

GlowDeck'e ilgi gösterdiğin için teşekkürler! Katkıların için özel bir izin gerekmez:

### Hata bildirimi
- Windows sürümün (ör. Windows 11 26100), LED şerit / kasa modelin ve kullandığın özellik
  (tema, efekt, ekran takibi, kasa ışıkları, ambiyans, sahne, zamanlama, kısayol...).
- Sorunu yeniden üretme adımları, beklenen ve gerçekleşen davranış.
- `control.log` (ve varsa `ambience.log`) dosyasının son satırları.

### Fikir ve çeviri
- Yeni tema/mod fikri, arayüzde gözüne çarpan bir şey ya da yanlış/eksik çeviri için issue açman
  yeterli. Ekran görüntüsü eklemek işi çok kolaylaştırır.

### Kod
- Geliştirme ortamı: Python 3.12 + `.venv` (bkz. README "Kaynak koddan çalıştırma").
- Göndermeden önce:
  `.venv\Scripts\python.exe -m py_compile control.py control_schema.py control_util.py control_worker.py control_style.py control_widgets.py case_lights.py languages.py themes.py ambience.py music.py tray.py hotkeys.py updater.py strip.py strip_cli.py`
  ve donanımsız testleri çalıştır: `.venv\Scripts\python.exe -X utf8 -m unittest discover -s tests -v`
  (sonra mümkünse uygulamayı hem Python'dan hem derlenmiş exe'den açıp dene).
- Arayüz metinleri iki dilli olmalı: `T("Türkçe", "English")` (bkz. `languages.py`).
- Dosya adları ve kod tanımlayıcıları İngilizcedir; Türkçe adlar yalnızca uyumluluk için korunur.
- Küçük ve tek konuya odaklı PR'lar daha hızlı birleştirilir.

## License / Lisans
By contributing you agree that your changes are released under the MIT license (`LICENSE`).
Katkı göndererek değişikliklerinin MIT lisansı (`LICENSE`) altında yayınlanmasına izin vermiş olursun.
