# paraSynth One Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An order-ready two-board TB-303 clone with firmware and a printable case, pushed to github.com/Micr0wave3/paraSynthOne.

**Architecture:** Circuit values live in one Python file, used by both the simulations and the netlist, so what is simulated is what is built. Generators write the KiCad schematic and boards from the netlist; Freerouting routes them; kicad-cli checks them. Pure firmware logic is tested on the PC.

**Tech Stack:** KiCad 10.0.7 (bundled Python, numpy, `ngspice.dll`), Freerouting 2.6 + Java 25, Python 3.12 + CadQuery, C with the Arm GNU compiler.

**Spec:** `docs/superpowers/specs/2026-12-28-parasynth-one-design.md`

## Stages

Later stages depend on values the earlier ones settle, so each gets its detailed task list when it starts.

| Stage | Output | Gate to pass |
|---|---|---|
| **1. Circuit and simulation** (detailed below) | `hardware/gen/values.py`, `hardware/sim/` | every check in `run_all.py` passes |
| 2. Schematics and boards | two KiCad boards, gerbers, BOM | ERC 0, DRC 0, 0 unconnected, connector pins match by net |
| 3. Firmware | `firmware/` | builds; sequencer, MIDI, tuning tests pass on the PC |
| 4. Case, guides, release | `hardware/case/`, `docs/` | watertight, fits bed, no collisions; pushed |

## Global Constraints

- Main board at most 100 x 100 mm, four layers; control board 235 x 120 mm, two layers.
- Nothing below 0603, no hidden pads. LCSC parts, in stock.
- One 12 V analog supply with 6 V and 5.33 V references; no negative rail. USB draw below 400 mA.
- Use on-hand values where simulation shows no meaningful change: 470, 680, 1.5k, 2.2k, 4.7k, 5.1k, 10k, 15k, 22k, 33k, 47k, 82k, 100k, 200k, 1M; 22 pF, 330 pF C0G. No X5R/X7R in filter, slide, accent or timing positions.
- Pots come in 10k, 50k and 100k.
- Commits end with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

## Review Focus

- Leakage at the lowest note: 0.16 uA of oscillator current must not be swamped by transistor leakage when warm.
- Room temperature changes: pitch must stay usable between automatic tunings (15 to 35 C).
- Resonance, accent and drive all at maximum: outputs must stay inside the supply and not latch up.
- Fast repeated accents: the build-up must settle, not push the cutoff control past its range.
- Slide knob at maximum with fast notes: a non-slid note after a slide must still land on pitch.

---

## Stage 1: Circuit and simulation

All commands use KiCad's Python: `"/c/Program Files/KiCad/10.0/bin/python.exe"`, called `kpy` below.

### Task 1: Simulator harness and reference figures

**Files:** Create `hardware/sim/ngspice.py`, `hardware/sim/models.py`, `hardware/sim/references.md`, `hardware/sim/test_harness.py`

**Produces:** `ngspice.run(netlist: str, *commands: str) -> dict[str, np.ndarray]` (one process per call; raises `SimError` with ngspice's log on failure); `models.LIB: str` with subcircuits `OPA_RRIO` (TLV2374), `OPA_FET` (TL074), `CMP_OC` (LM393), `OTA` (LM13700), `NPN`, `PNP`, `D4148`, `SW4053`.

- [x] Write tests: an RC low-pass (1k, 159.155 nF) is -3.01 dB at 1 kHz within 0.05 dB; a broken netlist raises `SimError`; `OPA_RRIO` as a follower holds 0.1 V within 5 mV; a matched `NPN` pair 18 mV apart has a 2:1 current ratio within 2%; the OTA's gm at 500 uA is 9.6 mS within 10%.
- [x] Run `kpy hardware/sim/test_harness.py`: fails. Implement. Run: passes.
- [x] Write `references.md`: each TB-303 figure, its URL, and how it is measured here. Commit.

### Task 2: Slide and oscillator

**Files:** Create `hardware/gen/values.py` (`V: dict[str, float]`), `hardware/sim/vco.py`, `hardware/sim/test_vco.py`

**Produces:** `vco.slide_netlist(knob, slide_on)`, `vco.vco_netlist(cv, temp)`, `vco.frequency(cv, temp=27.0) -> float`.

- [x] Tests: slide reaches 95% in 60 ± 10 ms at minimum and 450 to 600 ms at maximum; with slide off, within 1 cent in 5 ms at any knob setting; 0 to 4 V spans at least 4 octaves from 32.7 Hz or below; after a correction table measured every octave, error is within ±5 cents at the semitones between; 15 to 35 C moves a note by less than 25 cents before retuning; 15 nA of leakage at 0 V still leaves the note tunable (at least 4 octaves of span); square output duty stays between 30% and 75%.
- [x] Fail, implement, pass, commit.

### Task 3: Filter

**Files:** Create `hardware/sim/vcf.py`, `hardware/sim/test_vcf.py`

**Produces:** `vcf.response(i_tail, reso) -> (f, H)`, `vcf.vcf_netlist(...)`.

- [x] Tests: core response matches H = 1/(s^4 + 6.727s^3 + 14.142s^2 + 9.514s + 1) within 1 dB down to -40 dB; slope 24 ± 1.5 dB/octave; loop feedback reaches 17 between 80% and 100% of RESONANCE; oscillates at 100% and not at 70%; cutoff knob alone spans below 300 Hz to 2.5 kHz or more; the self-oscillating output stays inside the supply.
- [x] Fail, implement, pass, commit.

### Task 4: Envelopes and accent

**Files:** Create `hardware/sim/env.py`, `hardware/sim/test_env.py`

- [x] Tests (decay time is to 10% of peak): attack to 90% within 3 ms; DECAY spans 200 ms or less to 2 s or more; accented notes use ACC DECAY; amp envelope falls to 10% within 8 to 16 ms after the gate ends and otherwise holds longer than 3 s; four accents at 16th notes, 130 BPM, each push the cutoff higher than the last, by a shrinking amount; 32 accents settle inside the control range.
- [x] Fail, implement, pass, commit.

### Task 5: VCA, drive and outputs

**Files:** Create `hardware/sim/amp.py`, `hardware/sim/test_amp.py`

- [x] Tests: at full accent the VCA has less than 5% distortion and no rail clipping; control feedthrough at least 40 dB below the signal; accent adds 3 to 9 dB; closed VCA is below -70 dB; DRIVE at minimum adds less than 0.5% distortion, at maximum more than 20%; the line output rejects ground noise by at least 30 dB; headphones deliver 1 V rms into 32 ohm.
- [x] Fail, implement, pass, commit.

### Task 6: Power

**Files:** Create `hardware/sim/power.py`, `hardware/sim/test_power.py`

- [x] Tests: a 1.2 MHz, 50 mV ripple at the boost output is below 50 uV on the 12 V rail; regulator headroom at least 1.9 V; the summed current budget is below 400 mA from USB; the boost stays in continuous switching at the normal 12 V load.
- [x] Fail, implement, pass, commit.

### Task 7: Whole voice, results and design update

**Files:** Create `hardware/sim/voice.py`, `hardware/sim/run_all.py`, `hardware/sim/RESULTS.md`, `hardware/sim/voice.wav`; modify the spec if values forced a change

- [x] `voice.py` joins every section and plays a four-note pattern with an accent and a slide; test that nothing leaves its supply range with resonance, accent and drive at maximum, and write the audio as a WAV file to listen to.
- [x] `run_all.py` runs the test files in parallel and exits non-zero on any failure. Write measured results to `RESULTS.md`, stating which models are approximations. Commit.

---

## Stage 2a: Schematics (no layout)

Generators are adapted from paraPortaGuitar (`sexp.py`, `schlib.py`). Main-board references start at 1, control-board
references at 201, and a net has the same name on both boards, so the two netlists can be merged for simulation.

### Task 8: Netlists

**Files:** Create `hardware/gen/parts.py`, `hardware/gen/links.py`, `hardware/gen/main_board.py`, `hardware/gen/control_board.py`, `hardware/gen/kilib.py`, `hardware/gen/paths.py`, `hardware/gen/check_design.py`; modify `hardware/gen/values.py`

**Produces:** `parts.Board(name, title, first_ref)` with `.parts` (dicts: `ref, lib, value, fp, nets, lcsc, mpn, desc, units {unit: block}`), `.netmap()`; `links.PINS = {"digital": [40 nets], "analog1": [...], "analog2": [...]}`; `main_board.BOARD`, `control_board.BOARD`.

- [x] `check_design.py` asserts, per board: unique references; every symbol pin assigned or explicitly unconnected; every pin exists on the footprint; every net has 2 or more pins; every orderable part has an LCSC code. Across boards: connector pins carry the same net; every shared net crosses a connector; every analog signal faces a ground pin.
- [x] It also asserts: no 3.3 V signal drives a CD4053 control pin or a MCP4822 input directly; no X5R/X7R in a named timing, filter, slide or accent position; the oscillator capacitors sum to `V["C_OSC"]`.

### Task 9: Drawings

**Files:** Create `hardware/gen/gen_sch.py`, `hardware/gen/check_netlist.py`; output `hardware/main/parasynth_main.kicad_sch|kicad_pro`, `hardware/control/parasynth_control.kicad_sch|kicad_pro`, PDFs in `docs/schematics/`

- [x] Blocks are laid out automatically, each op-amp drawn beside the circuit it serves. No overlapping parts or touching foreign wires.
- [x] kicad-cli netlist equals `netmap()` pin for pin on both boards; ERC 0 errors. PDFs are looked at, not just generated.

### Task 10: Simulate the drawn schematic

**Files:** Create `hardware/sim/from_schematic.py`, `hardware/sim/test_schematic.py`

- [x] Convert the merged KiCad netlists to SPICE, drive only the controller's pins, and play the same pattern as `voice.py`. Pitch, cutoff control, envelopes and VCA output agree with `voice.py`: pitch offset constant within 2 cents between notes (a fixed offset up to 25 cents is allowed, because automatic tuning removes it), control voltages within 5%, levels within 1 dB.
- [x] Commit and push.

---

## Stage 2b: Main board layout

### Task 11: Datasheet check and part changes

- [x] Compare footprints, pin numbers and heights with the makers' drawings. The part limit is 9 mm above the main board.
- [x] Replace what doesn't fit, rescale the circuit around it, and pass every design, netlist and simulation check again.

### Task 12: Placement

**Files:** Create `hardware/gen/placement_main.py` (floor plan: fixed parts, sides, regions, net weights), `hardware/gen/Place.java` (annealing), `hardware/gen/place.py`, `hardware/gen/dump_geom.py`, `hardware/gen/gen_footprints.py`, `hardware/gen/net_report.py`; output `hardware/gen/placement_main.json`

- [x] No overlaps; every small part on the underside for one reflow, tall parts on top; supply capacitors beside their pin; 0.8 mm kept free around through-hole joints.
- [x] `net_report.py`: the oscillator's timing node spans 13 mm or less, and only nets that go to a connector or to a film capacitor bank span more than 25 mm.

### Task 13: Board, routing and checks

**Files:** Create `hardware/gen/gen_pcb.py`, `hardware/gen/freeroute.py`, `hardware/gen/check_pcb.py`; output `hardware/main/parasynth_main.kicad_pcb`

- [x] `check_pcb.py`: parts and nets equal the netlist, no tracks on the ground plane layer, KiCad's rule check has 0 errors and 0 unconnected, board equals schematic.
- [x] Look at renders of both sides and at the copper of each layer. Commit and push.

## Stage 2c: Control board layout

### Task 14: Panel and fit

**Files:** Create `hardware/gen/placement_control.py`, `hardware/gen/pick.py`, `hardware/gen/check_fit.py`, `hardware/gen/template_2layer.kicad_pcb`

**Produces:** every layout script takes `main` or `control`; `placement_control.MAIN_AT` is the main board's corner under the control board.

- [x] `check_fit.py`: 120 connector pins meet with the same net, spacer holes line up, no panel part collides or covers a socket joint, and no main-board part reaches the control board's pins.

### Task 15: Place, route, check

**Output:** `hardware/control/parasynth_control.kicad_pcb`

- [x] `check_pcb.py control` passes as for the main board: 0 errors, 0 unconnected, equal to the schematic.
- [x] Look at renders. Commit and push.

## Stage 2d: Gerbers, stencils and BOM

- [x] Every footprint has a 3D model (`check_models.py`); STEP of both boards and of the pair (`make_outputs.py`, `join_boards.py`).
- [x] Gerbers and stencils in `hardware/fab`, priced parts lists in `hardware/parts` (`bom.py`).

## Stage 3: Firmware

- [x] Sequencer, MIDI, clock, CV, tuning, storage and panel as portable C, tested on the PC (`firmware/test/test_logic.c`).
- [x] Chip layer and USB MIDI; the built program runs in an emulator (`firmware/test/test_firmware.c`).
- [ ] Runs on a real board.

## Stage 4: Case, guides, release

- [x] Case, knobs and caps (`gen_case.py`): closed solids, fit the bed, no contact with the boards or each other.
- [x] Build and user guides, README.
- [ ] Test prints; first board built and measured.
