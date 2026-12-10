import asyncio
from bleak import BleakScanner


async def main():
    print("Scanning BLE devices...")

    devices = await BleakScanner.discover(
        timeout=10,
        return_adv=True
    )

    sorted_devices = sorted(
        devices.values(),
        key=lambda item: item[1].rssi,
        reverse=True
    )

    for device, adv in sorted_devices:
        print(
            f"Name: {adv.local_name or device.name} | "
            f"MAC: {device.address} | "
            f"RSSI: {adv.rssi} dBm"
        )

        print(f"  Services: {adv.service_uuids}")
        print(f"  Manufacturer: {adv.manufacturer_data}")


asyncio.run(main())