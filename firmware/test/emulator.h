// A small STM32F072: Cortex-M0 core and the peripherals the firmware uses, wired to a model of the synth around it.
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef struct {
    // the world outside, set by the test
    uint64_t buttons;                // 1 = pressed
    uint16_t encoder;
    bool gate_in;
    double cv_in, tune_knob, v12, vdda;                    // volts, 0 to 1, volts, volts
    double osc_base, osc_slope;      // oscillator: Hz at 0 V, octaves per volt
    bool osc_dead, no_display, cv_cable;
    // what the firmware does
    double dac[2];                   // volts
    uint64_t lights;
    bool lights_off, gate, trig, rel, acc, slide, muted;
    uint8_t screen[512];
    bool screen_on;
    uint8_t din[4096]; int din_n;
    uint8_t usb_in[4096]; int usb_in_n;
    int resets, bootloader, trigs, erases, i2c_bytes;
    uint64_t trig_at[64], cycles;
    uint32_t min_sp;
    char error[200];
} World;
extern World w;
void emu_load(const char *path);
void emu_reset(void);
void emu_run(double ms);
void emu_din(const uint8_t *p, int n);
extern uint8_t emu_flash[128*1024];
// USB host: returns bytes received, -1 for a stall, -2 if the device never answers
int host_control(const uint8_t *setup, uint8_t *reply);
void host_reset(void);
void host_address(int a);
int host_midi(const uint8_t *p, int n);
