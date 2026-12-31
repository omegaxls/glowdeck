"""MR Star / GATT--DEMO BLE LED şerit kontrolü (Windows + bleak)."""
from __future__ import annotations

import asyncio
import colorsys
import os

from bleak import BleakClient, BleakScanner

DEVICE_NAME = "GATT--DEMO"
WRITE_CHAR = "0000fff3-0000-1000-8000-00805f9b34fb"

# Cihaz adı farklı yazılırsa (ör. GATT-DEMO, GATT--DEMO) yakalamak için
NAME_HINTS = ("GATT", "HX7118", "MRSTAR", "MR STAR")


# Tanılama: MRSTAR_BLE_TRACE=1 ile çalıştırılınca yazılan her BLE çerçevesi
# zaman damgasıyla bu dosyaya eklenir (control.py main içinde ayarlanır).
_izleme_yolu: str | None = None
_izleme_sayac = 0


def izleme_baslat(yol) -> None:
    global _izleme_yolu, _izleme_sayac
    _izleme_yolu = str(yol)
    _izleme_sayac = 0


def _frame(cmd: int, data: bytes) -> bytes:
    return bytes([0xBC, cmd, len(data)]) + data + bytes([0x55])


def build_power(on: bool) -> bytes:
    return _frame(0x01, bytes([1 if on else 0]))


def build_color_hs(hue: int, sat: int) -> bytes:
    """Doğrudan (hue 0-359, sat 0-1000) renk çerçevesi."""
    hue = int(round(hue)) % 360
    sat = max(0, min(1000, int(round(sat))))
    return _frame(0x04, bytes([hue >> 8, hue & 0xFF, sat >> 8, sat & 0xFF, 0, 0]))


def build_color_hsv(r: int, g: int, b: int) -> bytes:
    """RGB 0-255 -> cihazın HSV çerçevesi (hue 0-360, sat 0-1000)."""
    h, s, _ = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
    return build_color_hs(round(h * 360), round(s * 1000))


def build_static() -> bytes:
    """Efekt modundan sabit renk moduna döner (yakalanan çerçeve: BC 04 01 00 55)."""
    return _frame(0x04, bytes([0x00]))


def build_brightness(pct: int) -> bytes:
    """Parlaklık: yüzde 0-100 -> cihaz ölçeği 0-1000 (tam = 1000 = 0x03E8)."""
    yuzde = max(0, min(100, int(pct)))
    val = max(1, min(1000, int(round(yuzde * 10))))
    return _frame(0x05, bytes([val >> 8, val & 0xFF, 0, 0, 0, 0]))


def build_white() -> bytes:
    return _frame(0x13, bytes([0, 0]))


def build_mode(index: int) -> bytes:
    if not 1 <= index <= 117:
        raise ValueError("mode 1-117 arası olmalı")
    return _frame(0x06, bytes([index >> 8, index & 0xFF]))


def build_speed(value: int) -> bytes:
    return _frame(0x08, bytes([max(0, min(100, int(value)))]))


def build_direction(forward: bool) -> bytes:
    return _frame(0x07, bytes([0 if forward else 1]))


MODES = {
    "auto": 1, "symphony": 2, "energy": 3, "jumps": 4, "strobe": 7,
    "gradient": 10, "flutter": 26, "rgb-flutter": 27, "brush": 29,
    "opening": 35, "transition": 45, "water": 55, "flow": 63,
    "trailing": 76, "running": 91,
}


async def find_device(address: str | None = None, name: str | None = None, timeout: float = 8.0):
    """Adrese göre ya da isim ipucuna göre cihazı bulur."""
    if address:
        dev = await BleakScanner.find_device_by_address(address, timeout=timeout)
        if dev:
            return dev
    wanted = (name or DEVICE_NAME).upper()
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    for dev, adv in found.values():
        nm = (dev.name or adv.local_name or "").upper()
        if nm == wanted or any(h in nm for h in NAME_HINTS):
            return dev
    return None


class MrStar:
    """Kalıcı BLE bağlantısı; art arda hızlı renk yazımı için."""

    def __init__(self, address: str | None = None):
        self.address = address
        self.client: BleakClient | None = None
        self._last_power: bool | None = None
        self._koptu = False

    def _baglanti_koptu(self, _client=None) -> None:
        """Windows bağlantıyı düşürdüğünde haber verir; döngü hemen yeniden bağlanır."""
        self._koptu = True

    async def connect(self, timeout: float = 10.0) -> None:
        # Zaman aşımından kalan eski istemciyi kapat; Windows'ta askıda bağlantı bırakma.
        if self.client is not None:
            try:
                if self.client.is_connected:
                    await asyncio.wait_for(self.client.disconnect(), timeout=1.0)
            except Exception:
                pass
            self.client = None
        address = self.address
        if address:
            # Kayıtlı adres (ör. settings.json içindeki mac) ile bağlanmayı dene;
            # cihazın adresi değişmişse isimle taramaya düş.
            try:
                self._koptu = False
                self.client = BleakClient(address, timeout=timeout, disconnected_callback=self._baglanti_koptu)
                await asyncio.wait_for(self.client.connect(), timeout=timeout + 5.0)
                self._last_power = None
                return
            except Exception:
                self.client = None
                self.address = None
        # Windows BLE yığını bazen taramayı kendi süresi dolduktan sonra da askıda
        # bırakabiliyor; dış zaman aşımı işçinin sonsuza dek "Bağlanıyor…"da kalmasını önler.
        try:
            dev = await asyncio.wait_for(find_device(timeout=5.0), timeout=max(10.0, timeout) + 5.0)
        except asyncio.TimeoutError:
            raise TimeoutError("BLE taraması zaman aşımı") from None
        if not dev:
            raise RuntimeError("MR Star cihazı bulunamadı (GATT--DEMO). Açık mı?")
        address = dev.address
        self.address = address
        self._koptu = False
        self.client = BleakClient(address, timeout=timeout, disconnected_callback=self._baglanti_koptu)
        await asyncio.wait_for(self.client.connect(), timeout=timeout + 5.0)
        self._last_power = None

    async def disconnect(self) -> None:
        try:
            if self.client and self.client.is_connected:
                await asyncio.wait_for(self.client.disconnect(), timeout=3.0)
        except Exception:
            pass
        self.client = None

    @property
    def connected(self) -> bool:
        return bool(self.client and self.client.is_connected and not self._koptu)

    async def _write(self, frame: bytes, response: bool | None = None) -> None:
        """Çerçeveyi yazar.

        `response=None` (varsayılan) güvenilir moddur: GATT yanıtlı yazma
        (`response=True`) kullanılır; karakteristik yanıtlı yazmayı desteklemiyorsa
        ya da hata verirse yanıtsız yazmaya düşülür. Animasyon kareleri hız için
        `response=False` geçebilir.

        Her yazma zaman aşımına bağlıdır: BLE yığını yanıt vermezse sonsuza dek
        beklemek yerine bağlantı kopmuş sayılır; çağıran döngü yeniden bağlanır.
        """
        if not self.connected:
            await self.connect()
        try:
            if response is None or response is True:
                try:
                    await asyncio.wait_for(
                        self.client.write_gatt_char(WRITE_CHAR, frame, response=True),
                        timeout=3.0)
                except asyncio.TimeoutError:
                    raise
                except Exception:
                    await asyncio.wait_for(
                        self.client.write_gatt_char(WRITE_CHAR, frame, response=False),
                        timeout=2.0)
            else:
                await asyncio.wait_for(
                    self.client.write_gatt_char(WRITE_CHAR, frame, response=bool(response)),
                    timeout=1.5)
        except asyncio.TimeoutError:
            self._koptu = True
            raise TimeoutError("BLE yazma zaman aşımı") from None
        if _izleme_yolu:
            global _izleme_sayac
            try:
                import datetime as _dt
                _izleme_sayac += 1
                if _izleme_sayac % 200 == 1:
                    try:
                        if os.path.getsize(_izleme_yolu) > 1_000_000:
                            eski = _izleme_yolu + ".1"
                            if os.path.exists(eski):
                                os.remove(eski)
                            os.replace(_izleme_yolu, eski)
                    except Exception:
                        pass
                with open(_izleme_yolu, "a", encoding="utf-8") as _f:
                    _f.write(f"{_dt.datetime.now().strftime('%H:%M:%S.%f')[:-3]} {frame.hex(' ')}\n")
            except Exception:
                pass

    async def power(self, on: bool) -> None:
        await self._write(build_power(on))
        self._last_power = on

    async def ensure_on(self) -> None:
        if self._last_power is not True:
            await self.power(True)

    async def color(self, r: int, g: int, b: int) -> None:
        await self.ensure_on()
        await self._write(build_color_hsv(r, g, b))

    async def brightness(self, pct: int) -> None:
        await self.ensure_on()
        await self._write(build_brightness(pct))

    async def mode(self, index: int) -> None:
        await self.ensure_on()
        await self._write(build_mode(index))

    async def speed(self, value: int) -> None:
        await self._write(build_speed(value))

    async def direction(self, forward: bool) -> None:
        await self._write(build_direction(forward))

    async def white(self) -> None:
        await self.ensure_on()
        await self._write(build_white())

    async def static(self) -> None:
        """Cihazı efekt modundan sabit renk moduna alır."""
        await self.ensure_on()
        await self._write(build_static())
