// AERIS-10 antenna mount: hardware and motion configuration.
#pragma once

// ---- identity / network --------------------------------------------------
#define MOUNT_NAME        "aeris-mount"
#define FW_VERSION        "1.0"
#define CMD_PORT          47100   // mount listens here (commands from the console)
#define CONSOLE_PORT      47101   // console listens here (HELLO beacons, telemetry)
#define BEACON_PERIOD_MS  1000
#define LINK_TIMEOUT_MS   1000    // no SET for this long while tracking -> stop (state LOST)

// ---- pins (STEP/DIR/ENABLE to the FOC driver) ----------------------------
#define PIN_DIR     13
#define PIN_STEP    14
#define PIN_ENABLE  15

// Driver ENABLE polarity: true if the driver is enabled while ENABLE is LOW.
#define ENABLE_ACTIVE_LOW   true
// true: DIR HIGH turns the antenna clockwise seen from above (azimuth increasing).
// Flip if the antenna turns the wrong way.
#define DIR_HIGH_IS_CW      true
// Delay between a DIR change and the next STEP (driver setup time).
#define DIR_SETUP_US        50

// ---- mechanics ------------------------------------------------------------
// STEP pulses per antenna revolution: 200 full steps x 16 microsteps, direct drive
// (match the driver's microstep setting; multiply by the gear ratio if geared).
#define STEPS_PER_REV       3200

// ---- motion limits (antenna degrees) --------------------------------------
// Keep these within what motor + antenna can follow: a closed-loop driver that
// falls behind the pulses races to catch up once they stop.
#define MAX_SPEED_DPS       400.0f    // absolute speed limit
#define ACCEL_DPS2          360.0f    // acceleration limit
#define CATCHUP_DPS         60.0f     // max correction on top of the commanded speed
#define SLEW_DPS            90.0f     // max speed for point-to-point moves (hold, jog)
#define KP_PER_S            3.0f      // position-loop gain (1/s); keep KP*CATCHUP < ACCEL/2
// While rotating, the mount never reverses or stops: when ahead of the beam it
// slows to this fraction of the beam speed (or goes round, if that is quicker).
#define MIN_TRACK_FRACTION  0.25f
#define CONTROL_PERIOD_MS   10
// The console/ESP32 clock-offset estimate creeps up 1 ms every this many SETs
// (0.4 ms/s at 20 Hz) to follow clock drift; the fastest packets pull it back.
#define CLOCK_CREEP_SETS    50
