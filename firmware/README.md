# Firmware

`parasynth_one.bin` is ready to load ([how](../docs/build.md#6-firmware)). For the STM32F072CB, in plain C, with no libraries but the compiler's own.

| File | |
|---|---|
| `src/seq.c` | patterns, playing, recording |
| `src/pitch.c` | tuning table, note timing, CV OUT |
| `src/control.c` | MIDI, clock sources, CV and gate |
| `src/store.c` | saving to flash, safe against power cuts |
| `src/ui.c` | buttons, lights, display |
| `src/hw.c`, `src/usb.c` | the chip itself |

`python build.py` runs the tests, builds, and runs the result in `test/emulator.c`: a model of the chip, the display, the DAC, a detuned oscillator, the jacks and a USB host.
That checks the real machine code from start-up to update mode. The model comes from the same reading of the manual as the firmware, so it can't catch a misread manual: only a real chip can.

USB uses pid.codes' test number 0x1209:0x0001. Anything sold needs a number of its own.
