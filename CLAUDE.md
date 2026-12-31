# SupaHatTrick

A wearable top hat with a coiled WS2812B LED strip, driven by a Pico 2 W running
MicroPython. It currently displays green flames.

It is adapted from Adafruit's
[Guggenhat](https://learn.adafruit.com/guggenhat-bluetooth-le-wearable-neopixel-marquee-scrolling-led-hat-display?view=all).
That guide is useful for building the sleeve and coiling the strip. Its
electronics and Arduino code do not apply here.

Work on this project happens on several machines. This file is how they share
context: when a hardware fact, measurement or decision changes, update it in
the same commit.

## Safety rules

- **Never set `POWER = "battery"` while the strip is powered from the Pico's
  `VBUS` pin.** That profile can draw far more than a basic USB port supplies.
  Keep `"usb"` as the committed default.
- **Never light all 300 LEDs brightly.** Full white is about 18 A by estimate.
  Any new effect needs a current limit like the one in `render()`.
- The current limiter works from estimates, not measurements. Don't raise its
  limits or lower its per-LED figures without a multimeter reading.
- Before connecting the Pico to a computer, unplug the power bank, unless there
  is a Schottky diode between the 5V supply and `VSYS`.
- Change wiring only with the power off. Connect ground first.

## Hardware

| Part | Details |
|---|---|
| Board | Pico 2 W-compatible clone: RP2350, 520 KB RAM, 4 MB flash, Wi-Fi and BLE, pre-soldered headers |
| Strip | BTF-Lighting WS2812B, 5 m, 300 LEDs at 60/m, 10 mm wide, 5V, IP30 (**not waterproof**), GRB color order |
| Level shifter | SN74AHCT125N (14-pin DIP), 3.3V to 5V for the data line |
| Power | Voltaic V25: 6,700 mAh / 24 Wh, 8.0 x 8.2 x 2.4 cm, 230 g |

Use the V25's **USB-A** ports (5V/2A each, 3A combined). They are "Always On",
so they don't shut off at low current. The USB-C PD port does not support that.
Double-tap the V25's button to turn output off, and tap once to turn it on.

A generic "MH" level converter is also on hand. It is probably too slow for
WS2812B data, so don't use it in the hat.

### Bench wiring (tested and working)

| Pico | Strip |
|---|---|
| `GND` (pin 38) | `GND` |
| GP6 (pin 9), through 330 Ω | `DIN` |
| `VBUS` (pin 40) | `+5V` |

This drives the strip with 3.3V data, which works on the bench but is marginal
at 5V. If the strip is dark although the script runs, check for loose
breadboard connections first. That was the cause last time.

### Hat wiring (planned, not yet built)

- V25 USB-A lead, ideally with an inline 2-3 A fuse, to 5V and ground.
- 5V and ground go to **both ends** of the strip, to the Pico (`VSYS`, pin 39,
  and `GND`) and to the level shifter. All grounds are joined.
- 470-1000 µF capacitor, 10V or higher, across 5V and ground at the strip's
  input end.
- Solder everything. Breadboard and clip connections work loose in a hat.

| 74AHCT125 pin | Connect to |
|---|---|
| 14 | 5V |
| 7, 1 | Ground |
| 2 | GP6 |
| 3 | Strip `DIN`, through 330 Ω |
| 4, 5, 9, 10, 12, 13 | Ground (unused inputs) |

Put a 0.1 µF ceramic capacitor between pins 14 and 7, close to the chip.

## Code

- `scripts/strip_test.py`: lights the first LED, then chases red, green and blue
  along the strip, four LEDs at a time. Run it after any wiring change.
- `scripts/supafire.py`: the flame display. Settings are at the top of the file.

Both are standalone MicroPython files with no dependencies beyond the firmware.
They import `machine`, `rp2` and `neopixel`, so they won't run under desktop
Python.

`supafire.py` simulates heat on a grid wrapped around the hat, with row 0 at the
brim and two grid rows per turn of the strip. Each LED is mapped to a grid cell
from its position along the coil. PIO sends the data to the strip, and the busy
loops use `@micropython.native`.

Settings that depend on the physical hat:

- `PIXELS_PER_TURN`: LEDs in one full turn. **37.0 is the guide's figure, not a
  measurement of this hat.** Fractions are fine.
- `INPUT_AT_TOP`: set to `False` if the flames point downward.

## Running it

Commands run from the repository root. They need `mpremote`
(`uv tool install mpremote`) on the machine the Pico is plugged into.

```bash
mpremote run scripts/strip_test.py        # run without saving
mpremote run scripts/supafire.py
mpremote cp scripts/supafire.py :main.py  # save, to start at power-up
mpremote exec 'pass'                      # stop a script that is still running
```

The Pico runs `main.py` at power-up, hence the rename in the `cp` command.

To install the firmware, hold `BOOTSEL` while plugging in the Pico, then copy
the `.uf2` onto the drive that appears. Use the standard (Arm) build for the
[**Pico 2 W**](https://micropython.org/download/RPI_PICO2_W/). The plain Pico 2
build has no wireless, and the RISC-V build offers no benefit here.

On a machine without the board, code can be edited and checked but not proven.
Say clearly when a change has not been run on hardware.

## Commits

- Always use [Conventional Commits](https://www.conventionalcommits.org/).
- Use the imperative mood for commit messages.
- Commit messages must be succinct and prosaic where possible.

## Decisions

- **MicroPython, not Arduino or C++:** no toolchain, and quick to iterate.
  C++ with FastLED is the fallback if effects outgrow it.
- **Not CircuitPython:** as far as we know, it has no BLE support on this board.
- **Flames before scrolling text:** text was the original idea. It needs the
  coil's LEDs aligned in a neat grid, and flames do not.
- **No wireless yet:** BLE or Wi-Fi control can be added later.

## Status (2026-12-31)

Confirmed on hardware, with the bench wiring:

- `strip_test.py` works, so the strip, its soldering, the Pico and the firmware
  are good.
- `supafire.py` runs at 30.3 fps (target 30) in the `"usb"` profile. It reports
  a peak of about 449 mA against the 450 mA limit, so the limiter is holding
  brightness down. That current is the script's own estimate, not a measurement.

Not confirmed:

- How the flames look on the hat, and whether they point upward. The strip is
  still on its spool.
- `PIXELS_PER_TURN`, for the same reason.
- The `"battery"` profile. Its current draw and runtime are estimates: about
  0.85-0.9 A and 4-5 hours for flames on the V25.

Parts: the SN74AHCT125N has arrived but is not wired in. The V25 is ordered and
has not arrived. The hat has not been bought.

Next:

1. Buy the hat. About 4.5 inches of straight side fits 8 closely spaced rows.
2. Dry-fit the coil, then measure and set `PIXELS_PER_TURN`.
3. Add the level shifter on the breadboard and rerun `strip_test.py`.
4. When the V25 arrives, build the hat wiring and run `strip_test.py` before
   anything brighter.
5. Measure the real current, then switch the hat's copy to `"battery"`.

The README says the hat is "powered by Supabase". No Supabase integration exists
yet. Details will be added later, so ask before assuming a design.
