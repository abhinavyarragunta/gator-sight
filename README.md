# GatorSight
**Dance Dance Revolution Vision Therapy System**  
*CEN4907C – Computer Engineering Design | University of Florida*

---

## Overview
**GatorSight** is a dual-display gamified vision therapy application inspired by rhythm games like Dance Dance Revolution. It trains and monitors oculomotor functions—specifically **saccadic eye movements** and **smooth visual pursuits**—through dynamic visual stimuli, adaptive difficulty, and responsive input tracking.

The system uses a synchronized two-window architecture:
1. **Doctor Dashboard (`doctor_window`):** Provides clinical administration, session mode selection, real-time telemetry (score, streak, accuracy, level, 10-attempt sliding history, reaction latencies / timing errors), and hardware status.
2. **Patient Gameplay (`patient_window`):** Delivers distraction-free, high-contrast visual cues across a 6-column target layout, controlled via either a standard keyboard or a custom ESP32 capacitive touch finger pad.

---

## Setup & Installation

### Prerequisites
- Python 3.10+ (tested on Python 3.13)
- (Optional) ESP32 development board running the capacitive touch finger pad firmware

### 1. Font Installation (Important)
GatorSight uses the custom retro font **Pixelify Sans**. To ensure all UI labels, stats, and retro counters align properly:
1. Navigate to [`src/assets/fonts/`](file:///c:/Users/yarra/OneDrive/Documents/UF/Year4/2026_Fall/CEN4907C/gator-sight/src/assets/fonts/).
2. Open `PixelifySans-VariableFont_wght.ttf`.
3. Click **Install** in the OS font viewer.
*(If not installed, Pyglet falls back to system fonts, which may slightly alter label spacing).*

### 2. Environment Setup
1. Clone the repository and navigate to the project root:
   ```bash
   git clone https://github.com/abhinavyarragunta/gator-sight.git
   cd gator-sight
   ```
2. Create and activate a Python virtual environment:
   - **Windows (PowerShell):**
     ```powershell
     python -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   - **macOS / Linux:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```
3. Install required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### 3. Running the Application
Launch the dual-display program:
```bash
python main.py
```

### 4. Controls & Navigation
- **Doctor Window:**
  - `1`: Launch **Saccades** session (60-second exercise).
  - `2`: Launch **Pursuits** session (60-second exercise).
  - `I`: Cycle active input method: `Keyboard` $\to$ `Finger Pad (ESP32)` $\to$ `Both (Keyboard + Finger Pad)`.
  - `Esc`: Exit application cleanly.
- **Patient Window:**
  - `Up`, `Down`, `Left`, `Right` arrows (or matching capacitive pads on ESP32): React to stimulus targets.
  - `Esc`: Abort active session and return to Doctor Configuration home view.

---

## Project Architecture

GatorSight is architected into three primary software tiers connected to an external hardware tier:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        External Interface Tier                         │
│  ┌───────────────────────────────┐   ┌──────────────────────────────┐  │
│  │   Doctor Dashboard (UI)       │   │   Patient Gameplay (UI)      │  │
│  │   - Configuration & Status    │   │   - 6-column LaneBox targets │  │
│  │   - Live Telemetric Cards     │   │   - Faded preview / fade-in  │  │
│  │   - 10-attempt sliding queue  │   │   - Box flashes & callouts   │  │
│  │   - 1280x720 window           │   │   - 1280x720 window          │  │
│  └───────────────▲───────────────┘   └──────────────▲───────────────┘  │
└──────────────────┼──────────────────────────────────┼──────────────────┘
                   │                                  │
┌──────────────────┼──────────────────────────────────┼──────────────────┐
│                  │       Internal Processing Tier   │                  │
│  ┌───────────────┴───────────────┐   ┌──────────────┴───────────────┐  │
│  │   Doctor UI Controller        │   │   Game Engines               │  │
│  │   (src/ui/config_screen.py)   │   │   - src/engine/saccades.py   │  │
│  │   - Batch & group management  │   │   - src/engine/pursuits.py   │  │
│  │   - Cached label updates      │   │   - Adaptive speed & pacing  │  │
│  └───────────────▲───────────────┘   │   - Latency & timing math    │  │
│                  │                   └──────────────▲───────────────┘  │
│                  └───────────────┬──────────────────┘                  │
│                                  │                                     │
│                     ┌────────────┴────────────┐                        │
│                     │   GameState / Router    │                        │
│                     │   (main.py, displays.py)│                        │
│                     └──────▲───────────▲──────┘                        │
│                            │           │                               │
│  ┌─────────────────────────┴──┐     ┌──┴────────────────────────────┐  │
│  │   Persistent State Layer   │     │   Input Manager               │  │
│  │   (session_store.py)       │     │   (src/engine/input_manager.py│  │
│  │   - data/sessions.json     │     │   - Non-blocking UART poller  │  │
│  │   - data/sessions/*.json   │     │   - TOUCH_FLAG filtering      │  │
│  │   - Atomic writes/recovery │     │   - Synthetic key dispatch    │  │
│  └────────────────────────────┘     └───────────────▲───────────────┘  │
└─────────────────────────────────────────────────────┼──────────────────┘
                                                      │
┌─────────────────────────────────────────────────────┼──────────────────┐
│                          Hardware Tier              │                  │
│                     ┌───────────────────────────────┴───────────────┐  │
│                     │   ESP32 Capacitive Touch Finger Pad           │  │
│                     │   - 4-direction capacitive electrodes         │  │
│                     │   - UART Serial at 115200 baud                │  │
│                     └─────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────────────────────┘
```

### Module Descriptions
- **`main.py`:** Application entry point and central Pyglet event loop dispatcher. Routes render calls and keyboard inputs between `CONFIG`, `SACCADES`, and `PURSUITS`.
- **`src/ui/displays.py`:** Initializes the dual 1280x720 windows (`doctor_window`, `patient_window`) and global `GameState` tracking.
- **`src/ui/config_screen.py`:** Manages Doctor Dashboard views, including mode selection cards, ESP32 device polling status, calibration safety lock, live session telemetry cards, a 10-slot single-row sliding attempt queue, and session progress bar.
- **`src/engine/saccades.py`:** Saccadic training engine. Uses a 6-column outer-to-inner `LaneBox` layout with a vertical step-queue of faded upcoming arrows, runtime-whitened sprites (`whiten()`), green/red box flash feedback, `"NICE!"` callouts, and adaptive answer windows (`3.0s` down to `1.5s` across levels). Also exports shared UI components (`LaneBox`, column positions, styles, and arrow assets) used by Pursuits.
- **`src/engine/pursuits.py`:** Smooth pursuit training engine. Shares the 6-column `LaneBox` bottom targets and white arrow sprites. Arrows spawn above the top of the screen, fade in as they descend, and fall at level-scaled speeds (`260 px/s` up to `720 px/s`, increasing by `55 px/s` every 10 hits), measuring millisecond timing error within the `±56 px` hitbox window.
- **`src/engine/input_manager.py`:** Abstracted input handler. Discovers ESP32 dev boards by USB VID, polls incoming serial lines asynchronously (`115200 baud`), and translates capacitive touch events into synthetic Pyglet `on_key_press` events tagged with `TOUCH_FLAG`.
- **`src/engine/arrows.py`:** Asset loader for directional stimulus graphics (`up.png`, `down.png`, `left.png`, `right.png`).
- **`src/storage/session_store.py`:** Persistent state manager. Atomically saves session metrics and attempt logs to `data/sessions.json` and individual `data/sessions/<session_id>.json` archives, and reloads the most recent clinical record on Doctor Dashboard startup.

---

## Completed Work
- [x] **Dual Window Rendering Architecture:** Synchronized `1280x720` multi-window Pyglet environment with batch-optimized draw routines and cached label updates (`_set()`, `_set_color()`) for smooth 60 FPS performance.
- [x] **Saccades Training Engine:**
  - 6-column outer-to-inner `LaneBox` progression (`(0, 5)` $\to$ `(1, 4)` $\to$ `(2, 3)` by level).
  - Vertical step-queue previewing upcoming arrows with opacity falloff.
  - Adaptive answer window (`3.0s` $\to$ `1.5s`) with immediate advance on early response.
  - Reaction latency logging, `"NICE!"` callouts, and green/red box flash feedback.
- [x] **Pursuits Training Engine:**
  - Unified 6-column `LaneBox` target layout with top-down falling arrows and distance-based fade-in.
  - Adaptive speed scaling (`260 px/s` base, `+55 px/s` per 10 hits up to `720 px/s`).
  - Timing error calculation (`|arrow_y - HIT_Y| / speed`), `"NICE!"` callouts, and box flashes.
- [x] **Clinical Doctor Dashboard:**
  - Real-time telemetry: Score, streak, cumulative accuracy %, and level progression.
  - Live 10-slot single-row sliding attempt queue (newest enters on the right, slides left).
  - Session countdown timer with progress bar and post-session summary persistence.
- [x] **Persistent State Storage (JSON):**
  - Master session log (`data/sessions.json`) and timestamped individual session archives (`data/sessions/*.json`).
  - Automatic load on Doctor Dashboard startup via `load_last_session()`.
  - Atomic file writes (`tempfile.mkstemp` + `os.replace`) and corrupt-file backup recovery.
- [x] **Multi-Input Subsystem:**
  - Standard keyboard support and wired ESP32 capacitive touch integration via non-blocking `120 Hz` serial polling.
  - Input mode toggling (`Keyboard`, `Finger Pad`, `Both`) with `TOUCH_FLAG` event filtering to prevent cross-input spoofing.
  - Automatic capacitive sensor calibration detection (`is_calibrating()`) and session launch lock.

---

## Known Bugs & Current Limitations
*Documented in compliance with project rubric requirements.*

1. **Independent Window Closure Exception:**
   - *Description:* Closing one window directly using the operating system's title bar close button (`X`) can cause an unhandled exception or leave the other window / background serial poller orphaned.
   - *Workaround / Mitigation:* Exit the application cleanly using the `Esc` key on the Doctor Dashboard.
2. **Missing Font Spacing Variance:**
   - *Description:* If `Pixelify Sans` is not manually installed onto the host operating system, Pyglet falls back to the default system font. Because glyph bounding boxes differ, numerical text within stat cards can appear slightly misaligned.
   - *Workaround / Mitigation:* Install `PixelifySans-VariableFont_wght.ttf` from `src/assets/fonts/` prior to launch.
3. **Multi-Port Serial Collision:**
   - *Description:* `input_manager.py` scans known USB Vendor IDs (CP210x, CH340, FTDI, Espressif) and connects to the first matching device found. If multiple matching microcontrollers or serial adapters are connected to the PC, it may connect to the wrong port.
   - *Workaround / Mitigation:* Set the `SERIAL_PORT` variable manually in `src/engine/input_manager.py` (e.g., `SERIAL_PORT = "COM3"`) if multiple serial boards are attached.
4. **Single Patient Profile Context:**
   - *Description:* All session histories in `data/sessions.json` currently save under a unified global log; multi-patient profile selection, search, and historical trend comparison graphing are not yet implemented.
   - *Workaround / Mitigation:* Clinical session records are archived individually in `data/sessions/` with unique ISO timestamps and IDs for manual review.
5. **Column-Restricted Vertical Pursuits Pathing:**
   - *Description:* Pursuits mode targets currently fall vertically down 6 discrete columns rather than following continuous diagonal, circular, or sinusoidal trajectories.
   - *Workaround / Mitigation:* Multi-axial and curved pursuit pathing is planned for future iterations.
6. **Wired-Only ESP32 Interface:**
   - *Description:* `input_manager.py` currently supports wired USB UART serial communication only; wireless BLE fingerpad/floorpad communication is not yet integrated.
