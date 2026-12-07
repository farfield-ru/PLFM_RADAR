// AERIS-10 antenna mount controller (ESP32 + STEP/DIR/ENABLE FOC stepper driver).
//
// Joins the console's WiFi network and follows the beam azimuth that the V8
// console commands over UDP. Protocol (one ASCII message per datagram, fields
// separated by single spaces, angles in antenna degrees, 0 = mount zero):
//
//   mount -> broadcast:CONSOLE_PORT every BEACON_PERIOD_MS
//     AER1 HELLO <name> <fw> <steps_per_rev>
//   console -> mount:CMD_PORT
//     AER1 SET <seq> <T|H> <angle> <speed> <motor>
//          T: track <angle> (valid at reception) moving at <speed> deg/s
//          H: decelerate and hold;  <motor> 1 = driver enabled, 0 = released
//     AER1 JOG <seq> <delta>   relative move while holding
//     AER1 ZERO <seq>          current position becomes angle 0
//     AER1 PING <seq>
//   mount -> sender, in reply to every command
//     AER1 TLM <seq> <pos> <speed> <target> <state> <motor> <rssi> <steps>
//          state: IDLE | TRACK | HOLD | LOST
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

// HOLD/LOST: absolute step target once stopped (jogs add to it)
bool holdValid = false;
int32_t holdTarget = 0;
int32_t issuedTarget = 0;   // last target handed to moveTo()

int lastDir = 0;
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
  stepper->setSpeedInMilliHz((uint32_t)(speed * 1000.0f));
  const int dir = sps > 0 ? 1 : -1;
  if (!stepper->isRunning() || stepper->isStopping() || dir != lastDir) {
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
    const float err = wrapHalfRev(trackTargetSteps(now) - (float)pos);
    if (trackSps == 0.0f && fabsf(err) < 0.5f) { driveSpeed(0.0f); return; }
    // linear near the target, capped by a braking curve and the catch-up limit
    const float brake = sqrtf(2.0f * 0.6f * ACCEL_DPS2 * STEPS_PER_DEG * fabsf(err));
    float corr = fminf(fminf(KP_PER_S * fabsf(err), brake), CATCHUP_DPS * STEPS_PER_DEG);
    float v = trackSps + (err < 0 ? -corr : corr);
    // while rotating, never reverse: slow down or pause and let the beam catch up
    if ((trackSps > 0 && v < 0) || (trackSps < 0 && v > 0)) v = 0.0f;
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

void reply(uint32_t seq) {
  const int32_t pos = stepper->getCurrentPosition();
  const float target = state == State::TRACK ? trackTargetSteps(millis())
                       : (holdValid ? (float)holdTarget : (float)pos);
  float tdeg = fmodf(target / STEPS_PER_DEG, 360.0f);
  if (tdeg < 0) tdeg += 360.0f;
  const float speed = stepper->getCurrentSpeedInMilliHz() / 1000.0f / STEPS_PER_DEG;
  char msg[160];
  const int n = snprintf(msg, sizeof msg, "AER1 TLM %lu %.3f %.2f %.3f %s %d %d %ld",
                         (unsigned long)seq, posDegrees(pos), speed, tdeg, stateName(state),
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

  if (strcmp(cmd, "SET") == 0) {
    const char *mode = strtok_r(nullptr, " ", &save);
    const char *ang = strtok_r(nullptr, " ", &save);
    const char *spd = strtok_r(nullptr, " ", &save);
    const char *mot = strtok_r(nullptr, " ", &save);
    if (!mode || !ang || !spd || !mot) return;
    lastSetMs = now;
    setMotor(atoi(mot) != 0);
    if (mode[0] == 'T' && motorOn) {
      float steps = strtof(ang, nullptr) * STEPS_PER_DEG;
      const float sps = strtof(spd, nullptr) * STEPS_PER_DEG;
      if (state == State::TRACK && fabsf(sps - trackSps) < 0.5f) {
        // same speed: filter small phase corrections (WiFi delay jitter)
        const float cur = trackTargetSteps(now);
        const float diff = wrapHalfRev(steps - cur);
        if (fabsf(diff) < PHASE_SNAP_DEG * STEPS_PER_DEG) steps = cur + PHASE_GAIN * diff;
      }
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
