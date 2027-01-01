# VirusTotal Results / VirusTotal Sonuçları

Every GlowDeck build is scanned on VirusTotal; results are recorded here and updated automatically
after each GitHub release (`.github/workflows/virustotal.yml` → `scripts/virustotal_report.py`).
Her GlowDeck derlemesi VirusTotal'de taranır; sonuçlar burada tutulur ve her GitHub sürümünden sonra
otomatik güncellenir.

> **Note / Not:** Builds are currently **unsigned** PyInstaller executables. Heuristic detections
> such as `Trojan:Win32/Wacatac` or generic `Malicious` labels are known false positives of packed
> Python binaries, not evidence of malware; the full source is in this repository and official
> releases will be code-signed via SignPath Foundation. / Derlemeler şu an **imzasız** PyInstaller
> paketleridir. `Trojan:Win32/Wacatac` gibi sezgisel uyarılar paketlenmiş Python ikililerinin
> bilinen yanlış pozitifleridir; kaynak kod bu depodadır ve resmi sürümler SignPath Foundation ile
> imzalanacaktır.

## 1.2.0 development build — 2027-01-01

| File | Size (bytes) | SHA-256 | VirusTotal | Detections |
|---|---|---|---|---|
| `GlowDeck.exe` | 28,210,816 | `C45D3F5EF0C595B7355CA80FEDFA67B073B5F911D19BF2AC63D39B4EE7CEC14B` | [report](https://www.virustotal.com/gui/file/c45d3f5ef0c595b7355ca80fedfa67b073b5f911d19bf2ac63d39b4ee7cec14b) | 3 / 70 (Bkav Pro: W32.Malware.DE4A8D1C, Microsoft: Trojan:Win32/Wacatac.C!ml, SecureAge: Malicious) |
| `GlowDeckSetup-1.2.0.exe` | 29,941,417 | `90DC1EF1555CAABD56B3724A687A3E27B47AC84E03091003E2073B34C10C93F5` | [report](https://www.virustotal.com/gui/file/90dc1ef1555caabd56b3724a687a3e27b47ac84e03091003e2073b34c10c93f5) | 1 / 70 (Microsoft: Trojan:Win32/Wacatac.B!ml) |
