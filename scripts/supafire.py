"""Green flames for a top hat: Pico 2 W (MicroPython) + coiled WS2812B strip.

Try it without saving:      mpremote run main.py
Run whenever powered up:    mpremote cp main.py :main.py
"""
import array
import math
import random
import time

import micropython
import rp2
from machine import Pin

# --- Settings ---------------------------------------------------------------

# "usb"     - strip powered from the Pico's VBUS pin, for bench testing.
# "battery" - strip powered directly by the power bank. NEVER use this while
#             the strip is powered through a computer's USB port.
POWER = "usb"

#            (max total mA, brightness 0-255)
PROFILES = {
    "usb": (450, 40),
    "battery": (1500, 80),
}

DATA_PIN = 6            # GP6, physical pin 9
NUM_LEDS = 300
PIXELS_PER_TURN = 37.0  # Measure on your hat; fractions such as 36.5 are fine
INPUT_AT_TOP = True     # False if the strip's input end is down at the brim

FPS = 30
COOLING = 15            # Higher = shorter flames. Try 11 to 22
SHOW_STATS = True       # Print frame rate and estimated current

# Deliberately pessimistic current estimates, in mA.
IDLE_MA_PER_LED = 1.0   # Drawn by each LED even when dark
CHANNEL_MA = 20         # One color of one LED at full
PICO_MA = 40

# Heat -> (red, green, blue): dark tips, green body, pale lime at the base.
COLORS = (
    (0, (0, 0, 0)),
    (50, (0, 10, 0)),
    (120, (0, 90, 4)),
    (190, (8, 200, 8)),
    (255, (90, 255, 25)),
)

# --- Strip output -----------------------------------------------------------


@rp2.asm_pio(
    sideset_init=rp2.PIO.OUT_LOW,
    out_shiftdir=rp2.PIO.SHIFT_LEFT,
    autopull=True,
    pull_thresh=24,
)
def ws2812():
    # 10 cycles per bit at 8 MHz = 800 kbit/s
    wrap_target()
    label("bitloop")
    out(x, 1).side(0)[2]
    jmp(not_x, "do_zero").side(1)[1]
    jmp("bitloop").side(1)[4]
    label("do_zero")
    nop().side(0)[4]
    wrap()


# --- Flame simulation -------------------------------------------------------

# Heat lives on a grid wrapped around the hat. It has two rows per turn of the
# strip, so flames move smoothly. Row 0 is at the brim.
COLS = round(PIXELS_PER_TURN)
TURNS = NUM_LEDS / PIXELS_PER_TURN
ROWS = math.ceil(TURNS * 2) + 1
FUEL_STEPS = 8          # Fuel pattern positions per column
FUEL_LEN = COLS * FUEL_STEPS
COOL_LEN = 1021


def build_palette():
    """Return packed GRB colors and each color's R+G+B total, by heat."""
    grb = array.array("I", [0] * 256)
    load = array.array("H", [0] * 256)
    for (h0, c0), (h1, c1) in zip(COLORS, COLORS[1:]):
        for h in range(h0, h1 + 1):
            f = (h - h0) / (h1 - h0)
            r, g, b = [int(p + (q - p) * f) for p, q in zip(c0, c1)]
            grb[h] = g << 16 | r << 8 | b
            load[h] = r + g + b
    return grb, load


def build_led_map():
    """Return the grid cell nearest to each LED along the coil."""
    cells = array.array("H", [0] * NUM_LEDS)
    for i in range(NUM_LEDS):
        turn = i / PIXELS_PER_TURN
        col = int((turn % 1) * COLS + 0.5) % COLS
        height = TURNS - turn if INPUT_AT_TOP else turn
        cells[i] = min(ROWS - 1, int(height * 2)) * COLS + col
    return cells


def build_fuel(waves):
    """Return a smooth, seamless 0-255 pattern running around the brim."""
    parts = [(n, random.random() * 2 * math.pi) for n in waves]
    raw = [
        sum(math.sin(2 * math.pi * n * i / FUEL_LEN + p) for n, p in parts)
        for i in range(FUEL_LEN)
    ]
    lo, hi = min(raw), max(raw)
    return bytearray(int(255 * (v - lo) / (hi - lo)) for v in raw)


@micropython.native
def feed(heat, fuel_a, fuel_b, pos_a, pos_b, noise, n):
    """Light the bottom row. Two patterns drift past each other, so tongues
    of flame swell, wander and die down."""
    cols = COLS
    steps = FUEL_STEPS
    size = FUEL_LEN
    for c in range(cols):
        k = c * steps
        v = fuel_a[(k + pos_a) % size] + fuel_b[(k + pos_b) % size] - 70
        if v < 75:
            v = 75      # Keep embers glowing between the tongues
        v += noise[n + c]
        heat[c] = 255 if v > 255 else v


@micropython.native
def rise(heat, noise, n, sway):
    """Move heat up one row, blurring sideways and cooling at random."""
    cols = COLS
    noise_len = COOL_LEN
    for row in range(ROWS - 1, 0, -1):
        dst = row * cols
        src = dst - cols
        shift = sway if row & 1 else 0
        for c in range(cols):
            m = c + shift
            if m >= cols:
                m -= cols
            elif m < 0:
                m += cols
            left = m - 1 if m else cols - 1
            right = m + 1 if m < cols - 1 else 0
            v = (heat[src + left] + 6 * heat[src + m] + heat[src + right]) >> 3
            v -= noise[n]
            n += 1
            if n >= noise_len:
                n = 0
            heat[dst + c] = v if v > 0 else 0


@micropython.native
def render(heat, cells, grb, load, out, brightness, budget):
    """Fill `out` with colors, dimming the whole frame if its LEDs would draw
    more than `budget` mA. Returns the estimated mA drawn by lit LEDs."""
    total = 0
    for cell in cells:
        total += load[heat[cell]]
    scale = brightness
    if total * scale * CHANNEL_MA > budget * 65025:
        scale = budget * 65025 // (total * CHANNEL_MA)
    i = 0
    for cell in cells:
        p = grb[heat[cell]]
        out[i] = (
            ((p >> 16) * scale // 255) << 16
            | ((p >> 8 & 255) * scale // 255) << 8
            | (p & 255) * scale // 255
        )
        i += 1
    return total * scale * CHANNEL_MA // 65025


def main():
    Pin('LED').on()
    max_ma, brightness = PROFILES[POWER]
    fixed_ma = PICO_MA + int(NUM_LEDS * IDLE_MA_PER_LED)
    budget = max_ma - fixed_ma
    if budget <= 0:
        raise ValueError("Current limit is too low for this many LEDs")

    sm = rp2.StateMachine(0, ws2812, freq=8_000_000, sideset_base=Pin(DATA_PIN))
    sm.active(1)
    out = array.array("I", [0] * NUM_LEDS)
    sm.put(out, 8)      # Start dark

    grb, load = build_palette()
    cells = build_led_map()
    fuel_a = build_fuel((3, 5, 7))
    fuel_b = build_fuel((2, 4, 9))
    noise = bytearray(random.randint(0, 2 * COOLING) for _ in range(COOL_LEN))
    heat = bytearray(COLS * ROWS)

    frame_ms = 1000 // FPS
    pos_a = pos_b = sway = frames = peak = 0
    next_frame = stats_at = time.ticks_ms()
    try:
        while True:
            pos_a = (pos_a + 3) % FUEL_LEN
            pos_b = (pos_b - 2) % FUEL_LEN
            if random.random() < 0.1:
                sway = random.randint(-1, 1)
            rise(heat, noise, random.randrange(COOL_LEN), sway)
            feed(heat, fuel_a, fuel_b, pos_a, pos_b, noise,
                 random.randrange(COOL_LEN - COLS))
            ma = render(heat, cells, grb, load, out, brightness, budget)

            next_frame = time.ticks_add(next_frame, frame_ms)
            wait = time.ticks_diff(next_frame, time.ticks_ms())
            if wait > 0:
                time.sleep_ms(wait)
            else:
                next_frame = time.ticks_ms()    # Running late: don't catch up
            sm.put(out, 8)

            if SHOW_STATS:
                frames += 1
                peak = max(peak, ma)
                elapsed = time.ticks_diff(time.ticks_ms(), stats_at)
                if elapsed >= 5000:
                    print("%.1f fps, peak about %d mA (limit %d)"
                          % (frames * 1000 / elapsed, fixed_ma + peak, max_ma))
                    frames = peak = 0
                    stats_at = time.ticks_ms()
    finally:
        # Go dark on Ctrl-C or an error.
        time.sleep_ms(2)
        sm.put(array.array("I", [0] * NUM_LEDS), 8)
        time.sleep_ms(2)
        sm.active(0)


main()
