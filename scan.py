import asyncio
from bleak import BleakScanner

async def main():
    print("BLE taranıyor (8 sn)...")
    found = await BleakScanner.discover(timeout=8, return_adv=True)
    items = sorted(found.values(), key=lambda x: (x[0].name or "zzz").lower())
    for d, adv in items:
        print(f"{(d.name or '-'):24} {d.address}  rssi={adv.rssi}")

asyncio.run(main())
