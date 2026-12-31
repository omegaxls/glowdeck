"""Komut satırı: python strip_cli.py [--mac ADRES] <komut> [değerler]"""
from __future__ import annotations

import argparse
import asyncio
import sys

from strip import MODES, Strip

NAMED = {
    "kirmizi": (255, 0, 0), "red": (255, 0, 0),
    "yesil": (0, 255, 0), "green": (0, 255, 0),
    "mavi": (0, 0, 255), "blue": (0, 0, 255),
    "sari": (255, 255, 0), "yellow": (255, 255, 0),
    "turuncu": (255, 90, 0), "orange": (255, 90, 0),
    "mor": (128, 0, 255), "purple": (128, 0, 255),
    "cyan": (0, 255, 255), "pembe": (255, 60, 120),
    "beyaz": (255, 255, 255), "white": (255, 255, 255),
}


async def run(args) -> None:
    if args.cmd == "tara":
        from scan import main as scan_main
        await scan_main()
        return
    if args.cmd == "list-modes":
        for k, v in sorted(MODES.items(), key=lambda kv: kv[1]):
            print(f"{v:3}  {k}")
        return

    dev = Strip(args.mac)
    try:
        await dev.connect()
        cmd = args.cmd
        if cmd == "on":
            await dev.power(True)
        elif cmd == "off":
            await dev.power(False)
        elif cmd == "color":
            await dev.color(*args.values)
        elif cmd in NAMED:
            await dev.color(*NAMED[cmd])
        elif cmd == "brightness":
            await dev.brightness(args.values[0])
        elif cmd == "mode":
            token = str(args.values[0]).lower()
            await dev.mode(MODES.get(token, int(token) if token.isdigit() else 0))
        elif cmd == "speed":
            await dev.speed(args.values[0])
        elif cmd == "direction":
            await dev.direction(str(args.values[0]).lower() in ("forward", "ileri"))
        elif cmd == "white":
            await dev.white()
        else:
            raise SystemExit(f"bilinmeyen komut: {cmd}")
        print(f"OK ({dev.address})")
        await asyncio.sleep(0.3)
    finally:
        await dev.disconnect()


def main() -> None:
    p = argparse.ArgumentParser(description="GlowDeck BLE LED şerit kontrolü")
    p.add_argument("--mac", help="cihaz adresi (boşsa GATT--DEMO taranır)")
    p.add_argument("cmd")
    p.add_argument("values", nargs="*", type=int)
    args = p.parse_args()
    try:
        asyncio.run(run(args))
    except Exception as e:
        print(f"HATA: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
