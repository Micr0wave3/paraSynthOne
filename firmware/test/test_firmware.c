// Runs the program that goes into the chip, in the emulator, with someone pressing its buttons.
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "emulator.h"

static int checks, fails;
#define CHECK(c) do { checks++; if (w.error[0]) { printf("FAILED emulator: %s\n", w.error); return 1; } if (!(c)) { fails++; printf("FAILED line %d: %s\n", __LINE__, #c); } } while (0)
enum { PLAY = 16, REC, PATTERN, COPY, LENGTH, SHIFT, OCTDN, OCTUP, ACCENT, SLIDE, TIE, REST, ENC, C = 32 };

static void hold(int b) { w.buttons |= 1ull << b; emu_run(15); }
static void let(int b) { w.buttons &= ~(1ull << b); emu_run(15); }
static void tap(int b) { hold(b); let(b); }
static void turn(int clicks) { for (int i = 0; i < 4*abs(clicks); i++) { w.encoder += clicks > 0 ? 1 : -1; emu_run(1); } emu_run(3); }

static double cents(double semis) { return 1200*log2(w.osc_base*pow(2, w.osc_slope*w.dac[0])/32.7032)-100*semis; }

static const char *outdir;
static void picture(const char *name) {               // the display as a picture, 6 times life size
    char path[300];
    if (!outdir) return;
    snprintf(path, sizeof path, "%s/%s.pbm", outdir, name);
    FILE *f = fopen(path, "wb");
    if (!f) return;
    fprintf(f, "P1 768 192\n");
    for (int y = 0; y < 192; y++) { for (int x = 0; x < 768; x++) fputc('0'+!(w.screen[y/48*128+x/6] >> (y/6 & 7) & 1), f); fputc('\n', f); }
    fclose(f);
}

static void boot(void) { w.cycles += 1000; emu_reset(); emu_run(200); picture("tuning"); for (int i = 0; i < 60 && w.muted; i++) emu_run(100); emu_run(60); }

static uint32_t screen_sum(void) { uint32_t s = 0; for (int i = 0; i < 512; i++) s = s*31+w.screen[i]; return s; }

static int enumerate(void) {
    uint8_t b[512];
    host_reset();
    CHECK(host_control((uint8_t[]){0x80, 6, 0, 1, 0, 0, 64, 0}, b) == 18 && b[8] == 0x09 && b[9] == 0x12);
    CHECK(host_control((uint8_t[]){0, 5, 23, 0, 0, 0, 0, 0}, b) == 0);
    emu_run(1); host_address(23);
    CHECK(host_control((uint8_t[]){0x80, 6, 0, 1, 0, 0, 18, 0}, b) == 18);
    CHECK(host_control((uint8_t[]){0x80, 6, 0, 2, 0, 0, 9, 0}, b) == 9 && b[2] == 101);
    int n = host_control((uint8_t[]){0x80, 6, 0, 2, 0, 0, 255, 0}, b);
    CHECK(n == 101);                                  // 64 bytes, then the other 37
    int at = 0, eps = 0; while (at < n && b[at]) { eps += b[at+1] == 5; at += b[at]; }
    CHECK(at == 101 && eps == 2);                     // the descriptors chain exactly to the end
    n = host_control((uint8_t[]){0x80, 6, 2, 3, 9, 4, 255, 0}, b);
    CHECK(n == 28 && b[2] == 'p' && b[26] == 'e');
    CHECK(host_control((uint8_t[]){0x80, 6, 0, 6, 0, 0, 10, 0}, b) == -1);                // no high speed: refused
    CHECK(host_control((uint8_t[]){0x80, 0, 0, 0, 0, 0, 2, 0}, b) == 2);                  // and still answering afterwards
    CHECK(host_control((uint8_t[]){0, 9, 1, 0, 0, 0, 0, 0}, b) == 0);
    CHECK(host_control((uint8_t[]){0x80, 8, 0, 0, 0, 0, 1, 0}, b) == 1 && b[0] == 1);
    return 0;
}

int main(int argc, char **argv) {
    if (argc > 2) outdir = argv[2];
    w = (World){.tune_knob = 0.5, .v12 = 12.0, .vdda = 3.26, .osc_base = 23.6, .osc_slope = 1.16};        // flat and narrow, on a 3.26 V supply
    emu_load(argv[1]);
    boot();
    CHECK(!w.muted && !w.lights_off && w.screen_on);
    printf("ready after %.1f s; ", w.cycles/48e6);
    picture("home");
    uint32_t home = screen_sum();

    // the demo pattern plays, in tune, at 120 bpm
    w.trigs = 0; tap(PLAY); CHECK(w.lights >> PLAY & 1);
    emu_run(60); double e0 = cents(12);
    picture("playing");
    emu_run(1910);
    CHECK(fabs(e0) < 2);
    CHECK(w.trigs == 10);                             // 13 notes, three of them reached by a slide
    double beat = (w.trig_at[1]-w.trig_at[0])/48e3;
    CHECK(fabs(beat-125) < 0.6);
    tap(PLAY); emu_run(50); CHECK(!w.gate && w.rel);

    // MIDI over USB, both ways
    if (enumerate()) return 1;
    double worst = 0;
    for (int n = 24; n <= 72; n++) {
        CHECK(host_midi((uint8_t[]){9, 0x90, n, 60}, 4)); emu_run(8);
        CHECK(w.gate && !w.acc);
        double e = fabs(cents(n-24)); if (e > worst) worst = e;
        CHECK(fabs(w.dac[1]-(n-24)/12.0) < 0.0011);   // CV OUT, 1 V per octave
        CHECK(host_midi((uint8_t[]){8, 0x80, n, 0}, 4)); emu_run(8);
        CHECK(!w.gate);
    }
    printf("worst note %.1f cents off; ", worst);
    CHECK(worst < 2);
    w.usb_in_n = w.din_n = 0; tap(PLAY); emu_run(970); tap(PLAY); emu_run(50);
    int clk = 0, on = 0, off = 0, dclk = 0, don = 0;
    for (int i = 0; i < w.usb_in_n; i += 4) { clk += w.usb_in[i+1] == 0xf8; on += w.usb_in[i+1] == 0x90; off += w.usb_in[i+1] == 0x80; }
    for (int i = 0; i < w.din_n; i++) { dclk += w.din[i] == 0xf8; don += w.din[i] == 0x90; }
    CHECK(abs(clk-51) <= 3 && on >= 6 && on == off && abs(dclk-clk) <= 2 && don == on);

    // the MIDI jack, and a slide that CV OUT follows
    emu_din((uint8_t[]){0x90, 36, 60}, 3); emu_run(60); CHECK(w.gate && fabs(w.dac[1]-1) < 0.0011);
    emu_din((uint8_t[]){0x90, 60, 110}, 3); emu_run(12); CHECK(w.slide && w.acc && w.dac[1] > 1.05 && w.dac[1] < 2.9);
    emu_run(500); CHECK(fabs(w.dac[1]-3) < 0.0011 && fabs(cents(36)) < 2);
    emu_din((uint8_t[]){0x80, 60, 0, 0x80, 36, 0}, 6); emu_run(20); CHECK(!w.gate);

    // CV and gate jacks. The reading is right although the supply isn't exactly 3.3 V
    for (int n = 0; n <= 48; n += 5) { w.cv_in = n/12.0; emu_run(5); w.gate_in = true; emu_run(8); CHECK(w.gate && fabs(cents(n)) < 2); w.gate_in = false; emu_run(8); CHECK(!w.gate); }

    // TUNE a fifth up
    w.tune_knob = 0.5+0.5*(7.0/12)*(1948.0/2048)+60/4096.0; emu_run(200);
    emu_din((uint8_t[]){0x90, 36, 60}, 3); emu_run(20); CHECK(fabs(cents(19)) < 15); emu_din((uint8_t[]){0x80, 36, 0}, 3); emu_run(20);
    w.tune_knob = 0.5; emu_run(300);

    // every button reaches the program as itself: with REC, PATTERN and the rest tried elsewhere, these are the keyboard and its lights
    for (int k = 0; k <= 12; k++) {
        w.usb_in_n = 0; hold(C+k); emu_run(8);
        CHECK(w.gate && !w.acc && fabs(cents(12+k)) < 2 && w.lights >> C == 1ull << k);
        let(C+k); emu_run(8);
        int n = 0; uint8_t m[4][3];                   // what went out, without the clock
        for (int i = 0; i < w.usb_in_n; i += 4) if (w.usb_in[i+1] < 0xf0 && n < 4) memcpy(m[n++], w.usb_in+i+1, 3);
        CHECK(!w.gate && !(w.lights >> C) && n == 2 && m[0][0] == 0x90 && m[0][1] == 36+k && m[0][2] == 80 && m[1][0] == 0x80 && m[1][1] == 36+k);
    }
    tap(OCTUP); hold(ACCENT); hold(C+1); picture("keys"); CHECK(w.acc && fabs(cents(25)) < 2); let(C+1); let(ACCENT); tap(OCTDN);
    hold(C); hold(C+7); emu_run(300); CHECK(w.slide && fabs(cents(19)) < 2); let(C+7); let(C); emu_run(20); CHECK(!w.gate);
    emu_run(1600);

    // editing: step 5 on, a note chosen, tempo changed; then the power goes and comes back
    hold(4); turn(7); emu_run(50); picture("step"); tap(ACCENT); let(4); CHECK(w.lights >> 4 & 1);
    turn(13); emu_run(60); picture("tempo");
    uint32_t before = screen_sum(); CHECK(before != home);
    hold(PATTERN); emu_run(50); picture("pattern"); let(PATTERN);
    tap(ENC); emu_run(50); picture("settings"); for (int i = 0; i < 11; i++) tap(ENC);
    emu_run(4500);
    CHECK(w.erases >= 8);
    boot(); emu_run(50);
    CHECK(w.lights >> 4 & 1 && screen_sum() == before);

    // KEYS PLAY = OUTPUTS: a melody goes to the jacks and out over USB while the demo carries on in here, and the setting survives a power cut
    for (int i = 0; i < 3; i++) tap(ENC);
    turn(1); emu_run(50); picture("keys_play"); for (int i = 0; i < 9; i++) tap(ENC);
    emu_run(1600); boot(); picture("keys_out");
    if (enumerate()) return 1;
    w.trigs = 0; tap(PLAY); emu_run(1890); int alone = w.trigs; tap(PLAY); emu_run(300);
    w.trigs = w.usb_in_n = w.din_n = 0; tap(PLAY); double own[8]; int turns = 0;
    for (int k = 0; k < 8; k++) {
        hold(C+k); emu_run(105); own[k] = w.dac[0]; CHECK(w.gate && fabs(w.dac[1]-(12+k)/12.0) < 0.0011 && w.lights >> (C+k) & 1);
        let(C+k); emu_run(k < 7 ? 105 : 75); CHECK(!w.gate);
        turns += k && own[k] != own[k-1];
    }
    CHECK(w.trigs == alone && turns >= 4);            // the pattern didn't notice
    tap(PLAY); int kon = 0, koff = 0, tick = 0;
    for (int i = 0; i < w.usb_in_n; i += 4) { uint8_t *m = w.usb_in+i+1; if (m[0] == 0x90) CHECK(m[1] == 36+kon++); koff += m[0] == 0x80; tick += m[0] == 0xf8; }
    int din = 0; for (int i = 0; i < w.din_n; i++) din += w.din[i] == 0x90;
    CHECK(kon == 8 && koff == 8 && din == 8 && tick > 80);
    hold(C); CHECK(w.gate && w.rel && !w.trig); let(C); emu_run(20); CHECK(!w.gate);      // stopped: only the other synth plays
    for (int i = 0; i < 3; i++) tap(ENC);
    turn(-1); for (int i = 0; i < 9; i++) tap(ENC);
    hold(C); emu_run(8); CHECK(w.gate && !w.rel && fabs(cents(12)) < 2); let(C); emu_run(1600);

    // calibration of CV IN with a cable, and a wrong cable
    for (int i = 0; i < 9; i++) tap(ENC);
    w.cv_cable = true; tap(PLAY); emu_run(400); picture("calibrated"); uint32_t good = screen_sum(); emu_run(1500);
    for (int i = 0; i < 9; i++) tap(ENC);
    w.cv_cable = false; w.cv_in = 0; tap(PLAY); emu_run(400); CHECK(screen_sum() != good); emu_run(1500);

    // a dead oscillator and no 12 V: says so, and still runs
    w.osc_dead = true; w.v12 = 5; boot(); picture("no_12v"); CHECK(!w.muted); w.osc_dead = false; w.v12 = 12;
    emu_run(1600); w.trigs = 0; tap(PLAY); emu_run(500); CHECK(w.trigs >= 3); tap(PLAY);
    // no display fitted
    w.no_display = true; boot(); CHECK(!w.muted); tap(PLAY); CHECK(w.lights >> PLAY & 1); tap(PLAY); w.no_display = false;
    // update mode hands over to the chip's own loader
    boot(); for (int i = 0; i < 10; i++) tap(ENC);
    picture("update");
    tap(PLAY); emu_run(200); CHECK(w.bootloader == 1);
    printf("deepest stack %u bytes\n", 0x20004000-w.min_sp);
    CHECK(0x20004000-w.min_sp < 2600);
    if (w.error[0]) { fails++; printf("FAILED emulator: %s\n", w.error); }
    printf("firmware in the emulator: %d checks, %d failed\n", checks, fails);
    return fails != 0;
}
