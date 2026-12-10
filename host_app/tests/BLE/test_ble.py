import asyncio
from bleak import BleakScanner, BleakClient


def notification_handler(sender, data):
    print(f"Sensor data: {data.hex(' ')}")


async def main():
    devices = await BleakScanner.discover(timeout=5)

    for i, device in enumerate(devices):
        print(i, device.name, device.address)

    index = int(input("Select device: "))

    async with BleakClient(devices[index]) as client:
        print("Connected:", client.is_connected)

        for service in client.services:
            for char in service.characteristics:
                print(char.uuid, char.properties)

                if "notify" in char.properties:
                    await client.start_notify(
                        char, notification_handler
                    )

        print("Listening for data...")
        await asyncio.sleep(60)


asyncio.run(main())