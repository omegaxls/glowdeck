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

## v1.2.0-beta.1 — 2027-01-01

| File | Size (bytes) | SHA-256 | VirusTotal | Detections |
|---|---|---|---|---|
| `GlowDeck.exe` | 29,888,829 | `3CF83700F354BFF04507DCF13CE0D26EC575F552C23D7F4A83E4927E9AA43257` | [report](https://www.virustotal.com/gui/file/3cf83700f354bff04507dcf13ce0d26ec575f552c23d7f4a83e4927e9aa43257) | 3 / 74 (APEX: Malicious; Bkav: W32.Malware.2B412444; Microsoft: Trojan:Win32/Wacatac.B!ml) |
| `GlowDeckSetup-1.2.0.exe` | 31,614,910 | `BEC73B3900114467C58B87AF7B5DC0EF0AEB2696B51BBAB9DA46ACC6D4D46585` | [report](https://www.virustotal.com/gui/file/bec73b3900114467c58b87af7b5dc0ef0aeb2696b51bbab9da46acc6d4d46585) | 2 / 74 (DeepInstinct: MALICIOUS; Microsoft: Trojan:Win32/Wacatac.B!ml) |

## 1.2.0 development build — 2027-01-01

| File | Size (bytes) | SHA-256 | VirusTotal | Detections |
|---|---|---|---|---|
| `GlowDeck.exe` | 28,210,816 | `C45D3F5EF0C595B7355CA80FEDFA67B073B5F911D19BF2AC63D39B4EE7CEC14B` | [report](https://www.virustotal.com/gui/file/c45d3f5ef0c595b7355ca80fedfa67b073b5f911d19bf2ac63d39b4ee7cec14b) | 3 / 70 (Bkav Pro: W32.Malware.DE4A8D1C, Microsoft: Trojan:Win32/Wacatac.C!ml, SecureAge: Malicious) |
| `GlowDeckSetup-1.2.0.exe` | 29,941,417 | `90DC1EF1555CAABD56B3724A687A3E27B47AC84E03091003E2073B34C10C93F5` | [report](https://www.virustotal.com/gui/file/90dc1ef1555caabd56b3724a687a3e27b47ac84e03091003e2073b34c10c93f5) | 1 / 70 (Microsoft: Trojan:Win32/Wacatac.B!ml) |
