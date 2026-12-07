# AERIS-10 antenna mount (ESP32)

Firmware for the mechanical rotator: a NEMA 17 stepper behind a closed-loop (FOC)
STEP/DIR/ENABLE driver, controlled by an ESP32 on WiFi. The V8 console
(`9_3_GUI/GUI_V8_Quick.py`) streams its beam azimuth to the mount, so the antenna
turns the way the PPI shows.

## Wiring

| ESP32 (DevKit label) | Driver | Notes |
|---|---|---|
| GPIO 13 (`D13`) | DIR | |
| GPIO 14 (`D14`) | STEP | 7.5–8 µs pulses; DIR changes ≥ 50 µs before the next step |
| GPIO 15 (`D15`) | ENABLE | active LOW by default (`ENABLE_ACTIVE_LOW`) |
| GND | GND | common ground |

GPIO 15 is pulled high at reset, so an active-LOW driver stays disabled while the
ESP32 boots (GPIO 14 briefly toggles during boot). If your driver enables on HIGH,
set `ENABLE_ACTIVE_LOW false`, and expect the motor to be powered during boot.

A logic analyzer can be connected in parallel for testing (channels on DIR, STEP,
ENABLE and a common GND).

## Configuration

`aeris_mount/config.h`: pins, `STEPS_PER_REV` (3200 = 200 full steps × 16
microsteps, direct drive; it must match the driver's microstep setting, multiplied
by the gear ratio if geared), `DIR_HIGH_IS_CW` (flip if the antenna turns the wrong
way), speed/acceleration limits and loop gains.

Keep `MAX_SPEED_DPS` and `ACCEL_DPS2` within what the motor can actually do with
the antenna on it (defaults: 400 °/s, 360 °/s²). A closed-loop (FOC) driver that
cannot follow the pulses accumulates position error and races to make it up once
the pulses stop, which looks like the antenna "taking off" after a stop.

WiFi credentials: copy `aeris_mount/secrets.h.example` to `aeris_mount/secrets.h`
(git-ignored) and set `WIFI_SSID` / `WIFI_PASS`. The console must be on the same
network; no IP configuration is needed.

## Building and flashing

Arduino IDE: install the **esp32** board package (Espressif) and the
**FastAccelStepper** library, open `aeris_mount/aeris_mount.ino`, select
*ESP32 Dev Module*, upload.

arduino-cli:

```bash
arduino-cli lib install FastAccelStepper
arduino-cli compile -b esp32:esp32:esp32 aeris_mount
arduino-cli upload  -b esp32:esp32:esp32 -p /dev/ttyUSB0 aeris_mount
```

If uploads fail midway ("Packet content transfer stopped"), lower the upload
speed: *Tools → Upload Speed → 115200*, or
`--board-options UploadSpeed=115200` with arduino-cli. Some CP2102 boards and
long USB cables are unreliable at the default 921600.

Tested with esp32 core 4.0.0 and FastAccelStepper 2.0.2. The serial console
(115200 baud) prints the IP address and a status line every 5 s.

## Using it from the console

Settings → **Antenna mount**: switch on *Follow the beam*. The mount is found
automatically (or type its IP address).

On Windows, the first launch brings up a Windows Defender Firewall prompt for
Python. Allow it on private networks, and make sure the WiFi network is set to
*Private* (Settings → Network & internet → Wi-Fi → the network → Network profile
type). Otherwise the firewall drops the mount's discovery beacons and the panel
stays on "searching". Typing the mount's IP address still works in that case,
because the firewall lets replies to the console's own packets through.

| Console | Mount |
|---|---|
| START | follows the beam: one turn per rotation period in ROTATE, points at the site heading in FIXED (AUTO = ROTATE in SIM, FIXED otherwise) |
| rotation period, AUTO/FIXED/ROTATE | changes the motion live; while rotating the mount never stops or reverses: it catches up by speeding up, or slows to a quarter of the beam speed and lets the beam come round, whichever is quicker |
| STOP | decelerates and holds position |
| Motor power off | driver released (antenna turns freely) |
| jog ±1°/±10°, ZERO (radar stopped) | align the antenna with the site heading, then set that position as the mount zero |
| console closed / WiFi lost | the mount stops by itself within ~1 s and holds |

The PPI shows the antenna's measured position (amber pointer) next to the beam, and
the status bar shows the tracking error.

## Protocol (UDP, one ASCII message per datagram)

The mount listens on port 47100; the console listens on 47101. Angles are antenna
degrees from the mount zero; beam azimuth = site heading + angle.

| From | Message | Meaning |
|---|---|---|
| mount → broadcast, every 1 s | `AER1 HELLO <name> <fw> <steps_per_rev>` | discovery |
| console → mount, 20 Hz | `AER1 SET <seq> T <angle> <speed> <motor> <time_ms>` | track: the beam was at `<angle>` at console time `<time_ms>`, moving at `<speed>` °/s |
| | `AER1 SET <seq> H 0 0 <motor> <time_ms>` | decelerate and hold |
| console → mount | `AER1 JOG <seq> <delta>` / `AER1 ZERO <seq>` / `AER1 PING <seq>` | relative move while holding / set zero at standstill / ping |
| mount → sender, per command | `AER1 TLM <seq> <angle> <speed> <target> <state> <motor> <rssi> <steps>` | telemetry; `state` is IDLE, TRACK, HOLD or LOST, or BUSY to a console that is not in control |

WiFi sometimes holds packets back and delivers them in bursts. The timestamp lets
the mount work out how late each SET is and extrapolate it to the present: it
estimates the console-to-mount clock offset from the fastest packets (creeping
slowly to follow clock drift) and drops out-of-order packets. `<time_ms>` is the
console's monotonic clock in ms, wrapping at 2³²; without it, a SET is taken as
valid on arrival.

The mount follows one console at a time: SET/JOG/ZERO from another console get a
`BUSY` reply until the active console has been silent for 1 s. Without SETs for 1 s
while tracking, the mount brakes to a stop (`LOST`).
