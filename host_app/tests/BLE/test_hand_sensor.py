import asyncio
import struct
from datetime import datetime
from bleak import BleakClient
import time

ADDRESS = "00:80:E1:26:FE:05"

CHAR_UUID = "00000000-8e22-4541-9d4c-21edae82ed19"

last_print = 0.0


def notification_handler(sender, data):
    global last_print

    if len(data) != 240:
        print(f"Unexpected packet size: {len(data)}")
        return

    values = struct.unpack("<120H", data)

    c0 = values[0::4]
    c1 = values[1::4]
    c2 = values[2::4]
    c3 = values[3::4]

    now = time.monotonic()

    if now - last_print < 0.25:
        return

    last_print = now

    print(
        f"C0: {sum(c0)/len(c0):7.1f} | "
        f"C1: {sum(c1)/len(c1):7.1f} | "
        f"C2: {sum(c2)/len(c2):7.1f} | "
        f"C3: {sum(c3)/len(c3):7.1f}"
    )
async def main():
    print(f"Connecting to {ADDRESS}...")

    async with BleakClient(ADDRESS, timeout=20) as client:
        print(f"Connected: {client.is_connected}")

        await client.start_notify(
            CHAR_UUID,
            notification_handler
        )

        print("Receiving sensor data...")

        while client.is_connected:
            await asyncio.sleep(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nTest stopped.")