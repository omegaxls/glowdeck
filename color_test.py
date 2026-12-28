"""Cihazın renk çarkını anlamak için sırayla saf tonları gönderir."""
import asyncio
import sys

from mrstar import MrStar, build_brightness, WRITE_CHAR
from ambience import _frame_color

TESTLER = [
    ("kirmizi  (hue 0)", 0),
    ("sari     (hue 60)", 60),
    ("yesil    (hue 120)", 120),
    ("camgobegi(hue 180)", 180),
    ("mavi     (hue 240)", 240),
    ("mor      (hue 300)", 300),
]


async def main():
    sure = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
    dev = MrStar("E4:98:BB:CC:FE:28")
    await dev.connect()
    await dev.power(True)
    await dev.brightness(100)
    for ad, hue in TESTLER:
        frame = _frame_color(hue, 1000)
        await dev.client.write_gatt_char(WRITE_CHAR, frame, response=False)
        print(f"{ad}: {frame.hex()}", flush=True)
        await asyncio.sleep(sure)
    await dev.disconnect()


asyncio.run(main())
