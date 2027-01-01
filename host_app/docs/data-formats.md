# Protocols and data formats

## BLE

| Item | Value |
|---|---|
| Device name | `HAND_SENSOR` (an address can also be used) |
| Service UUID | `00000000-cc7a-482a-984a-7f2ed5b3e58f` (defined in `config.py`, not used by the app) |
| Characteristic (notify/read) | `00000000-8e22-4541-9d4c-21edae82ed19` |
| Packet | 240 bytes, `<120H` |

The packet holds 120 little-endian `uint16` values: 30 samples interleaved as `C0, C1, C2, C3`. Packets of any other size are discarded. LED states are computed by the app: on when the value is 2048 or higher.

The `timestamp` is assigned by the computer during decoding. The 30 samples in a packet therefore have nearly identical times, which do not represent the acquisition instants.

## UART

Default baud rate: 115200 (selectable in the app). One sample per line, terminated by `\n`, in either format:

```text
{"s": [100, 200, 300, 400], "l": [0, 0, 0, 0]}
100,200,300,400
```

- **JSON:** the keys `sensors` and `leds` are also accepted. Missing sensor values are filled with 0.
- **Text:** separators can be commas, semicolons or spaces. At least 4 values are required. If there are 8 or more, values 5 to 8 are the LED states. Decimals are truncated.

If LED values are missing, an LED is on when its sensor value is 2048 or higher. Malformed lines are ignored.

Commands typed in the app are sent to the device as text terminated by `\n`.

## Workbook (`.xlsx`)

Saved in `data/` as `hand_measurements_<date>_<time>_<microseconds>.xlsx`.

Columns: `Timestamp, Name, DOB, Age, Description, Movement, Finger, Sensor Position, C0, C1, C2, C3`.

`Timestamp` is the computer's local time in ISO 8601 format, without time zone. Sensor values are raw readings.

| Movement | Recorded channels | Others |
|---|---|---|
| Push, Pull | C3 | `-` |
| All other movements | C0, C1, C2 | `-` |

Each workbook accepts a single patient, identified by name, date of birth and age.

## Merged CSV

Saved next to the workbook as `<workbook name>_merged.csv`. Separator `;`, decimal point `.`, UTF-8 with BOM.

The file has two tables separated by a blank line:

1. `Name; DOB; Age`
2. `Movement; Finger; Sensor Position; Phalange; Avg; Min; Max`

Statistics are computed over all samples in the workbook with the same movement, finger and sensor position, with two decimal places. Phalange: 1 = C0, 2 = C1, 3 = C2. For Push and Pull, it is `-` and refers to C3.
