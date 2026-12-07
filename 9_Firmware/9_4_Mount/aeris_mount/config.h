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
// STEP pulses per antenna revolution: 200 full steps x 8 microsteps, direct drive.
#define STEPS_PER_REV       1600

// ---- motion limits (antenna degrees) --------------------------------------
#define MAX_SPEED_DPS       720.0f    // absolute speed limit
#define ACCEL_DPS2          1440.0f   // acceleration limit
#define CATCHUP_DPS         120.0f    // max correction on top of the commanded speed
#define SLEW_DPS            180.0f    // max speed for point-to-point moves (hold, jog)
#define KP_PER_S            8.0f      // position-loop gain (1/s)
#define CONTROL_PERIOD_MS   10
// Phase updates at unchanged speed: apply this fraction per SET (filters WiFi
// delay jitter); larger jumps than PHASE_SNAP_DEG are applied at once.
#define PHASE_GAIN          0.25f
#define PHASE_SNAP_DEG      5.0f
