## This file designed to run through MicroPython for Raspberry Pi Pico 2 W

import time
from machine import Pin
from neopixel import NeoPixel

N = 300       # LEDs on the strip
LEVEL = 40    # brightness, out of 255
TAIL = 4      # LEDs lit at once

np = NeoPixel(Pin(6), N)
colors = (("red", (LEVEL, 0, 0)),
          ("green", (0, LEVEL, 0)),
          ("blue", (0, 0, LEVEL)))

def clear():
    np.fill((0, 0, 0))
    np.write()

try:
    clear()
    for name, color in colors:
        print("First LED:", name)
        np[0] = color
        np.write()
        time.sleep(1)
    clear()
    for name, color in colors:
        print("Chase:", name)
        for i in range(N + TAIL):
            if i < N:
                np[i] = color
            if i >= TAIL:
                np[i - TAIL] = (0, 0, 0)
            np.write()
            time.sleep_ms(10)
    print("Done")
finally:
    clear()
