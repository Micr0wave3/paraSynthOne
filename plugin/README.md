# paraSynth One as a plugin

A VST3 instrument for 64-bit Windows, and an Audio Unit and VST3 instrument for the Mac. The sound is a model of the synth's own circuit, worked out part by part from the values the boards are
built with. The sequencer, keys, lights and display are the synth's real firmware, compiled in.

![The panel](../docs/images/plugin_panel.png)

## Install

**Windows:** unpack the [Windows download](https://github.com/Micr0wave3/paraSynthOne/releases/latest/download/paraSynth-One-Windows-VST3.zip) and copy the whole folder `paraSynth One.vst3` to one of these, then have your DAW scan for plugins:

- `%LOCALAPPDATA%\Programs\Common\VST3`, for you only. Make the folder if it isn't there.
- `C:\Program Files\Common Files\VST3`, for everyone. Windows asks for administrator rights.

**Mac:** the Audio Unit and the VST3 are in the [Mac download](https://github.com/Micr0wave3/paraSynthOne/releases/latest/download/paraSynth-One-Mac-AU-VST3.zip), for macOS 11 or later on Apple silicon and Intel. macOS blocks them until you allow
them: the [manual](../docs/plugin.md#mac) has the steps.

The files aren't signed. They need no installer and nothing else on the computer.

## Play

Press play in the DAW and pattern A1 runs with the song. Notes on the track take over from the pattern; PLAY on the panel gives the song back to it. Right-click holds a button down. On a knob, it links the next controller you move on your MIDI keyboard.

**The [manual](../docs/plugin.md)** explains the panel, patterns, recording, automation and settings, with a first pattern to follow step by step.

Different from the hardware: the settings for its jacks, display and tempo knob are left out, SHIFT + PLAY has nothing to tune, and RESONANCE is spread evenly over the
knob's travel. As on the hardware, pitch bend does nothing.

## How close is it?

It is checked against the circuit simulation, not against a real unit, because nobody has built one yet. Nine passages with saw, square, accents, slides, FM, drive and
self-oscillation:

| | |
|---|---|
| Level at the line output | within 0.2 dB |
| Difference in the waveform | 25 dB or more below the signal; self-oscillation is compared by level and pitch only |
| Pitch | within 1 cent, C1 to C5, at 44.1 to 192 kHz |
| False tones on a high, bright note | 62 dB below the note |
| Processor | about 5% of one core at 48 kHz on the computer it was made on |

Parts tolerance, noise and temperature are not modelled. On Windows it is tested in REAPER 7 and in the small host in `test/`. The Mac plugins are tested on
hosted Macs, with `test/host_mac.mm` and Apple's `auval`, but nobody has tried them in a DAW yet.

## Build

On Windows it needs Python and 64-bit MinGW-w64 GCC (MSYS2's UCRT64 is found by itself). On a Mac it needs Xcode's command line tools.

| | |
|---|---|
| `python build.py` | on Windows, builds `paraSynth One.vst3`; on a Mac, both Mac plugins and their zip |
| `python build.py test` | also runs the instrument tests and loads the plugin in the test host. On a Mac it installs the Audio Unit, because macOS only opens installed ones |
| `test/compare_circuit.py` | compares the model with ngspice; run with KiCad 10's Python |
| `python package.py <folder>` | packs the two downloads. Pushing a tag such as `plugin-1.2.0` publishes them as a release |
| `art/make_art.py` | repaints the panel from the case's measurements; run with KiCad 10's Python |

`src/voice.cpp` is the circuit, `src/synth.cpp` joins it to the firmware, `src/plugin.cpp` is the VST3 side, `src/au.mm` the Audio Unit, and
`src/panel.cpp` the panel, with `src/editor.cpp` (Windows) and `src/view_mac.mm` drawing it. The Mac plugins are built and tested by `.github/workflows/mac.yml`.
`firmware_class.py` turns `firmware/src` into a class at every build, so the firmware has one source. `vst3sdk/pluginterfaces` is Steinberg's, under its own MIT licence.

VST is a registered trademark of Steinberg Media Technologies GmbH.
