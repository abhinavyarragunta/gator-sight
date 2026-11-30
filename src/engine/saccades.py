import pyglet
from pyglet.window import key
import random
import math
from src.ui.displays import GameState, doctor_window, patient_window
from src.ui import config_screen
from src.engine.arrows import load_arrow_images
from src.engine import input_manager
from src.storage import session_store


# ---------- Aesthetics ---------- NOTEEE 10/28: make sure to add install font on READ.ME
FONT = "Pixelify Sans"          # install this font on the PC; can be found under "/src/assets/fonts/Pixelify Sans.ttf" and click install!
NAVY = (0, 0, 52)
PURPLE = (118, 10, 122)
CARD_FILL = (6, 6, 60)
BORDER = (91, 111, 181)
MAGENTA = (255, 43, 214)
BOX_FILL = (40, 40, 100)
WHITE = (255, 255, 255, 255)
MUTED = (201, 207, 252, 255)
GOOD = (124, 255, 178, 255)
BAD = (255, 107, 138, 255)

BOX_ACTIVE_FILL = (72, 14, 112)         # lane/box you should answer RIGHT NOW (brighter purple)
BOX_PENDING_BORDER = (178, 82, 206)     # lane/box the NEXT arrow is heading to (softer magenta)

# difficulty settings
LEVEL_EVERY_HITS = 10   # +1 level every 10 hits
START_STEP = 3.0        # seconds the patient has to answer on level 1 (friendly, no rush)
MIN_STEP = 1.5          # shortest answer window it ever gets
STEP_DECAY = 0.5        # each level shaves this much off the answer window
LEAD_IN = 1.0           # answering early starts the next arrow right away, the window is only a time limit
COLUMN_CYCLE = [(0,5), (1,4), (2,3), (1,4)]   # outer pair -> inner pair as level goes up


# ---------- Layout ----------
patient_window.switch_to()
hud_batch = pyglet.graphics.Batch()
bg_group = pyglet.graphics.Group(order=0)

# creating the bg gradient
STRIPS = 72
strip_height = 720 / STRIPS
background = []
for i in range(STRIPS):
    from_top = 1 - (i + 0.5) / STRIPS
    blend = max(0.0, (from_top - 0.30) / 0.70)      # top 30% stays navy, then fades to purple
    color = tuple(int(a + (b - a) * blend) for a, b in zip(NAVY, PURPLE))
    background.append(pyglet.shapes.Rectangle(0, int(i * strip_height), 1280, math.ceil(strip_height) + 1,
                                              color=color, batch=hud_batch, group=bg_group))

NUM_COLUMNS = 6
COLUMN_PITCH = 163
COLUMN_X = [640 + (i - (NUM_COLUMNS - 1) / 2) * COLUMN_PITCH for i in range(NUM_COLUMNS)]
LANE_W = 130
LANE_BOTTOM = 40
LANE_TOP = 580                    # stays clear of the timer / hint text in the top right corner
LANE_RADIUS = 14
LANE_BORDER = 3
GLOW = 9                          # how far the highlight halo spreads around a lane
ARROW_SCALE = 0.66
SQUARE_W, SQUARE_H = 130, 112     # the highlighted square inside a lane (same size as the pursuits boxes)
SQUARE_RADIUS = 16
SQUARE_BORDER = 3
SQUARE_MARGIN = 14                # keeps the square from touching the lane edge

CALLOUT_X, CALLOUT_Y = 640, 620   # "NICE!" sits up top, since the lanes fill the middle
CALLOUT_TIME = 0.8
CALLOUT_FADE = 0.35
FLASH_TIME = 0.28                 # how long a square flashes green / red after an answer


# ---------- Labels ----------
timer_label = pyglet.text.Label('1:00', font_name=FONT, font_size=32, x=1232, y=674,
                                anchor_x='right', anchor_y='top', color=WHITE)
hint_label = pyglet.text.Label('Press Esc to end the session', font_size=11, weight="bold", x=1232, y=614,
                               anchor_x='right', anchor_y='top', color=MUTED)
# short patient-facing word ("NICE!"). feedback_label below is kept ONLY as the
# long text the doctor dashboard reads (it starts with HIT / MISS), it is not drawn on the patient screen.
callout_label = pyglet.text.Label('NICE!', font_name=FONT, font_size=20, x=CALLOUT_X, y=CALLOUT_Y,
                                  anchor_x='center', anchor_y='center', color=WHITE)
feedback_label = pyglet.text.Label('', font_size=15, weight="bold", x=640, y=34, anchor_x='center', anchor_y='center')
reaction_times = []

# ---------- Game state ----------
score = 0
streak = 0
total_attempts = 0
total_hits = 0
time_remaining = 60.0
attempt_log = []

VALID_DIRECTIONS = [key.UP, key.DOWN, key.LEFT, key.RIGHT]

current = None            # the arrow in play right now (dict, see make_stimulus) or None
upcoming = None           # the next one, already decided so its lane can be hinted
last_side = "right"       # side of the most recently planned arrow, so the next one flips
next_step_in = LEAD_IN    # countdown to the next arrow
callout_timer = 0.0
flash = None              # [column, square_y, color, seconds left] for the square that just got answered


def whiten(image):
    # arrow PNGs are solid yellow, set RGB to 255 so they are white
    data = image.get_image_data()
    raw = bytearray(data.get_data('RGBA', data.width * 4))
    raw[0::4] = b'\xff' * (len(raw) // 4)
    raw[1::4] = b'\xff' * (len(raw) // 4)
    raw[2::4] = b'\xff' * (len(raw) // 4)
    white = pyglet.image.ImageData(data.width, data.height, 'RGBA', bytes(raw), pitch=data.width * 4)
    white.anchor_x, white.anchor_y = image.anchor_x, image.anchor_y
    return white


patient_window.switch_to()
ARROW_IMAGES = {k: whiten(v) for k, v in load_arrow_images().items()}

glow_group = pyglet.graphics.Group(order=0)
border_group = pyglet.graphics.Group(order=1)
fill_group = pyglet.graphics.Group(order=2)
lane_batch = pyglet.graphics.Batch()


class LaneBox:
    # A rounded box with a halo, border and fill. Saccades uses tall ones (lanes), pursuits uses short ones.
    def __init__(self, cx, bottom, width, height, radius, border_w, batch):
        x = cx - width / 2
        self.glow = pyglet.shapes.RoundedRectangle(x - GLOW, bottom - GLOW, width + 2 * GLOW, height + 2 * GLOW,
                                                   radius + GLOW, color=(*MAGENTA, 0),
                                                   batch=batch, group=glow_group)
        self.border = pyglet.shapes.RoundedRectangle(x, bottom, width, height, radius, color=BORDER,
                                                     batch=batch, group=border_group)
        self.fill = pyglet.shapes.RoundedRectangle(x + border_w, bottom + border_w, width - 2 * border_w,
                                                   height - 2 * border_w, radius - border_w,
                                                   color=CARD_FILL, batch=batch, group=fill_group)
        self._style = None
        self.width, self.border_w = width, border_w

    def place(self, cx, bottom):
        # move the whole box (used for the squares that jump around inside the saccades lanes)
        x = cx - self.width / 2
        self.glow.position = (x - GLOW, bottom - GLOW)
        self.border.position = (x, bottom)
        self.fill.position = (x + self.border_w, bottom + self.border_w)

    def draw(self):
        self.glow.draw()
        self.border.draw()
        self.fill.draw()

    def set_style(self, border, fill, glow):
        # only touch when something actually changed
        style = (border, fill, glow)
        if style != self._style:
            self.border.color = border
            self.fill.color = fill
            self.glow.color = glow
            self._style = style


# The 3 looks a lane/box can have
STYLE_IDLE = (BORDER, CARD_FILL, (*MAGENTA, 0))
STYLE_ACTIVE = (MAGENTA, BOX_ACTIVE_FILL, (*MAGENTA, 110))        # answer this one now
STYLE_PENDING = (BOX_PENDING_BORDER, CARD_FILL, (*MAGENTA, 35))   # the next arrow is heading here


def style_for_flash(color):
    return (color[:3], BOX_ACTIVE_FILL if color == GOOD else (90, 14, 60), (*color[:3], 130))


# the six tall lanes are just the dark background tracks, they never change
lanes = [LaneBox(cx, LANE_BOTTOM, LANE_W, LANE_TOP - LANE_BOTTOM, LANE_RADIUS, LANE_BORDER, lane_batch)
         for cx in COLUMN_X]

# two movable squares: where the arrow is now (the only one shown at a time) and the answered-feedback flash
active_square = LaneBox(0, 0, SQUARE_W, SQUARE_H, SQUARE_RADIUS, SQUARE_BORDER, None)
flash_square = LaneBox(0, 0, SQUARE_W, SQUARE_H, SQUARE_RADIUS, SQUARE_BORDER, None)
active_square.set_style(*STYLE_ACTIVE)

arrow_sprite = pyglet.sprite.Sprite(ARROW_IMAGES[key.UP])
arrow_sprite.scale = ARROW_SCALE
ARROW_HALF = ARROW_IMAGES[key.UP].height * ARROW_SCALE / 2
SQUARE_Y_MIN = LANE_BOTTOM + SQUARE_MARGIN + SQUARE_H / 2     # centre of the square, lowest / highest
SQUARE_Y_MAX = LANE_TOP - SQUARE_MARGIN - SQUARE_H / 2


# Difficulty helpers: level, columns, step time
def current_level():
    return 1 + total_hits // LEVEL_EVERY_HITS

def columns_for_level(level):
    return COLUMN_CYCLE[(level-1) % len(COLUMN_CYCLE)]   # outer pair -> inner pair as level goes up

def step_for_level(level):
    return max(MIN_STEP, START_STEP - STEP_DECAY * (level - 1))


def get_average_reaction():
    return sum(reaction_times) / len(reaction_times) if reaction_times else 0.0

def set_timer_text():
    seconds = max(0, int(math.ceil(time_remaining)))
    timer_label.text = f"{seconds // 60}:{seconds % 60:02d}"

def set_feedback(text, good):
    feedback_label.text = text
    feedback_label.color = GOOD if good else BAD

# Words for performance feedback
def show_callout(text, color):
    global callout_timer
    patient_window.switch_to()
    callout_label.text = text
    callout_label.color = color
    callout_timer = CALLOUT_TIME

def flash_square_at(arrow, color):
    global flash
    flash = [arrow["col"], arrow["y"], color, FLASH_TIME]


# ---------- arrow planning, flashing and scoring ----------
def make_stimulus():
    # Decide the next arrow: alternate left / right of the current column pair (pair moves inward
    # as the level goes up), random direction, random height somewhere inside the lane.
    global last_side
    last_side = "left" if last_side == "right" else "right"
    left_col, right_col = columns_for_level(current_level())
    return {
        "side": last_side,
        "col": left_col if last_side == "left" else right_col,
        "dir": random.choice(VALID_DIRECTIONS),
        "y": random.uniform(SQUARE_Y_MIN, SQUARE_Y_MAX),
        "since": 0.0,       # seconds since it appeared (reaction time)
    }

def register_miss(arrow, text):
    global total_attempts, streak
    total_attempts += 1
    streak = 0
    attempt_log.append(False)
    flash_square_at(arrow, BAD)
    set_feedback(text, False)
    show_callout("MISS", BAD)

def advance_step():
    # Bring in the next arrow immediately (called when the current one is answered or runs out of time)
    global current, upcoming, next_step_in
    current = upcoming
    upcoming = make_stimulus()
    # the answer window for this arrow depends on the level
    next_step_in = step_for_level(current_level())

def position_squares():
    if current:
        active_square.place(COLUMN_X[current["col"]], current["y"] - SQUARE_H / 2)
    if flash:
        flash_square.set_style(*style_for_flash(flash[2]))
        flash_square.place(COLUMN_X[flash[0]], flash[1] - SQUARE_H / 2)

def start_game():
    global score, total_attempts, total_hits, streak, time_remaining, reaction_times, attempt_log
    global next_step_in, callout_timer, last_side, current, upcoming, flash

    # Safeguard against stacked clock callbacks
    pyglet.clock.unschedule(update)
    patient_window.switch_to()

    score = 0
    total_attempts = 0
    total_hits = 0
    streak = 0
    time_remaining = 60.0
    reaction_times = []
    attempt_log = []

    flash = None
    last_side = random.choice(["left", "right"])
    current = None
    upcoming = make_stimulus()     # decided in advance but never shown, only one square at a time
    next_step_in = LEAD_IN
    callout_timer = 0.0

    callout_label.text = ""
    set_feedback("", True)
    set_timer_text()
    position_squares()

    pyglet.clock.schedule_interval(update, 1/60.0)

def stop_game():
    pyglet.clock.unschedule(update)

    doctor_window.switch_to()
    accuracy = int((total_hits / total_attempts) * 100) if total_attempts > 0 else 0
    if reaction_times:
        reaction_text = f", Avg Reaction {int(get_average_reaction() * 1000)} ms"
    else:
        reaction_text = ""
    summary = f"Targets {total_hits}/{total_attempts} ({accuracy}%){reaction_text}"

    if total_attempts > 0:
        session_store.save_session({
            "mode": "SACCADES",
            "input_mode": input_manager.mode,
            "duration_seconds": round(60.0 - max(0.0, time_remaining), 1),
            "score": score,
            "streak": streak,
            "level": current_level(),
            "total_attempts": total_attempts,
            "total_hits": total_hits,
            "accuracy_percent": accuracy,
            "avg_metric_label": "Avg Reaction",
            "avg_metric_value_ms": int(get_average_reaction() * 1000) if reaction_times else None,
            "summary_text": summary,
            "attempt_log": attempt_log,
        })
    config_screen.load_last_session()

def update(dt):
    global time_remaining, next_step_in, callout_timer, flash

    time_remaining -= dt
    if time_remaining <= 0:
        GameState.current_mode = "CONFIG"
        stop_game()
        return

    patient_window.switch_to()

    # reaction clock for the arrow that's live
    if current:
        current["since"] += dt

    next_step_in -= dt
    if next_step_in <= 0:
        # out of time: counts as a miss (nothing to miss during the opening lead-in)
        if current:
            register_miss(current, "MISS! No input detected!")
        advance_step()

    # the answered-square flash and the callout fade out on their own
    if flash:
        flash[3] -= dt
        if flash[3] <= 0:
            flash = None
    if callout_timer > 0:
        callout_timer -= dt
        alpha = 255 if callout_timer > CALLOUT_FADE else int(255 * max(0.0, callout_timer) / CALLOUT_FADE)
        callout_label.color = (*callout_label.color[:3], alpha)

    position_squares()
    set_timer_text()

def draw_doctor():
   # draws live dashboard for doctor window
   config_screen.draw_live_doctor(
        mode_name="Saccades",
        score=score,
        streak=streak,
        total_hits=total_hits,
        total_attempts=total_attempts,
        level=current_level(),
        time_remaining=time_remaining,
        last_event=feedback_label.text,
        attempt_log=attempt_log,
        avg_label="Avg Reaction",
        avg_text=f"{int(get_average_reaction() * 1000)} ms" if reaction_times else "--",
    )

def draw_patient():
    hud_batch.draw()                       # gradient background
    lane_batch.draw()                      # the six lanes

    if flash:
        flash_square.draw()                # green / red feedback where the last arrow was
    if current:
        active_square.draw()
        arrow_sprite.image = ARROW_IMAGES[current["dir"]]
        arrow_sprite.x = COLUMN_X[current["col"]]
        arrow_sprite.y = current["y"]
        arrow_sprite.draw()

    timer_label.draw()
    hint_label.draw()
    if callout_timer > 0:
        callout_label.draw()

def handle_patient_input(symbol):
    global score, total_attempts, total_hits, streak, current, last_side, upcoming
    patient_window.switch_to()

    if symbol == key.ESCAPE:
        GameState.current_mode = "CONFIG"
        stop_game()
        return

    # Only process input while an arrow is live
    a = current
    if symbol in VALID_DIRECTIONS and a:
        level_before = current_level()
        total_attempts += 1

        if symbol == a["dir"]:
            streak += 1
            total_hits += 1
            reaction_times.append(a["since"])
            attempt_log.append(True)
            points_earned = 100 + (25 * (streak // 5))
            score += points_earned

            feedback_label.text = (f"HIT! {key.symbol_string(symbol)} in {int(a['since'] * 1000)} ms "
                                   f"(+{points_earned})")
            flash_square_at(a, GOOD)
            show_callout("NICE!", WHITE)
            if current_level() > level_before:
                show_callout(f"LEVEL {current_level()}!", (*MAGENTA, 255))
                # the pair moved inward, so re-plan the next arrow to match
                last_side = a["side"]
                upcoming = make_stimulus()
        else:
            streak = 0
            attempt_log.append(False)
            feedback_label.text = f"MISS! Wrong direction. Expected: {key.symbol_string(a['dir'])}"
            flash_square_at(a, BAD)
            show_callout("MISS", BAD)

        advance_step()        # answered: the next arrow appears instantly
        position_squares()