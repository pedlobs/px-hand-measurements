# HAND sensor firmware

HAND samples four analog sensors on an STM32WB55RG to study finger force and movement. The host receives raw ADC counts. Conversion to physical units requires sensor calibration.

## Build and run

1. Open STM32CubeIDE with a fresh workspace. Choose **File > Import > General > Existing Projects into Workspace** and select the folder containing `.project`.
2. Select **Firmware_Projet_HAND**, activate **Debug**, then choose **Project > Clean** and **Build Project**. Check for a newly linked `Debug/Firmware_Projet_HAND.elf`. The Flash linker script is in the project root.
3. For a hardware test, use a matching board with a compatible STM32WB BLE stack already installed on CPU2. Create a local ST-LINK debug configuration for the application ELF. The CPU2 binary is separate.

The project includes HAL, CMSIS, USB Device, WPAN and supporting utilities. The IOC records CubeMX 6.15.0 and STM32Cube FW_WB 1.23.0. Build the checked-in sources directly. Regeneration is unnecessary and may overwrite local changes.

## Acquisition and outputs

In `Core/Src/main.c`, the TIM16 interrupt schedules an ADC1 scan every 200 µs (prescaler 63, period 199). DMA transfers four 12-bit readings in rank order. C0 through C3 correspond to ADC inputs 1, 2, 5 and 6. The completion callback fills USB double buffers and, while subscribed, the BLE queue. TIM1 and TIM2 provide PWM on channels 1 and 3 of each timer.

## Binary protocol

Each acquisition occupies eight bytes. Offsets 0, 2, 4 and 6 contain C0, C1, C2 and C3 respectively as unsigned little-endian 16-bit integers. Acquisitions appear in time order. At 5,000 acquisitions/s the nominal payload is 40,000 bytes/s per stream.

| Interface | Acquisitions | Payload | Nominal collection time |
| --- | ---: | ---: | ---: |
| USB CDC batch | 16 | 128 bytes | 3.2 ms |
| BLE notification | 30 | 240 bytes | 6 ms |

**USB** — Connect the device USB port and open its virtual COM port in binary mode. Accumulate reads until 128 bytes are available, consume one batch and retain excess bytes. Reads can split or combine batches. Start at a known boundary. There is no in-band marker to recover alignment after a byte slip. See `USB_Device/App`.

**BLE** — Scan for `HAND_SENSOR`, connect and discover service `00000000-cc7a-482a-984a-7f2ed5b3e58f`. Negotiate ATT MTU of at least 243 (configured maximum 247). Subscribe to notifications on `Force_Data` (`00000000-8e22-4541-9d4c-21edae82ed19`). Check each callback for 240 bytes. The device prefers 2M PHY and requests 251 TX octets via Data Length Extension. Actual parameters depend on the peer. See `STM32_WPAN/App`.

Decode an aligned USB batch or a single BLE value with the Python standard library.

```python
import struct

def decode(payload, interface):
    expected = {"usb": 128, "ble": 240}[interface]
    if len(payload) != expected:
        raise ValueError(f"Expected {expected} bytes, got {len(payload)}")
    return list(struct.iter_unpack("<4H", payload))
```

## Validation and limitations

Previous BLE tests reported 40,000 bytes/s. USB has the same target. Neither stream carries a sequence number or timestamp, so throughput alone cannot establish loss-free delivery. During a sustained capture compare byte counts against elapsed time and inspect `adc_missed`, `usb_busy_count` and `ble_batches_dropped` in the debugger. A busy event alone does not quantify lost samples.

STM32CubeIDE imported the project. A local Debug build produced an ARM ELF. Hardware operation and sustained throughput have not been retested since cleanup.
