# Build guide

Nobody has built one of these yet. Take it slowly, test each section before the next, and please report what you find.

You need: a hot plate, a fine soldering iron, a multimeter, and a way to load firmware over USB. A bench supply with a current limit and an oscilloscope help a lot.

## 1. Order

1. **Count your leftovers** against [leftovers_to_count.csv](../hardware/parts/leftovers_to_count.csv). Anything short: add it to the order.
2. **Parts:** upload [order_LCSC.csv](../hardware/parts/order_LCSC.csv) to LCSC's BOM tool. Prices and stock were read on 28 December 2026.
3. **Boards:** `main_gerbers.zip` (four layers) and `control_gerbers.zip` (two layers) in `hardware/fab`, 1.6 mm thick.
4. **Stencils**, 0.12 mm thick, no frame. Paste goes on the **underside** of the main board and the **front** of the control board. Two ways to order them from JLCPCB:
   - **Two small ones** (they can travel with the boards): `main_gerbers.zip`, *Bottom only*, custom size 130 x 130 mm; and `control_gerbers.zip`, *Top only*, 250 x 170 mm.
   - **One for both boards:** `stencil_both_boards.zip`, *Top only*, 380 x 280 mm, *Multiple PCBs on one stencil: Yes*. The sheet costs half as much, but JLCPCB sends
     stencils over 280 x 280 mm in a parcel of their own by express. Compare the shipping in the cart before you pay. Remark for the order: "The file has two designs, already arranged.
     Please make them on one stencil, do not mirror or move them, and follow the paste layer." When you print one board, tape over the other board's openings.

   ![Shared stencil: control board left, main board's underside right](images/stencil.png)
5. **The rest:** [other_parts.csv](../hardware/parts/other_parts.csv): spacers, screws, inserts, feet.
6. **Print** the [case](../hardware/case/README.md). Hold a printed `knob_pot` against a real pot before printing all ten.

## 2. Hot plate

Where each part goes: [main underside](assembly/main_underside.pdf), [main top](assembly/main_top.pdf), [control front](assembly/control_top.pdf),
[control underside](assembly/control_underside.pdf). Parts lists by board: `hardware/parts/bom_main.csv` and `bom_control.csv`.

1. **Main board, underside.** Paste, place every small part, reflow. Leave out R6 to R11: they are the section supply links, and get no paste.
2. **Control board, front.** The same, including the 41 panel buttons and USB-C. The board is 235 x 142 mm: if the plate is shorter, heat it in two halves.
3. Look at every fine-pitch chip for bridges. Check USB-C's four shell legs, and add solder by hand if they didn't fill.

## 3. Main board by hand

Top side: film capacitors, electrolytic capacitors (stripe is minus), the three 40-pin headers, J4 and J5. Keep the headers upright: join them loosely
to their sockets on the control board while you solder.

**R6 to R11 stay off for now.**

## 4. First power

With the main board alone, feed **5 V into J4** (5 V BENCH; each pin is named on the board), limited to 200 mA. If the limit is reached, switch off and look for a short.

Test points are on the underside, marked with their names. The assembly drawing also shows the numbers used here.

| Test point | Expect |
|---|---|
| TP1 +5V | 5.0 V |
| TP3 +14V5 | 14.5 V, give or take 0.5 |
| TP4 +12V | 12.0 V, give or take 0.5 |
| TP5 +5VA | 5.0 V |
| TP6 +3V3 | 3.3 V |

Don't go on until all five are right.

## 5. Control board by hand

Front: jacks, pots, encoder, waveform switch, display. RV203 (RESONANCE) is the one with six pins and the longer shaft. Press every part flat against the board while soldering, because the
case is made for that. The display sits on its header with the pins on its left. **Check that GND, VCC, SCL and SDA on the module match the names on the board** before soldering: modules exist with another order, and that would destroy one.
Underside, last: the three 40-pin sockets.

## 6. Firmware

1. Join the boards with the spacers and M3 x 6 mm screws. They only go together one way. Take the bench supply off J4: from now on use USB-C.
2. Hold **BOOT**, tap **RESET**, let go. Both are on the main board's underside. The computer sees "STM32 BOOTLOADER".
3. Load `firmware/parasynth_one.bin` (versions 1.1 and later go with control board rev 1.1: the buttons are read in a longer chain than on rev 1.0) to address `0x08000000`, with STM32CubeProgrammer (choose USB) or dfu-util:

```
dfu-util -a 0 -s 0x08000000:leave -D parasynth_one.bin
```

The display lights up. Without the sound sections it says TUNE FAIL, which is right for now. If the picture is upside down or the big knob counts backwards,
there are settings for both (press the big knob to step through them). Try every button and its light.

## 7. One section at a time

Unplug. Fit one link, plug in, and measure **across the link**: 22 mV means 10 mA. Tens of millivolts are fine; a few hundred, or a hot part, means a short.

| Link | Section | Then expect |
|---|---|---|
| R6 | references | TP7 (6V OSC) 6.0 V, TP8 5.33 V, TP9 2.5 V, TP10 about 0.95 V. The last two have no room for a name: see the drawing |
| R7 | slide, oscillator | the display no longer says TUNE FAIL. TP14: a falling ramp. TP15: a square wave. TP13 follows the notes, 0 to 4.1 V |
| R8 | filter, CV OUT | TP18: the oscillator, duller as CUTOFF goes down. TP17 moves with CUTOFF |
| R9 | envelopes, accent | TP20 (6V ENV) 6.0 V. TP21 jumps to almost 6 V on each note and falls with DECAY. TP22 stays high during a note. TP23 moves on accents only |
| R10 | resonance, VCA, drive | TP26 (6V AUDIO) 6.0 V. TP24: notes with an envelope, under half a volt. TP25: louder and dirtier with DRIVE |
| R11 | outputs | sound at LINE and PHONES. Start with VOLUME low |

The controller tunes only at power-up and on SHIFT + PLAY.

## Calibration

Let it warm up for ten minutes with the case closed, then press SHIFT + PLAY. The two trimmers are reached through the marked holes in the base.

1. **VCA NULL (RV2).** RESONANCE and DRIVE down, CUTOFF fully down, VOLUME up. Play a fast pattern and turn RV2 until the thump at each note is quietest.
2. **RESONANCE (RV1).** RESONANCE fully up, CUTOFF in the middle. Turn RV1 until the filter just starts to whistle by itself, or a little below that if you'd rather it never does.
3. **CV OUT.** Go to the setting SET CV OUT TO 4.000 V. Measure the CV OUT jack with a multimeter and turn the big knob until it reads 4.000 V.
4. **CV IN.** Join CV OUT to CV IN with a mono cable, go to CV IN CAL and press PLAY. It answers CV IN OK. Do step 3 first.

## 8. Case

1. Press the four heat-set inserts into the bosses on the lid (front) and the bar (rear), flush.
2. Lay the lid face down. Join the bar to its rear edge: three pegs. Tape across the joint on the outside holds them together for now.
3. Put in the switch cap and the six button strips. `buttons_1` and `buttons_2` carry the white keys and steps 1 to 8, `buttons_3` and `buttons_4` steps 9 to 16,
   `buttons_black` the black keys, `buttons_right` everything from OCT to REST.
4. Lower the boards in, knobs down. The jacks drop into the bar's notches, and the switch lever into its cap.
5. Lower the tray on, and drive the four countersunk M3 x 12 mm screws until they just hold.
6. Turn it over, take off the tape and try every button. Push on the knobs: pointers and shaft flats only fit one way. The long-bore `knob_dual` goes on RESONANCE.
7. Stick on the feet.

## If something is wrong

| | |
|---|---|
| NO 12 VOLT | the boost converter or its 12 V regulator: TP3, then TP4 |
| TUNE FAIL with R7 fitted | look for the ramp at TP14, then 3.3 V pulses at TP16 |
| No picture, all else works | display pin order, or its solder joints |
| Computer doesn't see it | a cable without data wires, or a bridge at USB-C |
