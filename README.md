# GlowDeck — PC control + screen & music ambience

[![Sponsor](https://img.shields.io/badge/Sponsor-%E2%9D%A4-ff69b4?logo=github)](https://github.com/sponsors/omegaxls)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**English** · [Turkish](README.tr.md)

**GlowDeck** is a standalone Windows app that controls a **BLE LED strip**
(advertised as `GATT--DEMO`, e.g. `E4:98:BB:CC:FE:28`) together with your **OpenRGB case lights**
(tested with ASRock Monster Semruk Z790, 256 LEDs) and syncs the lights of a supported **keyboard**
(AJAZZ AK820 Pro, 2.4 GHz dongle or wired) and **mouse** (Pusat Ghost Pro Wireless). One dark,
rounded window — no Python install, no console window, lives in the system tray. Fully bilingual:
switch between **Turkish / English** at runtime from the header.

![GlowDeck main window](docs/screenshot.png)

> The strip is single-zone analog RGB, so all LEDs show the same color. Per-LED ambience needs an
> addressable strip (WS2812B + ESP32/WLED).
> While the phone app is connected to the strip, the PC cannot connect — close the phone app.
> If a phone (or any other BLE central) is paired to the strip and connects in the background, the
> strip can briefly jump to its default color and back; turn off Bluetooth on that phone when the
> PC controls the strip.

## Features

- **Main window layout:** the header (connection, live color, Settings, language, Exit), the scene
  bar and the always-visible power + brightness strip stay on top; the rest is organized into three
  tabs — **Color** (solid color, RGB sliders, palette, solid-color motion and the Devices card for
  case/keyboard/mouse status and quick toggles), **Themes & Effects** (theme tiles, theme speed,
  device effects) and **Screen & Ambience** (auto color from screen + ambience modes).
- **Light:** On/Off (visual off = brightness 0.1%; the device power-off command is never used
  because this hardware does not wake up from it) and a brightness slider.
- **Case lights (OpenRGB):** the app talks to the OpenRGB SDK server on TCP 6742. If `OpenRGB.exe`
  is not running, it is started headless (`--server --server-port 6742`) on demand. Case lights
  **follow the live strip color**; the card has a status badge, **Case On/Off** and **Sync: On/Off**
  buttons. A full exit also turns the case lights off (OpenRGB `Off` mode).
  Close Monster Control Center (`MONSTERRGBLED`) and Monster Tuning (`MonsterTuning.exe`, which
  keeps the ASRock LED controller busy through `AsrSvc.exe`) while using OpenRGB, otherwise the
  device is not found. If OpenRGB reports 0 devices the app asks the server to rescan, restarts its
  own OpenRGB server (20 s cooldown) and shows **Case · no controller (MonsterTuning?)**
  with a hint in `control.log`; after closing
  MonsterTuning, restart OpenRGB (or the app) so it finds the device again. OpenRGB is searched in
  common locations, via `OPENRGB_EXE`, `PATH`, or `settings.json` → `"openrgb_exe"` (the settings
  path is resolved next to the exe even in the packaged build).
  **Device selection:** Settings → Devices lists every OpenRGB device and shows the auto-detected
  role (case / keyboard / mouse). For the case you can pick **Automatic**, **All devices (\*)**
  (every device not used as keyboard/mouse) or a specific device name; automatic mode still prefers
  Monster/ASRock/Polychrome, then the first Direct-mode device. Any motherboard, RAM, GPU, fan or
  case controller supported by OpenRGB therefore works (ASUS Aura, MSI Mystic Light, Gigabyte RGB
  Fusion, ASRock Polychrome, Corsair, NZXT, ...).
- **Keyboard & mouse lights:** synchronizes the **AJAZZ AK820 Pro** (2.4 GHz dongle `0C45:FDFD`,
  usage page `FF60`, interface 3; wired `0C45:8009/800A` fallback) and the **Pusat Ghost Pro
  Wireless** (CompX `3554:F512` / `3554:F511`) with the live strip color — solid color mode, same RGB, original
  brightness/speed, no flash writes (the mouse LED frame is throttled to one update per 3 s and only
  when the color changes by more than 12 RGB; the mouse's original LED bytes are saved to
  `peripheral-backup.json`). The Lights card shows **Keyboard + Mouse · Connected** and has
  **Keyboard: On/Off** and **Mouse: On/Off** sync toggles; a full exit turns keyboard and mouse lights
  off as well. Requires `hidapi` (bundled in the installer/exe). Keyboard/mouse vendor software
  (`DeviceDriver.exe`, `Mouse Drive Beta.exe`) can briefly compete for the HID device — one retry is
  enough; a sleeping wireless mouse is detected silently and picked up again when it wakes.
  **Other popular keyboards/mice (OpenRGB):** any keyboard or mouse that OpenRGB supports in Direct
  mode — e.g. Corsair (K70/K65/…), Razer (BlackWidow, Huntsman, DeathAdder, Basilisk, Viper), Logitech
  G (G915/G815/G512, G502/G Pro…), SteelSeries (Apex, Rival, Aerox), HyperX (Alloy, Pulsefire), ASUS
  ROG, MSI, Gigabyte, Cooler Master, Keychron, Glorious — is synced with the strip color. Devices
  whose OpenRGB name looks like a keyboard/mouse are picked automatically; any other device can be
  assigned in Settings → Devices (case / keyboard / mouse; stored in `control-settings.json` as
  `openrgb_case_device`, `openrgb_keyboard_device`, `openrgb_mouse_device`). The keyboard/mouse
  sync toggles and the full-exit off apply to them as well, and the native AJAZZ/Pusat HID drivers
  keep working alongside OpenRGB.
- **Solid color motion:** four seamless soft loops (no jump or flash when a loop wraps; each
  starts at a comfortable level and keeps a floor of at least 16% so the strip does not flicker at
  low PWM): **Nefes (Breath)** — soft 4.8 s brighten/fade (24–100%, starts at peak); **Derin Nefes
  (Deep Breath)** — slower, deeper 8.4 s breath with soft holds (16–100%, starts at peak);
  **Nabız (Pulse)** — double-beat 1.6 s heartbeat (16–100%, two smooth bumps); **Mum (Candle)** —
  soft flickering candle light in a seamless 6 s loop. They animate the selected solid
  color's brightness (hue/saturation stay the same). Picking another color while a motion is active
  keeps it running with the new color; the theme speed slider (0.5×–2.0×) applies; pressing the
  active button again or **Back to solid color** stops it. Saved in scenes and on exit.
- **Color:** RGB sliders, live preview and a 15-color palette — Red `#FF0000`, Orange `#FF6E14`,
  **Amber `#FFA000`**, Yellow `#FFFF00`, Lime, Green, **Turquoise `#40E0D0`**, Cyan, Blue, Indigo,
  Purple, Pink, White, Warm white, Daylight (hover shows the color name on the swatch).
- **Device effects:** only the 62 named/working modes out of 1–117 are listed (empty slots hidden),
  with speed (0–100) and direction (forward/reverse).
- **Themes (PC-rendered, ~30 fps):** every theme is a **seamless loop** — the palette is circular,
  colors flow in one direction and never jump at the end; brightness only changes with a slow
  "breath" (no flashes, ~1–3/255 change per frame).
  - **Dune** — dark ember night → crimson sand → spice amber → **true amber #FFB000** → golden
    sand (255,204,96; no white-out) → afternoon copper → dark ember night (56 s loop; warm-only
    palette so no pink/purple/blue interpolation appears between stops)
  - **Matrix** — dark green → neon green → dark green (24 s loop)
  - **Synthwave** — pink → purple → blue → cyan → violet → magenta → pink (44 s loop)
  - **Ember** — dark ember → flame orange → warm yellow → fading embers (26 s loop)
  - **Ocean** — deep blue → turquoise → light water blue → deep blue (46 s loop)
  - **Aurora** — emerald → turquoise → ice blue → purple → lilac → sea green (50 s loop)
  - Theme speed 0.5×–2.0×; stop with "Back to solid color".
- **Auto color from screen:** finds the dominant vivid color of the **foreground window**
  (desktop excluded) or the **full screen** and writes it to the strip. Capture uses
  DXGI/bettercam with an mss/GDI fallback; no background process or delay. Stops when you pick a
  color, theme or effect.
- **Ambience modes:** Window, Game, Movie, Music, Dune, Average, Dominant, Edge — runs in the
  background (`ambience.py` process; Start/Stop from the card). The Music mode (`music.py`) is
  smooth: hue moves at most ~45°/s (time constant ~0.55 s), saturation and brightness are
  exponentially smoothed, beat flash is small (~+12%).
- **Scenes & playlist:** four built-in scenes (**Game, Movie, Night, Chill**) plus up to four
  custom scenes. A scene stores the current color, brightness, theme/effect and settings, plus case
  light sync/on-off. **＋ Save** stores the current state under a name; right-click a custom scene
  to delete it. **▶ Playlist** cycles through all scenes at the interval set in Settings
  (default 30 s; paused while night mode / scheduled off is active).
- **Schedule & night mode:** automatic **off / on** at fixed times, and an optional **night mode**
  (warm, dim light in the evening; restores the daytime state in the morning). All times are
  `HH:MM` (24 h) and may cross midnight. The daytime state is remembered so a reboot during night
  mode does not lose your settings.
- **Global hotkeys** (work while the app is in the background, toggleable in Settings):
  - `Ctrl+Alt+L` — lights on / off
  - `Ctrl+Alt+N` — next theme
  - `Ctrl+Alt+↑ / ↓` — brightness +10 / −10
  - `Ctrl+Alt+1 … 4` — apply scene 1–4 (built-in + custom order)
- **Update check:** on startup (optional) the app asks GitHub Releases for the latest tag; if a
  newer version exists, a link appears in the footer and opens the release page. Tray menu →
  *Check for updates* runs the check on demand.
- **TR / EN:** every label, theme name, effect name, mode, tray menu, dialog and log message is
  bilingual (`languages.py`, `T(tr, en)`). The installer asks for the language first.
- **Live preview:** top-right badge shows the real color being written (HEX) or the ambience mode.
- **Tray + background:** closing the window (X) minimizes to the tray and keeps controlling the
  lights (screen tracking, themes, ambience — no freezing at the last color). Click the tray icon or
  start the app again to bring the window back; only one window can run. Tray menu: **Show
  Window**, **Lights On / Off**, **Scenes ▸**, **Check for updates**, **Exit (turn lights off)**.
  A full exit also stops the background ambience and turns the strip off (brightness 1/1000).
- **Settings:** the **⚙ Settings** button opens the dark dialog for schedule, night mode, global
  hotkeys, scene playlist interval and update check.

State is stored in `control-settings.json` and the log in `control.log` (next to the exe).

### What's new in 1.2.0

- **The name stays GlowDeck** — app, exe (`GlowDeck.exe`), installer
  (`GlowDeckSetup-1.2.0.exe`), scheduled task (`GlowDeckAmbiyans`), window/tray titles and file names
  are **GlowDeck**; data files (`control-settings.json`, `settings.json`) are kept; uninstall also
  removes the `GlowDeckAmbiyans` scheduled task.
- **More compact UI** — on 1920x1080 and similar screens the window is automatically scaled to at
  most ~80% of the work area height; card spacing is tighter and long explanations moved into
  tooltips; when the monitor layout/resolution changes (`WM_DISPLAYCHANGE`) the UI is re-fitted.
- **Shutdown and sleep fixes** — lights are now turned off in parallel at `WM_QUERYENDSESSION`
  (before Windows ends the session); the sleep notification blocks the window for at most ~0.45 s;
  case and keyboard/mouse lights also turn off for sleep and return to the last color on resume.
- **Reliability** — stale BLE clients are cleaned up on write timeout; logs rotate at 1 MB
  (`control.log.1`, `ambience.log.1`, `ble-writes.log.1`); ambience `--ayar` reset keeps
  `openrgb_exe` and `mac`; tray settings are bilingual.
- **Uninstall cleanup** — the `GlowDeckAmbiyans` scheduled task is removed on uninstall.
- **Version info and signing preparation** — `GlowDeck.exe` carries ProductName /
  FileVersion / CompanyName; the installer is `GlowDeckSetup-1.2.0.exe`. The project applied to
  the SignPath Foundation free code-signing programme in December 2026; the application was not
  approved at this time because the Foundation requires more public visibility. Releases are
  therefore **unsigned** for now; a signing policy (`CODE_SIGNING.md`) and GitHub Actions
  workflow (`.github/workflows/release.yml`) are ready for signing if a future application is
  approved.

## Security, code signing and the "Windows protected your PC" warning

The app is open source (MIT) and its source lives in this repository. Windows SmartScreen shows an
**"Unknown publisher"** warning for unsigned files or files without enough download history; it is
not a virus detection. Current releases are **unsigned**: the project applied to the SignPath
Foundation free code-signing programme in December 2026, but the Foundation declined at this time
because the project does not yet have enough public visibility, and will accept a new application
after the project gains broader recognition.

- **Verify your download (PowerShell):**

  ```powershell
  Get-AuthenticodeSignature .\GlowDeckSetup-1.2.0.exe | Format-List Status, SignerCertificate
  Get-FileHash .\GlowDeckSetup-1.2.0.exe -Algorithm SHA256
  ```

  Compare the SHA-256 with `SHA256SUMS.txt` from the same release. The current unsigned builds
  show `NotSigned` in `Get-AuthenticodeSignature`; if a future release is signed, `Status` must be
  **Valid** with signer **SignPath Foundation**.
- **VirusTotal:** scan results for every build (hashes, report links and heuristic detections) are
  recorded in [VTRESULTS.md](VTRESULTS.md) and updated automatically after each release. Heuristic
  detections on unsigned PyInstaller executables (for example `Trojan:Win32/Wacatac`) are known
  false positives; the full source is in this repository.
- Click **More info → Run anyway** in the installer after checking the checksum. Windows 11
  Smart App Control may block unsigned apps.
- The app only talks to the local BLE strip, the `127.0.0.1:6742` OpenRGB server and supported HID
  devices; its only network request is the GitHub Releases update check. No telemetry; settings and
  logs stay on your PC.

**Code signing policy:** The project intends to sign official releases through the free
[SignPath.io](https://signpath.io) / [SignPath Foundation](https://signpath.org) programme if a
future application is approved — details in [CODE_SIGNING.md](CODE_SIGNING.md).

## Install (Windows)

Download **`GlowDeckSetup-1.2.0.exe`** from the [Releases](../../releases/latest) page (~30 MB).

- The first wizard page asks for the language (Turkish / English); the whole wizard follows it.
- No admin rights needed (`PrivilegesRequired=lowest`): installs to
  `%LOCALAPPDATA%\Programs\GlowDeck`, with a Start-menu entry and a desktop shortcut
  (checked by default).
- The chosen language is written to `language.txt` in the install folder.
- Before installing/updating, a running `GlowDeck.exe` receives `--cikis` (lights are turned
  off safely), with `taskkill /F` as fallback; uninstall does the same. If `settings.json` is
  missing, it is copied from the clean `settings.default.json` template (your settings survive
  updates); set `openrgb_exe` in Settings or `settings.json`.
- Uninstall also removes the `GlowDeckAmbiyans` scheduled task.
- Silent install example:
  `GlowDeckSetup-1.2.0.exe /LANG=english /SILENT /SUPPRESSMSGBOXES /NORESTART /DIR="C:\Test\GlowDeck"`

### Run from source

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\pythonw.exe -W ignore control.py
```

`requirements.txt` includes `hidapi` for the keyboard/mouse light sync; without the vendor
software the keyboard and mouse HID devices are opened directly.

Language selection: `--dil tr|en` (or `--lang`) > `language.txt` > Windows UI language.

## Ambience app (`ambience.py`)

The ambience process can also run on its own (the control app starts it with
`GlowDeck.exe --ambiyans --mod <mode>` when packaged):

- **Tray menu:** Status (mode, fps, followed window), **Mode ▸** (window, game, movie, music, dune,
  average, dominant, edge — saved to `settings.json` and applied instantly), **Pause lights**,
  **Brightness cap ▸** (25/50/75/100%), **Settings…** (sliders panel: mode, fps, brightness,
  saturation, smoothing, threshold, minimum brightness, flags, music source), **Exit**.
- **Desktop helpers:** `start.bat` (hidden, tray icon), `game.bat` (`--mod game`),
  `stop.bat`, `autostart.bat` (creates two logon tasks: **`GlowDeckAmbiyans`** — background strip
  ambience 20 s after logon with `autostart_mode`; **`GlowDeckTepsi`** — GlowDeck in the tray 35 s
  after logon via `--gizli`, so case/keyboard/mouse lights also turn on. While the background
  ambience runs it keeps driving the strip and the tray app forwards its live color over local UDP
  `127.0.0.1:47650`, so case/keyboard/mouse follow the ambience; the first click on a color, theme
  or effect lets the app take over the strip as before), `autostart-remove.bat` (removes both
  tasks), `GlowDeck.bat`.
- **Lock / shutdown / sleep:** on screen lock the strip is turned off and restored when unlocked
  (`settings.json` → `turn_off_on_lock: true`); on shutdown/logoff and before sleep the strip is
  turned off, and on resume the connection and last color are refreshed.
- **Power command note:** this strip does not come back from `power off`; everything "off" is
  brightness 1/1000 (`0x0001`). Brightness scale is 0–1000 (`100% = 1000 = 0x03E8`).

### `settings.json` (ambience)

| Key | Meaning |
|---|---|
| `mac` | device address (empty → scan for `GATT--DEMO`; the app also falls back to scanning if the stored address no longer answers) |
| `mode` | `window` / `game` / `movie` / `music` / `dune` / `average` / `dominant` / `edge` (default `window`) |
| `monitor` | 1 = primary, 2 = second, 0 = all screens |
| `fps` / `fps_game` | updates per second for screen modes (1–60, default 60) |
| `brightness` | brightness cap 0–100 (default 100) |
| `full_brightness` | `true`: always use the cap in screen modes; `false`: dim with scene brightness |
| `saturation` | color vividness multiplier (1.0–2.0) |
| `smoothing` | 0.1–1.0; smaller = softer transitions |
| `min_brightness`, `threshold` | minimum brightness (%) and BLE write threshold |
| `turn_off_on_exit`, `turn_off_on_lock` | turn off on exit / while locked |
| `music_source` | `loopback` = system audio (default), `input` = microphone |
| `music_input` | input device name fragment (empty = default mic) |
| `autostart_mode` | mode used by the autostart task |
| `reconnect_seconds` | seconds between BLE reconnect attempts (default 3) |
| `openrgb_exe` | optional full path to `OpenRGB.exe` for case lights |

### Ambience modes

- `window` — dominant vivid color of the **foreground window** (desktop excluded; falls back to
  full screen on the desktop). Followed source is shown in the tray status and `ambience.log`.
- `game` — same window-dominant color, faster reaction and more vivid tone.
- `movie` — **outer 18% edge + dominant color blend**; black bars and gray pixels on the edge are
  ignored, black scenes keep the last color; smooth full-screen tracking.
- `music` — reacts to **audio**, not the screen: bass (25–250 Hz) red-orange, mids (250–2000 Hz)
  green, treble (2–10 kHz) blue-purple; brightness rises with volume, short beat flash on bass;
  silence keeps the last color at minimum brightness. Source: system audio (WASAPI loopback) or mic.
- `dune` — slowly cycles the same **warm-only** Arrakis palette as the Dune theme over a 64 s
  loop: dark ember night → crimson sand → spice amber → deep amber → **true amber #FFB000**
  (hue ~41°) → golden sand (255,197,60) → afternoon copper → sunset crimson. No blue/navy and no
  white. Screen average brightness nudges the phase (bright screens stay near amber/golden sand,
  dark screens near ember/crimson); brightness breathes between 22% and 100% with the palette
  (`DUNE_PROFIL`: saturation 1.35, `full_brightness=False`, `min_brightness=22`).
- `average` — average color of the whole screen.
- `dominant` — most dominant vivid color on the whole screen.
- `edge` — outer 18% edge of the whole screen.

Profile note: `game`, `movie`, `music` and `dune` override `saturation` / `smoothing` / `threshold` /
`min_brightness` with their own profile (`dune` also sets `full_brightness=False` so brightness
breathes); the `brightness` cap always applies.

### Performance notes

- Screen capture: DXGI/bettercam + OpenCV (~1–5 ms/frame, 60+ fps) when run from source;
  the packaged exe excludes `cv2` for size, so it falls back to mss/GDI (~34 ms/frame → ~29 fps
  ceiling).
- BLE: 60 frames in 0.51 s without response → ~118 fps transport ceiling (with response 45 ms →
  22/s; hence `response=False`).
- Music: 48 kHz, 800-sample blocks (16.7 ms = 60 Hz analysis).

## Command line

- Control app: `GlowDeck.exe` (desktop shortcut / `GlowDeck.bat`) or, for development,
  `.venv\Scripts\python.exe control.py`
- Close the control app completely (lights off): `GlowDeck.exe --cikis`
  (closing the window with X only minimizes to tray)
- Start minimized to tray: `GlowDeck.exe --gizli` (aliases `--hidden`, `--tray`, `--minimized`);
  used by the `GlowDeckTepsi` logon task. If the background ambience is already running, a hidden
  start keeps it (does not take over the strip) and only syncs case/keyboard/mouse.
- Language: `GlowDeck.exe --dil en` (or `--lang tr`); persistent choice in `language.txt`
- Build the exe:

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

  Copy `dist\GlowDeck.exe` to the project root. Version info lives in `version_info.txt`;
  `SURUM` in `updater.py`, that file and `installer\GlowDeckSetup.iss` must agree (the GitHub
  Actions workflow checks this).
- Build the installer:
  `"C:\Program Files\Inno Setup 7\ISCC.exe" installer\GlowDeckSetup.iss` → `release\GlowDeckSetup-1.2.0.exe`
  (build/copy the exe first; script: `installer\GlowDeckSetup.iss`, languages: `installer\lang_tr.txt`,
  `installer\lang_en.txt`). Releases are built by GitHub Actions on a version tag (`v1.2.0` or a
  pre-release tag such as `v1.2.0-beta.1`); without SignPath credentials the workflow publishes an
  unsigned release with `SHA256SUMS.txt`. See `CODE_SIGNING.md` for SignPath setup.
- Ambience standalone: `.venv\Scripts\python.exe ambience.py --mod game`
  (test: `--sure 10 --istatistik --tepsi-yok`)
- Single-color / protocol test: `.venv\Scripts\python.exe strip_cli.py red`
  (also `green`, `blue`, `yellow`, `orange`, `purple`, `pink`, `white`, `off`, `on`, `color 255 40 0`, `brightness 100`, `mode water`, `speed 60`)

## Files

- `control.py` — **GlowDeck** main app (color, brightness, effects, themes, scenes, schedule,
  hotkeys, screen tracking, ambience management, case lights, TR/EN)
- `hotkeys.py` — Windows global hotkeys (`RegisterHotKey` thread)
- `updater.py` — GitHub Releases version check
- `case_lights.py` — OpenRGB SDK client (TCP 6742) + background case-light driver (rescan/restart
  on 0 devices, MonsterTuning hint)
- `peripheral_lights.py` — keyboard (AJAZZ AK820 Pro 2.4 GHz / wired) and mouse (Pusat Ghost Pro,
  CompX) HID light drivers + peripheral light manager; `peripheral-backup.json` stores the mouse's
  original LED bytes (created at runtime, git-ignored)
- `languages.py` — TR/EN infrastructure (`T()`, `language.txt`, `--dil/--lang`)
- `themes.py` — PC-rendered seamless-loop themes (Dune, Matrix, Synthwave, Ember, Ocean, Aurora)
- `ambience.py` — ambience main loop, modes, screen capture, lock/sleep, tray
- `music.py` — music mode audio analysis (loopback / microphone), smoothed color & brightness
- `tray.py` — ambience tray icon + tkinter settings panel
- `strip.py` / `strip_cli.py` / `scan.py` — BLE protocol, CLI and device scan helper
- `settings.default.json` — clean ambience defaults (copied to `settings.json` on install);
  local `settings.json`, `control-settings.json` and `control.log` are created at runtime and
  git-ignored
- `version_info.txt` — Windows version info for the exe (ProductName, FileVersion, CompanyName)
- `installer/` — Inno Setup script (`GlowDeckSetup.iss`) and language files
- `CODE_SIGNING.md`, `.github/workflows/release.yml`, `.github/signpath/artifact-configuration.xml`
  — code signing status/policy, build/sign/release workflow and SignPath artifact configuration
- `docs/screenshot.png` — main window screenshot used in the README
- `.github/ISSUE_TEMPLATE/` — bug report / feature request templates
- `start.bat`, `game.bat`, `stop.bat`, `stop.vbs`, `start-hidden.vbs`, `autostart*.bat/.ps1`,
  `GlowDeck.bat` — launchers and autostart helpers
- `.github/FUNDING.yml`, `LICENSE` (MIT), `CONTRIBUTING.md`

## How it was built (AI disclosure)

This project was developed together with **OpenCode** (an AI coding agent) using the
**DeepSeek V4.1 Flash 1214** model. Most of the code, tests, UI and documentation were produced by
this model and verified step by step on real hardware (BLE LED strip + ASRock Monster Semruk
Z790 case lights + AJAZZ AK820 Pro keyboard + Pusat Ghost Pro Wireless mouse).

## Support

If this project is useful to you, you can support its development:

- ❤️ **GitHub Sponsors:** [github.com/sponsors/omegaxls](https://github.com/sponsors/omegaxls)
  (one-time or monthly; the **Sponsor** button on the repo comes from `.github/FUNDING.yml`)
- ⭐ **Star the repo** — it helps visibility.
- 🐞 **Report bugs / share ideas** via issues (Windows version, device model and the last lines of
  `control.log` help a lot).
- 🌍 **Translations / code:** send a PR for a wrong translation, a new theme or a fix (see
  `CONTRIBUTING.md`).

### Supporters

Thank you to everyone supporting GlowDeck! 💜

_No sponsors yet — [be the first](https://github.com/sponsors/omegaxls)._

## License

[MIT](LICENSE) © omegaxls
