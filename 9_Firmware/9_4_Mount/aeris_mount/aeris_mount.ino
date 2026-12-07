// AERIS-10 antenna mount controller (ESP32 + STEP/DIR/ENABLE FOC stepper driver).
//
// Joins the console's WiFi network and follows the beam azimuth that the V8
// console commands over UDP. Protocol (one ASCII message per datagram, fields
// separated by single spaces, angles in antenna degrees, 0 = mount zero):
//
//   mount -> broadcast:CONSOLE_PORT every BEACON_PERIOD_MS
//     AER1 HELLO <name> <fw> <steps_per_rev>
//   console -> mount:CMD_PORT
//     AER1 SET <seq> <T|H> <angle> <speed> <motor> <time_ms>
//          T: track <angle>, valid at console time <time_ms>, moving at <speed> deg/s
//          H: decelerate and hold;  <motor> 1 = driver enabled, 0 = released
//          <time_ms> (console clock, wraps at 2^32) lets the mount extrapolate
//          late packets correctly; without it the angle is taken as valid on arrival
//     AER1 JOG <seq> <delta>   relative move while holding
//     AER1 ZERO <seq>          current position becomes angle 0
//     AER1 PING <seq>
//   mount -> sender, in reply to every command
//     AER1 TLM <seq> <pos> <speed> <target> <state> <motor> <rssi> <steps>
//          state: IDLE | TRACK | HOLD | LOST, or BUSY to a console that is not in
//          control (the mount follows one console at a time; another one takes
//          over after the active one has been silent for LINK_TIMEOUT_MS)
//
// Safety: if SETs stop arriving while tracking, the mount decelerates to a stop
// after LINK_TIMEOUT_MS and holds (state LOST) until the console resumes.
//
// Requires the FastAccelStepper library (Arduino Library Manager).

#include <WiFi.h>
#include <WiFiUdp.h>
#include <FastAccelStepper.h>
#include <math.h>

#include "config.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#error "Copy secrets.h.example to secrets.h and set WIFI_SSID / WIFI_PASS"
#endif

namespace {

constexpr float STEPS_PER_DEG = STEPS_PER_REV / 360.0f;
constexpr float MIN_SPEED_SPS = 1.0f;   // below this the motor is stopped

enum class State : uint8_t { IDLE, TRACK, HOLD, LOST };
const char *stateName(State s) {
  switch (s) {
    case State::TRACK: return "TRACK";
    case State::HOLD: return "HOLD";
    case State::LOST: return "LOST";
    default: return "IDLE";
  }
}

FastAccelStepperEngine engine;
FastAccelStepper *stepper = nullptr;
WiFiUDP udp;

State state = State::IDLE;
bool motorOn = false;

// TRACK: target angle (steps, modulo one revolution) at trackT0, moving at trackSps
float trackSteps = 0.0f;
float trackSps = 0.0f;
uint32_t trackT0 = 0;
uint32_t lastSetMs = 0;

// Console clock -> local clock: local = console + clockOffset, estimated as the
// smallest delay seen (the fastest packets), allowed to creep up for clock drift.
// Integer ms: the offset is ~1e9 ms, far beyond float precision.
bool clockValid = false;
int32_t clockOffset = 0;    // ms
uint16_t creepCount = 0;
uint32_t lastTxMs = 0;      // console time of the newest SET applied

// The console in control (SET/JOG/ZERO from others are refused while it is active)
IPAddress ownerIp;
uint16_t ownerPort = 0;
uint32_t ownerSeenMs = 0;
bool haveOwner = false;

// HOLD/LOST: absolute step target once stopped (jogs add to it)
bool holdValid = false;
int32_t holdTarget = 0;
int32_t issuedTarget = 0;   // last target handed to moveTo()

int lastDir = 0;
float lastSpeed = 0.0f;   // last speed handed to the stepper (steps/s)
uint32_t lastControlMs = 0;
uint32_t lastBeaconMs = 0;
uint32_t lastLogMs = 0;

float wrapHalfRev(float steps) {   // -> [-REV/2, REV/2)
  float r = fmodf(steps + STEPS_PER_REV / 2.0f, (float)STEPS_PER_REV);
  if (r < 0) r += STEPS_PER_REV;
  return r - STEPS_PER_REV / 2.0f;
}

float posDegrees(int32_t steps) {
  int32_t m = steps % STEPS_PER_REV;
  if (m < 0) m += STEPS_PER_REV;
  return m / STEPS_PER_DEG;
}

// Age (ms) of a SET stamped txMs at console time; updates the clock-offset estimate.
float packetAgeMs(uint32_t txMs, uint32_t now) {
  const int32_t sample = (int32_t)(now - txMs);   // = offset + network delay
  if (clockValid) {
    if (++creepCount >= CLOCK_CREEP_SETS) {        // allow for clock drift: +1 ms
      creepCount = 0;
      ++clockOffset;
    }
    const int32_t age = sample - clockOffset;
    if (age > 2000 || age < -500) clockValid = false;   // console restarted
  }
  if (!clockValid || sample < clockOffset) { clockOffset = sample; clockValid = true; }
  return (float)(sample - clockOffset);
}

float trackTargetSteps(uint32_t now) {
  return trackSteps + trackSps * (int32_t)(now - trackT0) / 1000.0f;
}

void setState(State s) {
  if (s == state) return;
  Serial.printf("[mount] %s -> %s\n", stateName(state), stateName(s));
  state = s;
}

void setMotor(bool on) {
  if (on == motorOn) return;
  motorOn = on;
  if (on) {
    stepper->enableOutputs();
  } else {
    stepper->forceStop();
    stepper->disableOutputs();
    holdValid = false;
  }
  Serial.printf("[mount] motor %s\n", on ? "enabled" : "released");
}

// Run at signed speed (steps/s), ramped by the stepper's acceleration limit.
void driveSpeed(float sps) {
  float speed = fabsf(sps);
  if (speed < MIN_SPEED_SPS) {
    if (stepper->isRunning() && !stepper->isStopping()) stepper->stopMove();
    lastDir = 0;
    return;
  }
  const float vmax = MAX_SPEED_DPS * STEPS_PER_DEG;
  if (speed > vmax) speed = vmax;
  const int dir = sps > 0 ? 1 : -1;
  const bool restart = !stepper->isRunning() || stepper->isStopping() || dir != lastDir;
  // re-plan only on a real change: constant re-planning disturbs the pulse train
  if (!restart && fabsf(speed - lastSpeed) < fmaxf(0.005f * speed, 0.5f)) return;
  stepper->setSpeedInMilliHz((uint32_t)(speed * 1000.0f));
  lastSpeed = speed;
  if (restart) {
    if (dir > 0) stepper->runForward(); else stepper->runBackward();
    lastDir = dir;
  } else {
    stepper->applySpeedAcceleration();
  }
}

// Point-to-point move with the stepper's own trapezoidal profile.
void moveToHoldTarget() {
  stepper->setSpeedInMilliHz((uint32_t)(SLEW_DPS * STEPS_PER_DEG * 1000.0f));
  stepper->moveTo(holdTarget);
  issuedTarget = holdTarget;
  lastDir = 0;
}

void control(uint32_t now) {
  if (!motorOn) return;
  const int32_t pos = stepper->getCurrentPosition();
  if (state == State::TRACK && now - lastSetMs > LINK_TIMEOUT_MS) {
    Serial.println("[mount] link timeout: stopping");
    setState(State::LOST);
    holdValid = false;
  }
  if (state == State::TRACK) {
    float err = wrapHalfRev(trackTargetSteps(now) - (float)pos);
    if (trackSps == 0.0f && fabsf(err) < 0.5f) { driveSpeed(0.0f); return; }
    const float vmax = MAX_SPEED_DPS * STEPS_PER_DEG;
    const float catchup = fminf(CATCHUP_DPS * STEPS_PER_DEG, fmaxf(vmax - fabsf(trackSps), 0.0f));
    if (trackSps != 0.0f && fabsf(err) > 0.5f) {
      // rotating: reach the beam by speeding up or by letting it lap us (slowing down),
      // whichever is quicker; never by reversing
      const float slowdown = (1.0f - MIN_TRACK_FRACTION) * fabsf(trackSps);
      const float ahead = trackSps > 0 ? -err : err;          // >0: mount ahead of beam
      const float fwd = ahead > 0 ? STEPS_PER_REV - ahead : -ahead;   // distance to catch up
      const float back = STEPS_PER_REV - fwd;                         // distance to be lapped
      const bool lap = catchup <= 0.0f || back / slowdown < fwd / catchup;
      const float e = lap ? -back : fwd;                      // in the direction of rotation
      err = trackSps > 0 ? e : -e;
    }
    // linear near the target, capped by a braking curve and the catch-up limit
    const float brake = sqrtf(2.0f * 0.5f * ACCEL_DPS2 * STEPS_PER_DEG * fabsf(err));
    const float corr = fminf(fminf(KP_PER_S * fabsf(err), brake),
                             err * trackSps < 0.0f ? fabsf(trackSps) : fmaxf(catchup, 1.0f));
    float v = trackSps + (err < 0 ? -corr : corr);
    if (trackSps != 0.0f) {   // while rotating, never stop or reverse
      const float vmin = MIN_TRACK_FRACTION * fabsf(trackSps);
      if (trackSps > 0 && v < vmin) v = vmin;
      if (trackSps < 0 && v > -vmin) v = -vmin;
    }
    driveSpeed(v);
    return;
  }
  // HOLD / LOST / IDLE: stop first, then hold or move to a jogged target
  if (!holdValid) {
    driveSpeed(0.0f);
    if (!stepper->isRunning()) { holdTarget = pos; issuedTarget = pos; holdValid = true; }
    return;
  }
  if (!stepper->isRunning()) {
    if (pos != holdTarget) moveToHoldTarget();
    return;
  }
  if (issuedTarget != holdTarget) {   // new jog while moving
    const int dirNow = stepper->getCurrentSpeedInMilliHz() >= 0 ? 1 : -1;
    const int dirNew = holdTarget >= pos ? 1 : -1;
    if (dirNow == dirNew) moveToHoldTarget(); else stepper->stopMove();   // reverse after stop
  }
}

void reply(uint32_t seq, bool busy = false) {
  const int32_t pos = stepper->getCurrentPosition();
  const float target = state == State::TRACK ? trackTargetSteps(millis())
                       : (holdValid ? (float)holdTarget : (float)pos);
  float tdeg = fmodf(target / STEPS_PER_DEG, 360.0f);
  if (tdeg < 0) tdeg += 360.0f;
  const float speed = stepper->getCurrentSpeedInMilliHz() / 1000.0f / STEPS_PER_DEG;
  char msg[160];
  const int n = snprintf(msg, sizeof msg, "AER1 TLM %lu %.3f %.2f %.3f %s %d %d %ld",
                         (unsigned long)seq, posDegrees(pos), speed, tdeg,
                         busy ? "BUSY" : stateName(state),
                         motorOn ? 1 : 0, (int)WiFi.RSSI(), (long)pos);
  udp.beginPacket(udp.remoteIP(), udp.remotePort());
  udp.write((const uint8_t *)msg, n);
  udp.endPacket();
}

void handle(char *msg) {
  char *save = nullptr;
  const char *magic = strtok_r(msg, " ", &save);
  const char *cmd = strtok_r(nullptr, " ", &save);
  const char *seqs = strtok_r(nullptr, " ", &save);
  if (!magic || !cmd || !seqs || strcmp(magic, "AER1") != 0) return;
  const uint32_t seq = strtoul(seqs, nullptr, 10);
  const uint32_t now = millis();

  if (strcmp(cmd, "PING") != 0) {   // commands: one console in control at a time
    const IPAddress ip = udp.remoteIP();
    const uint16_t port = udp.remotePort();
    const bool isOwner = haveOwner && ip == ownerIp && port == ownerPort;
    if (!isOwner) {
      if (haveOwner && now - ownerSeenMs <= LINK_TIMEOUT_MS) {
        reply(seq, true);
        return;
      }
      ownerIp = ip;
      ownerPort = port;
      haveOwner = true;
      clockValid = false;           // new console, new clock
      Serial.printf("[mount] controlled by %s:%u\n", ip.toString().c_str(), port);
    }
    ownerSeenMs = now;
  }

  if (strcmp(cmd, "SET") == 0) {
    const char *mode = strtok_r(nullptr, " ", &save);
    const char *ang = strtok_r(nullptr, " ", &save);
    const char *spd = strtok_r(nullptr, " ", &save);
    const char *mot = strtok_r(nullptr, " ", &save);
    const char *txs = strtok_r(nullptr, " ", &save);
    if (!mode || !ang || !spd || !mot) return;
    float ageMs = 0.0f;
    if (txs) {
      const uint32_t tx = strtoul(txs, nullptr, 10);
      const int32_t newer = (int32_t)(tx - lastTxMs);
      if (clockValid && newer <= 0 && newer > -1000) {   // late duplicate / reordered
        reply(seq);
        return;
      }
      lastTxMs = tx;
      ageMs = packetAgeMs(tx, now);
    }
    lastSetMs = now;
    setMotor(atoi(mot) != 0);
    if (mode[0] == 'T' && motorOn) {
      const float sps = strtof(spd, nullptr) * STEPS_PER_DEG;
      // where the beam is now, however late the packet arrived
      const float steps = strtof(ang, nullptr) * STEPS_PER_DEG + sps * ageMs / 1000.0f;
      trackSteps = fmodf(steps, (float)STEPS_PER_REV);   // keep float precision
      trackSps = sps;
      trackT0 = now;
      setState(State::TRACK);
    } else if (state != State::HOLD) {
      setState(State::HOLD);
      holdValid = false;
    }
  } else if (strcmp(cmd, "JOG") == 0) {
    const char *d = strtok_r(nullptr, " ", &save);
    if (d && motorOn && state != State::TRACK) {
      if (!holdValid) { holdTarget = stepper->getCurrentPosition(); holdValid = true; }
      holdTarget += (int32_t)lroundf(strtof(d, nullptr) * STEPS_PER_DEG);
      setState(State::HOLD);
    }
  } else if (strcmp(cmd, "ZERO") == 0) {
    if (!stepper->isRunning()) {   // only reliable at standstill
      const int32_t pos = stepper->getCurrentPosition();
      holdTarget -= pos;
      issuedTarget -= pos;
      stepper->setCurrentPosition(0);
      Serial.println("[mount] zeroed");
    }
  } else if (strcmp(cmd, "PING") != 0) {
    return;
  }
  reply(seq);
}

void pollUdp() {
  char buf[128];
  for (int i = 0; i < 8; ++i) {   // drain a few queued datagrams per pass
    const int size = udp.parsePacket();
    if (size <= 0) return;
    const int n = udp.read(buf, sizeof buf - 1);
    if (n <= 0) continue;
    buf[n] = '\0';
    handle(buf);
  }
}

void beacon(uint32_t now) {
  if (WiFi.status() != WL_CONNECTED || now - lastBeaconMs < BEACON_PERIOD_MS) return;
  lastBeaconMs = now;
  char msg[96];
  const int n = snprintf(msg, sizeof msg, "AER1 HELLO %s %s %d", MOUNT_NAME, FW_VERSION,
                         STEPS_PER_REV);
  udp.beginPacket(IPAddress(255, 255, 255, 255), CONSOLE_PORT);
  udp.write((const uint8_t *)msg, n);
  udp.endPacket();
}

void onWiFi(WiFiEvent_t event, WiFiEventInfo_t) {
  if (event == ARDUINO_EVENT_WIFI_STA_GOT_IP) {
    Serial.printf("[wifi] connected to %s, IP %s, RSSI %d dBm\n", WIFI_SSID,
                  WiFi.localIP().toString().c_str(), (int)WiFi.RSSI());
  } else if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) {
    Serial.println("[wifi] disconnected, retrying");
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  Serial.printf("\n[mount] AERIS-10 mount %s, %d steps/rev, STEP %d DIR %d EN %d\n", FW_VERSION,
                STEPS_PER_REV, PIN_STEP, PIN_DIR, PIN_ENABLE);

  engine.init();
  stepper = engine.stepperConnectToPin(PIN_STEP);
  if (!stepper) {
    Serial.println("[mount] FATAL: no stepper channel for STEP pin");
    while (true) delay(1000);
  }
  stepper->setDirectionPin(PIN_DIR, DIR_HIGH_IS_CW, DIR_SETUP_US);
  stepper->setEnablePin(PIN_ENABLE, ENABLE_ACTIVE_LOW);
  stepper->setAutoEnable(false);
  stepper->disableOutputs();   // released until the console asks for the motor
  stepper->setAcceleration((int32_t)(ACCEL_DPS2 * STEPS_PER_DEG));

  WiFi.onEvent(onWiFi);
  WiFi.mode(WIFI_STA);
  WiFi.setHostname(MOUNT_NAME);
  WiFi.setSleep(false);        // modem sleep adds 100+ ms of latency
  WiFi.setAutoReconnect(true);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  udp.begin(CMD_PORT);
}

void loop() {
  const uint32_t now = millis();
  pollUdp();
  if (now - lastControlMs >= CONTROL_PERIOD_MS) {
    lastControlMs = now;
    control(now);
  }
  beacon(now);
  if (now - lastLogMs >= 5000) {
    lastLogMs = now;
    Serial.printf("[mount] %s motor=%d pos=%.2f deg wifi=%s\n", stateName(state), motorOn ? 1 : 0,
                  posDegrees(stepper->getCurrentPosition()),
                  WiFi.status() == WL_CONNECTED ? WiFi.localIP().toString().c_str() : "down");
  }
  delay(1);
}
