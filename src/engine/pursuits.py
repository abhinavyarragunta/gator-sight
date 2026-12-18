import math
import pyglet
from pyglet.window import key
import random
from src.ui.displays import GameState, doctor_window, patient_window
from src.ui.fonts import DISPLAY_FONT, UI_FONT
from src.ui import config_screen
from src.engine import input_manager
from src.storage import session_store
# Pursuits shares the look of the saccades file (colors, gradient style, boxes, white arrows)
from src.engine.saccades import (NAVY, PURPLE, CARD_FILL, BORDER, MAGENTA, BOX_FILL, WHITE, MUTED,
                                 GOOD, BAD, BOX_ACTIVE_FILL, NUM_COLUMNS, COLUMN_X, ARROW_IMAGES,
                                 LaneBox, STYLE_IDLE, STYLE_ACTIVE, STYLE_PENDING, style_for_flash,
                                 CALLOUT_TIME, CALLOUT_FADE, FLASH_TIME)

# ---------- Layout ----------
patient_window.switch_to()
hud_batch = pyglet.graphics.Batch()
bg_group = pyglet.graphics.Group(order=0)

STRIPS = 72
strip_height = 720 / STRIPS
background = []
for i in range(STRIPS):
    from_top = 1 - (i + 0.5) / STRIPS
    blend = max(0.0, (from_top - 0.30) / 0.70)      # top 30% stays navy, then fades to purple
    color = tuple(int(a + (b - a) * blend) for a, b in zip(NAVY, PURPLE))
    background.append(pyglet.shapes.Rectangle(0, int(i * strip_height), 1280, math.ceil(strip_height) + 1,
                                              color=color, batch=hud_batch, group=bg_group))

# Six hit boxes along the bottom (same boxes the saccades screen used to have)
BOX_W, BOX_H = 130, 112
BOX_BOTTOM = 28
BOX_RADIUS = 16
BOX_BORDER = 3
HIT_Y = BOX_BOTTOM + BOX_H / 2
ARROW_SCALE = 0.66

box_batch = pyglet.graphics.Batch()
boxes = [LaneBox(cx, BOX_BOTTOM, BOX_W, BOX_H, BOX_RADIUS, BOX_BORDER, box_batch) for cx in COLUMN_X]

arrow_sprite = pyglet.sprite.Sprite(ARROW_IMAGES[key.UP])
arrow_sprite.scale = ARROW_SCALE
ARROW_HALF = ARROW_IMAGES[key.UP].height * ARROW_SCALE / 2

# ---------- Difficulty ----------
LEVEL_EVERY_HITS = 10       # +1 level every 10 hits
START_SPEED = 350           # pixels / second the arrow falls on level 1
SPEED_STEP = 110             # each level adds this much speed
MAX_SPEED = 1500
HIT_WINDOW = 56             # arrow centre within this many px of the box centre counts as on time
SPAWN_Y = 720 + ARROW_HALF  # starts just above the top of the window, then glides in
FADE_IN_DIST = 320          # arrow is faded far away and becomes solid as it nears the boxes
OPACITY_FAR = 110

CALLOUT_X, CALLOUT_Y = 640, 400
FEEDBACK_SIZE = 15

# ---------- Labels ----------
timer_label = pyglet.text.Label('1:00', font_name=DISPLAY_FONT, font_size=32, weight="bold", x=1232, y=674,
                                anchor_x='right', anchor_y='top', color=WHITE)
hint_label = pyglet.text.Label('Press Esc to end the session', font_name=UI_FONT, font_size=11, weight="bold",
                               x=1232, y=614, anchor_x='right', anchor_y='top', color=MUTED)
callout_label = pyglet.text.Label('NICE!', font_name=DISPLAY_FONT, font_size=20, weight="bold", x=CALLOUT_X,
                                  y=CALLOUT_Y, anchor_x='center', anchor_y='center', color=WHITE)
# long text the doctor dashboard reads (starts with HIT / MISS); not drawn on the patient screen
feedback_label = pyglet.text.Label('', font_name=UI_FONT, font_size=FEEDBACK_SIZE, weight="bold", x=640, y=34,
                                   anchor_x='center', anchor_y='center')

# ---------- Game state ----------
score = 0
streak = 0
total_attempts = 0
total_hits = 0
time_remaining = 60.0
arrow_attempted = False
timing_errors = []
attempt_log = []
callout_timer = 0.0
flashes = {}                # column -> [color, seconds left]

VALID_DIRECTIONS = [key.UP, key.DOWN, key.LEFT, key.RIGHT]
current_direction = key.UP
current_col = 0
arrow_y = SPAWN_Y


def current_level():
    return 1 + total_hits // LEVEL_EVERY_HITS

def current_speed():
    return min(MAX_SPEED, START_SPEED + SPEED_STEP * (current_level() - 1))

def get_average_timing_error():
    return sum(timing_errors) / len(timing_errors) if timing_errors else 0.0

def set_timer_text():
    seconds = max(0, int(math.ceil(time_remaining)))
    timer_label.text = f"{seconds // 60}:{seconds % 60:02d}"

def set_feedback(text, good):
    feedback_label.text = text
    feedback_label.color = GOOD if good else BAD

def show_callout(text, color):
    global callout_timer
    patient_window.switch_to()
    callout_label.text = text
    callout_label.color = color
    callout_timer = CALLOUT_TIME

def flash_box(column, color):
    flashes[column] = [color, FLASH_TIME]

def in_hit_window():
    return abs(arrow_y - HIT_Y) < HIT_WINDOW

def refresh_boxes():
    # soft halo on the column the arrow is falling toward, bright once it is inside the box
    styles = [STYLE_IDLE] * NUM_COLUMNS
    styles[current_col] = STYLE_ACTIVE if (in_hit_window() and not arrow_attempted) else STYLE_PENDING
    for col, (color, _) in flashes.items():
        styles[col] = style_for_flash(color)
    for box, style in zip(boxes, styles):
        box.set_style(*style)

def spawn_arrow():
    # one arrow at a time, any of the six columns
    global arrow_y, current_direction, current_col, arrow_attempted
    arrow_y = SPAWN_Y
    current_col = random.randrange(NUM_COLUMNS)
    current_direction = random.choice(VALID_DIRECTIONS)
    arrow_attempted = False
    patient_window.switch_to()
    arrow_sprite.image = ARROW_IMAGES[current_direction]
    arrow_sprite.x = COLUMN_X[current_col]
    arrow_sprite.y = arrow_y

def register_miss(text):
    global total_attempts, streak, arrow_attempted
    arrow_attempted = True
    total_attempts += 1
    streak = 0
    attempt_log.append(False)
    flash_box(current_col, BAD)
    set_feedback(text, False)
    show_callout("MISS", BAD)

def update_labels():
    patient_window.switch_to()

def start_game():
    global score, total_attempts, total_hits, streak, time_remaining, timing_errors, attempt_log, callout_timer
    pyglet.clock.unschedule(update)

    score = 0
    total_attempts = 0
    total_hits = 0
    streak = 0
    time_remaining = 60.0
    timing_errors = []
    attempt_log = []
    callout_timer = 0.0
    flashes.clear()
    spawn_arrow()

    patient_window.switch_to()
    callout_label.text = ""
    set_feedback("", True)
    set_timer_text()
    refresh_boxes()

    pyglet.clock.schedule_interval(update, 1/60.0)

def stop_game():
    pyglet.clock.unschedule(update)

    doctor_window.switch_to()
    accuracy = int((total_hits / total_attempts) * 100) if total_attempts > 0 else 0
    timing_text = f", Avg Timing Error {int(get_average_timing_error() * 1000)} ms" if timing_errors else ""
    summary = f"Targets {total_hits}/{total_attempts} ({accuracy}%){timing_text}"

    if total_attempts > 0:
        session_store.save_session({
            "mode": "PURSUITS",
            "input_mode": input_manager.mode,
            "duration_seconds": round(60.0 - max(0.0, time_remaining), 1),
            "score": score,
            "streak": streak,
            "level": current_level(),
            "total_attempts": total_attempts,
            "total_hits": total_hits,
            "accuracy_percent": accuracy,
            "avg_metric_label": "Avg Timing Error",
            "avg_metric_value_ms": int(get_average_timing_error() * 1000) if timing_errors else None,
            "summary_text": summary,
            "attempt_log": attempt_log,
        })
    config_screen.load_last_session()

def update(dt):
    global arrow_y, time_remaining, callout_timer

    time_remaining -= dt
    if time_remaining <= 0:
        GameState.current_mode = "CONFIG"
        stop_game()
        return

    patient_window.switch_to()
    arrow_y -= current_speed() * dt        # smooth glide down

    # it slid past the box without an answer
    if not arrow_attempted and arrow_y < HIT_Y - HIT_WINDOW:
        register_miss("MISS! No input detected!")

    # gone off the bottom: the next one starts right away
    if arrow_y < -ARROW_HALF:
        spawn_arrow()

    for col in list(flashes):
        flashes[col][1] -= dt
        if flashes[col][1] <= 0:
            del flashes[col]
    if callout_timer > 0:
        callout_timer -= dt
        alpha = 255 if callout_timer > CALLOUT_FADE else int(255 * max(0.0, callout_timer) / CALLOUT_FADE)
        callout_label.color = (*callout_label.color[:3], alpha)

    arrow_sprite.y = arrow_y
    refresh_boxes()
    set_timer_text()

def draw_doctor():
    config_screen.draw_live_doctor(
        mode_name="Pursuits",
        score=score,
        streak=streak,
        total_hits=total_hits,
        total_attempts=total_attempts,
        level=current_level(),
        time_remaining=time_remaining,
        last_event=feedback_label.text,
        attempt_log=attempt_log,
        avg_label="Avg Timing Error",
        avg_text=f"{int(get_average_timing_error() * 1000)} ms" if timing_errors else "--",
    )

def draw_patient():
    hud_batch.draw()
    box_batch.draw()

    if -ARROW_HALF < arrow_y < SPAWN_Y:
        # faded while far away, solid as it reaches the box
        t = max(0.0, min(1.0, (arrow_y - HIT_Y) / FADE_IN_DIST))
        arrow_sprite.opacity = int(255 - (255 - OPACITY_FAR) * t)
        arrow_sprite.draw()

    timer_label.draw()
    hint_label.draw()
    if callout_timer > 0:
        callout_label.draw()

def handle_patient_input(symbol):
    global score, total_attempts, total_hits, streak, arrow_attempted
    patient_window.switch_to()

    if symbol == key.ESCAPE:
        GameState.current_mode = "CONFIG"
        stop_game()
        return

    if symbol in VALID_DIRECTIONS and not arrow_attempted:
        arrow_attempted = True
        total_attempts += 1

        timing_correct = in_hit_window()
        direction_correct = (symbol == current_direction)

        if timing_correct and direction_correct:
            level_before = current_level()
            streak += 1
            total_hits += 1
            timing_errors.append(abs(arrow_y - HIT_Y) / current_speed())
            attempt_log.append(True)

            points_earned = 100 + (25 * (streak // 5))
            score += points_earned

            set_feedback(f"HIT! Perfect {key.symbol_string(symbol)}! (+{points_earned})", True)
            flash_box(current_col, GOOD)
            show_callout("NICE!", GOOD)
            if current_level() > level_before:
                show_callout(f"LEVEL {current_level()}!", (*MAGENTA, 255))
            spawn_arrow()
        else:
            streak = 0
            attempt_log.append(False)
            if not timing_correct:
                set_feedback("MISS! Bad timing!", False)
            else:
                set_feedback(f"MISS! Wrong direction. Expected: {key.symbol_string(current_direction)}", False)
            flash_box(current_col, BAD)
            show_callout("MISS", BAD)

        refresh_boxes()
