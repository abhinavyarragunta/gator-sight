/*
 * GatorSight - ESP32 Capacitive Touch Finger Pad Firmware
 *
 * Reconstructed to match the serial protocol expected by src/engine/input_manager.py:
 *   - Baud rate: 115200
 *   - Startup:   ~1.5 s baseline calibration (do not touch pads), then prints "Ready."
 *   - Events:    Prints "<Direction>:1" on touch and "<Direction>:0" on release
 *                where <Direction> is one of: Left, Right, Up, Down
 *
 * Note: Update PIN_RIGHT and PIN_DOWN below to match the physical GPIO pins
 *       wired on your ESP32 board (Left=12 and Up=2 match input_manager.py notes).
 */

// ---- Pin Mapping (ESP32 Capacitive Touch GPIOs) -----------------------------
const int PIN_LEFT  = 12;  // T5 (matches note in input_manager.py)
const int PIN_UP    = 2;   // T2 (matches note in input_manager.py)
const int PIN_RIGHT = 27;  // T6 (TODO: verify against your board)
const int PIN_DOWN  = 14;  // T7 (TODO: verify against your board)

// ---- Calibration & Touch Tuning ---------------------------------------------
const unsigned long BAUD_RATE        = 115200;
const int           CAL_SAMPLES      = 30;     // 30 * 50 ms = 1.5 s calibration
const int           CAL_DELAY_MS     = 50;
const float         PRESS_RATIO      = 0.72f;  // Touch triggers below 72% of baseline
const float         RELEASE_RATIO    = 0.82f;  // Hysteresis release above 82% of baseline
const unsigned long DEBOUNCE_MS      = 25;
const int           LOOP_DELAY_MS    = 5;

struct Pad {
  const char* name;
  int pin;
  int baseline;
  bool pressed;
  unsigned long lastChangeMs;
};

Pad pads[] = {
  {"Left",  PIN_LEFT,  0, false, 0},
  {"Right", PIN_RIGHT, 0, false, 0},
  {"Up",    PIN_UP,    0, false, 0},
  {"Down",  PIN_DOWN,  0, false, 0},
};
const int NUM_PADS = sizeof(pads) / sizeof(pads[0]);

void calibratePads() {
  Serial.println("Calibrating...");

  long sums[NUM_PADS] = {0};
  for (int s = 0; s < CAL_SAMPLES; s++) {
    for (int i = 0; i < NUM_PADS; i++) {
      sums[i] += touchRead(pads[i].pin);
    }
    delay(CAL_DELAY_MS);
  }

  for (int i = 0; i < NUM_PADS; i++) {
    pads[i].baseline = (int)(sums[i] / CAL_SAMPLES);
    pads[i].pressed = false;
    pads[i].lastChangeMs = millis();
  }

  // Matches input_manager.py's handshake line to clear "calibrating" status
  Serial.println("Ready.");
}

void setup() {
  Serial.begin(BAUD_RATE);
  delay(100);
  calibratePads();
}

void loop() {
  unsigned long now = millis();

  for (int i = 0; i < NUM_PADS; i++) {
    if (now - pads[i].lastChangeMs < DEBOUNCE_MS) {
      continue;
    }

    int reading = touchRead(pads[i].pin);
    int pressThresh   = (int)(pads[i].baseline * PRESS_RATIO);
    int releaseThresh = (int)(pads[i].baseline * RELEASE_RATIO);

    if (!pads[i].pressed && reading < pressThresh) {
      pads[i].pressed = true;
      pads[i].lastChangeMs = now;
      Serial.print(pads[i].name);
      Serial.println(":1");
    } else if (pads[i].pressed && reading > releaseThresh) {
      pads[i].pressed = false;
      pads[i].lastChangeMs = now;
      Serial.print(pads[i].name);
      Serial.println(":0");
    }
  }

  delay(LOOP_DELAY_MS);
}
