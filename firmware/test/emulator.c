#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "emulator.h"

#define HZ 48000000.0
World w;
uint8_t emu_flash[128*1024];
static uint8_t ram[16*1024];
static uint32_t r[16], primask;
static bool N, Z, C, V, in_irq, irq_pending;
static uint32_t regs[0x30000/4];                      // 0x40000000 to 0x4002ffff, as last written
static uint32_t gpio[2][16], odr[2], syst[3];
static uint64_t syst_next;
static int keys;

#define ERR(...) do { if (!w.error[0]) { int n_ = snprintf(w.error, sizeof w.error, __VA_ARGS__); snprintf(w.error+n_, sizeof w.error-n_, " (pc %08x, %.2f ms)", r[15], w.cycles/HZ*1000); } } while (0)
#define R(a) regs[((a)-0x40000000)/4]

// ---------------------------------------------------------------- the synth around the chip
static uint32_t spi1_sh;
static uint64_t lights_sh, buttons_sh;
static uint64_t spi1_busy, spi2_busy;
static bool spi2_full;
static uint16_t spi2_rx;
static double sense;
static uint64_t osc_at, adc_at, din_busy;
static uint32_t ccr1; static bool cc1if;
static uint8_t din_q[4096]; static int din_h, din_t; static uint64_t din_rx;
static struct { bool on; int left, n; uint8_t kind, cmd[8]; int cmd_n, need, c0, c1, p0, p1, c, p; uint64_t ready; bool nack, stop; } ic;

static bool mode_is(int port, int pin, int mode, int af) {
    return (gpio[port][0] >> 2*pin & 3) == mode && (mode != 2 || (gpio[port][8+pin/8] >> 4*(pin%8) & 15) == af);
}
#define NEED(p, n, m, a) do { if (!mode_is(p, n, m, a)) ERR("pin P%c%d is not set up", 'A'+p, n); } while (0)

static void pins_changed(int port, uint32_t was) {
    uint32_t now = odr[port], up = now & ~was, down = was & ~now;
    if (port == 0) {
        if (up & 1 << 4 && mode_is(0, 4, 1, 0)) {     // DAC chip select
            NEED(0, 5, 2, 0); NEED(0, 7, 2, 0);
            if (w.cycles < spi1_busy) ERR("DAC deselected in the middle of a word");
            if ((spi1_sh & 0x7000) != 0x1000) ERR("DAC word %04x: wrong gain or shut down", spi1_sh);
            w.dac[spi1_sh >> 15 & 1] = (spi1_sh & 0xfff)/1000.0;
        }
        w.muted = !(now >> 8 & 1) || !mode_is(0, 8, 1, 0);
    } else {
        if (up & 1 << 8) { w.trig_at[w.trigs++ & 63] = w.cycles; }
        if (up & 1 << 12) w.lights = lights_sh;
        if (down & 1 << 10) buttons_sh = 0;
        w.lights_off = now >> 1 & 1; w.gate = now & 1; w.acc = now >> 2 & 1; w.slide = now >> 11 & 1; w.trig = now >> 8 & 1; w.rel = now >> 9 & 1;
        if (w.trig && w.rel) ERR("envelopes charged and released at once");
    }
}

static uint64_t button_chain(void) {                  // what the six 74HC165 shift out, first bit on top
    uint64_t b = ~w.buttons & 0x1fff1fffffff, c = 0;  // pressed = low; the unused inputs, three on the fourth and three on the sixth, are grounded
    for (int i = 0; i < 6; i++) c = c << 8 | (b >> 8*i & 0xff);
    return c;
}

static double osc_hz(void) { return w.osc_base*pow(2, w.osc_slope*w.dac[0]); }

static uint16_t adc(double volts) { double c = volts/w.vdda*4096; return c < 0 ? 0 : c > 4095 ? 4095 : (uint16_t)c; }

static void put16(uint32_t a, uint16_t v) { if (a >= 0x20000000 && a+1 < 0x20004000) memcpy(ram+a-0x20000000, &v, 2); else ERR("DMA to %08x", a); }

static void screen_cmd(uint8_t c) {
    if (!ic.need) { ic.cmd[0] = c; ic.cmd_n = 1; ic.need = c == 0x21 || c == 0x22 ? 2 : c == 0xd5 || c == 0xa8 || c == 0xd3 || c == 0x8d || c == 0x20 || c == 0xda || c == 0x81 || c == 0xd9 || c == 0xdb; }
    else { ic.cmd[ic.cmd_n++] = c; ic.need--; }
    if (ic.need) return;
    if (ic.cmd[0] == 0xae) w.screen_on = false;
    if (ic.cmd[0] == 0xaf) w.screen_on = true;
    if (ic.cmd[0] == 0x21) { ic.c0 = ic.c = ic.cmd[1]; ic.c1 = ic.cmd[2]; }
    if (ic.cmd[0] == 0x22) { ic.p0 = ic.p = ic.cmd[1]; ic.p1 = ic.cmd[2]; }
}

static void i2c_byte(uint8_t v) {
    w.i2c_bytes++;
    if (ic.n++ == 0) { ic.kind = v; return; }
    if (ic.kind == 0) { screen_cmd(v); return; }
    if (ic.p < 4) w.screen[ic.p*128+ic.c] = v;
    if (++ic.c > ic.c1) { ic.c = ic.c0; if (++ic.p > ic.p1) ic.p = ic.p0; }
}

static void world(void) {                             // called often; catches up with the time
    if (w.cycles >= osc_at) {                         // one falling edge per cycle
        double hz = osc_hz();
        osc_at = w.cycles+(uint64_t)(HZ/(hz < 5 ? 5 : hz)-(w.cycles-osc_at));
        if (!w.osc_dead && R(0x40000020) & 1) { NEED(0, 15, 2, 2); ccr1 = (uint32_t)w.cycles; cc1if = true; }
    }
    if (w.cycles >= adc_at) {
        adc_at = w.cycles+5040;
        sense += (w.dac[0]-sense)*(w.slide ? 0.002 : 0.1);
        if (R(0x40012408) & 4 && R(0x40020008) & 1) {
            if (R(0x40012428) != 0x2000f || (R(0x4001240c) & 3) != 3) ERR("ADC set up wrongly");
            for (int i = 0; i < 4; i++) NEED(0, i, 3, 0);
            double cv = w.cv_cable ? w.dac[1] : w.cv_in, v[5] = {sense*15/19.7, w.tune_knob*w.vdda, cv*47/147, w.v12*22/122, 3.3*1500/4096};
            for (int i = 0; i < 5; i++) put16(R(0x40020014)+2*i, adc(v[i]));
        }
    }
    if (din_h != din_t && w.cycles >= din_rx) {
        din_rx = w.cycles+(uint64_t)(HZ/3125);
        NEED(0, 10, 2, 1);
        if (R(0x4001380c) != 1536 || (R(0x40013800) & 5) != 5) ERR("MIDI port set up wrongly");
        uint32_t *n = &R(0x40020034), base = R(0x4002003c);
        ram[base-0x20000000+64-*n] = din_q[din_t]; din_t = (din_t+1) & 4095;
        if (!--*n) *n = 64;
    }
}

void emu_din(const uint8_t *p, int n) { while (n--) { din_q[din_h] = *p++; din_h = (din_h+1) & 4095; } }

// ---------------------------------------------------------------- USB peripheral
static uint16_t ep[2], pma[512], istr;
static void usb_istr(void) { istr &= 0x7fe0; for (int i = 0; i < 2; i++) if (ep[i] & 0x8080) { istr |= 0x8000 | i | (ep[i] & 0x8000 ? 16 : 0); break; } }
static void ep_write(int n, uint16_t v) {
    uint16_t o = ep[n];
    ep[n] = (v & 0x070f) | (o & 0x0800) | (o & v & 0x8080) | ((o ^ v) & 0x7070);
    usb_istr();
}
static int stat_tx(int n) { return ep[n] >> 4 & 3; }
static int stat_rx(int n) { return ep[n] >> 12 & 3; }
static bool host_wait(bool tx, int n) {               // until the endpoint is ready to send or receive; false = stalled or silent
    for (int i = 0; i < 200; i++) {
        int s = tx ? stat_tx(n) : stat_rx(n);
        if (s == 3 && !(ep[n] & (tx ? 0x80 : 0x8000))) return true;
        if (s == 1) return false;
        emu_run(0.05);
    }
    ERR("USB: endpoint %d never became ready", n);
    return false;
}
static int host_in(int n, uint8_t *p) {
    if (!host_wait(true, n)) return -1;
    int at = pma[4*n]/2, len = pma[4*n+1] & 0x3ff;
    for (int i = 0; i < len; i++) p[i] = pma[at+i/2] >> 8*(i & 1);
    ep[n] = (ep[n] & ~0x30) | 0x20 | 0x80; ep[n] ^= 0x40; usb_istr();
    return len;
}
static bool host_out(int n, const uint8_t *p, int len, bool setup) {
    if (setup) { if (ep[0] & 0x8000) emu_run(1); } else if (!host_wait(false, n)) return false;
    int at = pma[4*n+2]/2;
    for (int i = 0; i < len; i += 2) pma[at+i/2] = p[i] | (i+1 < len ? p[i+1] << 8 : 0);
    pma[4*n+3] = (pma[4*n+3] & 0xfc00) | len;
    ep[n] = (ep[n] & ~0x3800) | 0x2000 | 0x8000; ep[n] ^= 0x4000;
    if (setup) ep[n] = (ep[n] & ~0x0030) | 0x0820;
    usb_istr();
    return true;
}
void host_reset(void) { ep[0] = ep[1] = 0; istr |= 0x0400; R(0x40005c4c) = 0; emu_run(2); }
void host_address(int a) { if (R(0x40005c4c) != (0x80 | a)) ERR("USB address register is %02x", R(0x40005c4c)); }
int host_control(const uint8_t *s, uint8_t *reply) {
    int want = s[6] | s[7] << 8, got = 0;
    if (!(R(0x40005c58) & 0x8000)) return -2;
    if (!host_out(0, s, 8, true)) return -2;
    emu_run(0.3);
    if (want && s[0] & 0x80) {
        for (;;) { int n = host_in(0, reply+got); if (n < 0) return -1; got += n; if (n < 64 || got >= want) break; }
        return host_out(0, 0, 0, false) ? got : -2;   // and the next request may follow at once
    }
    uint8_t none[64];
    int n = host_in(0, none);
    return n;
}
int host_midi(const uint8_t *p, int n) { return host_out(1, p, n, false); }
static void host_poll(void) {                         // the PC reads the MIDI endpoint all the time
    if ((ep[1] & 0x0f) == 1 && stat_tx(1) == 3 && !(ep[1] & 0x80)) { uint8_t b[64]; int n = host_in(1, b); for (int i = 0; i < n; i++) w.usb_in[w.usb_in_n++ & 4095] = b[i]; }
}

// ---------------------------------------------------------------- memory
static uint32_t read(uint32_t a, int size) {
    if (a % size) { ERR("unaligned read of %08x", a); return 0; }
    uint32_t v = 0;
    if (a < 0x20000) { memcpy(&v, emu_flash+a, size); return v; }
    if (a >= 0x08000000 && a < 0x08020000) { memcpy(&v, emu_flash+a-0x08000000, size); return v; }
    if (a >= 0x20000000 && a+size <= 0x20004000) { memcpy(&v, ram+a-0x20000000, size); return v; }
    if (a == 0x1ffff7ba && size == 2) return 1500;
    if (a == 0x1fffc800) return 0x20001000;
    if (a == 0x1fffc804) return 0x1fffd001;
    if (a >= 0x48000000 && a < 0x48000800) {
        int p = a >> 10 & 1, k = (a & 0x3ff)/4;
        if (k == 4) { uint32_t in = odr[p]; if (p == 1) in = (in & ~8u) | (w.gate_in ? 0 : 8); return in; }
        return gpio[p][k];
    }
    if (a >= 0x40006000 && a < 0x40006400 && size == 2) return pma[(a-0x40006000)/2];
    if (a == 0xe000e010) return syst[0];
    if (a < 0x40000000 || a >= 0x40030000) { ERR("read of %08x", a); return 0; }
    world();
    switch (a) {
    case 0x40021034: return R(a) | (R(a) & 1 << 16) << 1;
    case 0x40021004: return R(a) | (R(a) & 3) << 2;
    case 0x40022010: return keys == 2 ? R(a) : 0x80;
    case 0x4002200c: return 0;
    case 0x40013008: return w.cycles < spi1_busy ? 0x82 : 2;
    case 0x40003808: return (w.cycles >= spi2_busy && spi2_full) | 2;
    case 0x4000380c: spi2_full = false; return spi2_rx;
    case 0x40000010: return cc1if ? 3 : 1;
    case 0x40000034: cc1if = false; return ccr1;
    case 0x40000424: if ((R(0x40000408) & 7) != 3 || !(R(0x40000400) & 1)) ERR("encoder timer not running"); NEED(1, 4, 2, 1); NEED(1, 5, 2, 1); return w.encoder;
    case 0x40012400: return R(0x40012408) & 1;
    case 0x40012408: return R(a) & 0x7fffffff;
    case 0x4001381c: return w.cycles >= din_busy ? 0x80 : 0;
    case 0x40005418: {
        uint32_t v = 0;
        if (ic.nack) v |= 0x10;
        if (ic.on && !ic.nack && w.cycles >= ic.ready && ic.left) v |= 2;
        if (ic.on && w.cycles >= ic.ready && !ic.left) { ic.stop = true; ic.on = false; }
        return v | (ic.stop ? 0x20 : 0); }
    case 0x40005c00: case 0x40005c04: return ep[(a >> 2) & 1];
    case 0x40005c44: return istr;
    }
    return R(a);
}

static void write(uint32_t a, uint32_t v, int size) {
    if (a % size) { ERR("unaligned write to %08x", a); return; }
    if (a >= 0x20000000 && a+size <= 0x20004000) { memcpy(ram+a-0x20000000, &v, size); return; }
    if (a >= 0x08000000 && a < 0x08020000) {
        if (keys != 2 || !(R(0x40022010) & 1) || size != 2) { ERR("write to locked flash %08x", a); return; }
        if (a < 0x08018000) ERR("the program overwrites itself at %08x", a);
        if (emu_flash[a-0x08000000] != 0xff || emu_flash[a-0x07ffffff] != 0xff) ERR("flash at %08x was not erased", a);
        memcpy(emu_flash+a-0x08000000, &v, 2); w.cycles += 2570;
        return;
    }
    if (a >= 0x48000000 && a < 0x48000800) {
        int p = a >> 10 & 1, k = (a & 0x3ff)/4;
        if (k == 6) { uint32_t was = odr[p]; odr[p] = (was & ~(v >> 16)) | (v & 0xffff); pins_changed(p, was); }
        else gpio[p][k] = v;
        return;
    }
    if (a >= 0x40006000 && a < 0x40006400 && size == 2) { pma[(a-0x40006000)/2] = v; return; }
    if (a >= 0xe000e010 && a <= 0xe000e018) { syst[(a-0xe000e010)/4] = v; syst_next = w.cycles+syst[1]+1; return; }
    if (a == 0xe000ed0c) { if (v == 0x05fa0004) w.resets++; return; }
    if (a < 0x40000000 || a >= 0x40030000) { ERR("write to %08x", a); return; }
    world();
    switch (a) {
    case 0x40022004: keys = v == 0x45670123 ? 1 : v == 0xcdef89ab && keys == 1 ? 2 : 0; return;
    case 0x40022010:
        if (v & 0x80) keys = 0;
        if (keys == 2 && (v & 0x42) == 0x42) {
            uint32_t p = R(0x40022014);
            if (p < 0x08018000 || p >= 0x08020000 || p % 2048) { ERR("erase of %08x", p); return; }
            memset(emu_flash+p-0x08000000, 0xff, 2048); w.erases++; w.cycles += 1440000;
        }
        break;
    case 0x4001300c: if (R(0x40013000) != 0x354) ERR("SPI1 set up wrongly"); spi1_sh = v; spi1_busy = w.cycles+128; return;
    case 0x4000380c:
        NEED(1, 13, 2, 0); NEED(1, 14, 2, 0); NEED(1, 15, 2, 0); NEED(1, 10, 1, 0); NEED(1, 12, 1, 0);
        if (!buttons_sh) buttons_sh = button_chain();
        spi2_rx = buttons_sh >> 32; buttons_sh = (buttons_sh << 16 | 0xffff) & 0xffffffffffff;
        lights_sh = (lights_sh << 16 | (v & 0xffff)) & 0xffffffffffff;
        spi2_busy = w.cycles+512; spi2_full = true; return;
    case 0x40013828: NEED(0, 9, 2, 1); if (w.cycles < din_busy) ERR("MIDI byte lost"); w.din[w.din_n++ & 4095] = v; din_busy = w.cycles+(uint64_t)(HZ/3125); return;
    case 0x40005404:
        NEED(1, 6, 2, 1); NEED(1, 7, 2, 1);
        if (R(0x40005410) != 0x00310309 || !(R(0x40005400) & 1) || (gpio[1][1] & 0xc0) != 0xc0) ERR("display port set up wrongly");
        if (v & 1 << 13) { ic.on = true; ic.n = 0; ic.left = v >> 16 & 255; ic.nack = w.no_display || (v & 0xfe) != 0x78; ic.stop = false; ic.ready = w.cycles+1200; }
        return;
    case 0x40005428: if (!ic.left) ERR("too many bytes to the display"); ic.left--; ic.ready = w.cycles+1080; i2c_byte(v); return;
    case 0x4000541c: ic.nack = ic.stop = false; return;
    case 0x40005c00: case 0x40005c04: ep_write((a >> 2) & 1, v); return;
    case 0x40005c44: istr &= v | 0x801f; return;
    }
    R(a) = v;
}

// ---------------------------------------------------------------- the core
static void push(uint32_t v) { r[13] -= 4; write(r[13], v, 4); }
static uint32_t pop(void) { uint32_t v = read(r[13], 4); r[13] += 4; return v; }

static uint32_t add(uint32_t a, uint32_t b, uint32_t c, bool flags) {
    uint64_t u = (uint64_t)a+b+c; uint32_t s = u;
    if (flags) { N = s >> 31; Z = !s; C = u >> 32; V = (~(a ^ b) & (a ^ s)) >> 31; }
    return s;
}
static uint32_t nz(uint32_t v) { N = v >> 31; Z = !v; return v; }
static uint32_t shift(int op, uint32_t v, uint32_t n) {
    if (!n) return v;
    if (op == 0) { C = n <= 32 && (n == 32 ? v & 1 : v >> (32-n) & 1); return n < 32 ? v << n : 0; }
    if (op == 1) { C = n <= 32 && v >> (n-1) & 1; return n < 32 ? v >> n : 0; }
    if (op == 2) { if (n > 31) { C = v >> 31; return (int32_t)v >> 31; } C = v >> (n-1) & 1; return (int32_t)v >> n; }
    n &= 31; if (n) v = v >> n | v << (32-n);
    C = v >> 31; return v;
}
static void irq_enter(void) {
    uint32_t sp = r[13], align = sp & 4;
    r[13] = sp-align;
    push((uint32_t)N << 31 | Z << 30 | C << 29 | V << 28 | 1 << 24 | (align ? 1 << 9 : 0));
    push(r[15]); push(r[14]); push(r[12]);
    for (int i = 3; i >= 0; i--) push(r[i]);
    r[14] = 0xfffffff9; in_irq = true;
    r[15] = read(15*4, 4) & ~1u;
    w.cycles += 16;
}
static void irq_leave(void) {
    for (int i = 0; i < 4; i++) r[i] = pop();
    r[12] = pop(); r[14] = pop(); r[15] = pop();
    uint32_t x = pop();
    N = x >> 31; Z = x >> 30 & 1; C = x >> 29 & 1; V = x >> 28 & 1;
    if (x & 1 << 9) r[13] += 4;
    in_irq = false; w.cycles += 16;
}
static void jump(uint32_t t) {
    if (t == 0xfffffff9 && in_irq) { irq_leave(); return; }
    if (!(t & 1)) ERR("jump to ARM code at %08x", t);
    r[15] = t & ~1u;
    if (t == 0x1fffd001) { w.bootloader++; if (!(R(0x40010000) & 1)) ERR("boot memory not mapped"); }
    w.cycles += 2;
}

static void step(void) {
    uint32_t pc = r[15];
    if (pc >= 0x20000 && (pc < 0x08000000 || pc >= 0x08018000)) { ERR("running at %08x", pc); return; }
    uint16_t o = read(pc, 2);
    r[15] = pc+2; w.cycles++;
    uint32_t P = pc+4;
    int d = o & 7, s = o >> 3 & 7, m = o >> 6 & 7, D = o >> 8 & 7, i5 = o >> 6 & 31, i8 = o & 255;
    #define RD(n) ((n) == 15 ? P : r[n])
    switch (o >> 12) {
    case 0: case 1:
        if (o >> 11 == 3) { uint32_t b = o >> 10 & 1 ? m : r[m]; r[d] = o >> 9 & 1 ? add(r[s], ~b, 1, true) : add(r[s], b, 0, true); }
        else { int op = o >> 11 & 3; r[d] = nz(shift(op, r[s], op && !i5 ? 32 : i5)); }
        return;
    case 2: if (o >> 11 & 1) add(r[D], ~i8, 1, true); else r[D] = nz(i8); return;
    case 3: r[D] = o >> 11 & 1 ? add(r[D], ~i8, 1, true) : add(r[D], i8, 0, true); return;
    case 4:
        if (o >> 11 & 1) { r[D] = read((P & ~3u)+4*i8, 4); w.cycles++; return; }
        if (o >> 10 & 1) {
            int dn = d | (o >> 4 & 8), rm = o >> 3 & 15;
            switch (o >> 8 & 3) {
            case 0: if (dn == 15) jump((P+RD(rm)) | 1); else r[dn] = r[dn]+RD(rm); return;
            case 1: add(RD(dn), ~RD(rm), 1, true); return;
            case 2: if (dn == 15) jump(RD(rm) | 1); else r[dn] = RD(rm); return;
            case 3: { uint32_t t = RD(rm); if (o & 0x80) r[14] = r[15] | 1; jump(t); return; }
            }
        }
        switch (o >> 6 & 15) {
        case 0: r[d] = nz(r[d] & r[s]); return;
        case 1: r[d] = nz(r[d] ^ r[s]); return;
        case 2: r[d] = nz(shift(0, r[d], r[s] & 255)); return;
        case 3: r[d] = nz(shift(1, r[d], r[s] & 255)); return;
        case 4: r[d] = nz(shift(2, r[d], r[s] & 255)); return;
        case 5: r[d] = add(r[d], r[s], C, true); return;
        case 6: r[d] = add(r[d], ~r[s], C, true); return;
        case 7: r[d] = nz(shift(3, r[d], r[s] & 255)); return;
        case 8: nz(r[d] & r[s]); return;
        case 9: r[d] = add(0, ~r[s], 1, true); return;
        case 10: add(r[d], ~r[s], 1, true); return;
        case 11: add(r[d], r[s], 0, true); return;
        case 12: r[d] = nz(r[d] | r[s]); return;
        case 13: r[d] = nz(r[d]*r[s]); return;
        case 14: r[d] = nz(r[d] & ~r[s]); return;
        case 15: r[d] = nz(~r[s]); return;
        }
        return;
    case 5: {
        uint32_t a = r[s]+r[m]; w.cycles++;
        switch (o >> 9 & 7) {
        case 0: write(a, r[d], 4); return;
        case 1: write(a, r[d] & 0xffff, 2); return;
        case 2: write(a, r[d] & 0xff, 1); return;
        case 3: r[d] = (int8_t)read(a, 1); return;
        case 4: r[d] = read(a, 4); return;
        case 5: r[d] = read(a, 2); return;
        case 6: r[d] = read(a, 1); return;
        case 7: r[d] = (int16_t)read(a, 2); return;
        }
        return; }
    case 6: w.cycles++; if (o >> 11 & 1) r[d] = read(r[s]+4*i5, 4); else write(r[s]+4*i5, r[d], 4); return;
    case 7: w.cycles++; if (o >> 11 & 1) r[d] = read(r[s]+i5, 1); else write(r[s]+i5, r[d] & 255, 1); return;
    case 8: w.cycles++; if (o >> 11 & 1) r[d] = read(r[s]+2*i5, 2); else write(r[s]+2*i5, r[d] & 0xffff, 2); return;
    case 9: w.cycles++; if (o >> 11 & 1) r[D] = read(r[13]+4*i8, 4); else write(r[13]+4*i8, r[D], 4); return;
    case 10: r[D] = (o >> 11 & 1 ? r[13] : P & ~3u)+4*i8; return;
    case 11:
        if ((o & 0xff00) == 0xb000) { r[13] += o & 0x80 ? -4*(o & 127) : 4*(o & 127); if (r[13] < w.min_sp) w.min_sp = r[13]; return; }
        if ((o & 0xff00) == 0xb200) { r[d] = m == 0 ? (uint32_t)(int16_t)r[s] : m == 1 ? (uint32_t)(int8_t)r[s] : m == 2 ? r[s] & 0xffff : r[s] & 255; return; }
        if ((o & 0xfe00) == 0xb400) { if (o & 0x100) push(r[14]); for (int i = 7; i >= 0; i--) if (o >> i & 1) { push(r[i]); w.cycles++; } if (r[13] < w.min_sp) w.min_sp = r[13]; return; }
        if ((o & 0xfe00) == 0xbc00) { for (int i = 0; i < 8; i++) if (o >> i & 1) { r[i] = pop(); w.cycles++; } if (o & 0x100) jump(pop()); return; }
        if (o == 0xb672) { primask = 1; return; }
        if (o == 0xb662) { primask = 0; return; }
        if ((o & 0xffc0) == 0xba00) { r[d] = __builtin_bswap32(r[s]); return; }
        if ((o & 0xffc0) == 0xba40) { uint32_t v = r[s]; r[d] = (v & 0xff00ff) << 8 | (v >> 8 & 0xff00ff); return; }
        if (o == 0xbf00) return;
        break;
    case 12: {
        uint32_t a = r[D];
        for (int i = 0; i < 8; i++) if (o >> i & 1) { if (o >> 11 & 1) r[i] = read(a, 4); else write(a, r[i], 4); a += 4; w.cycles++; }
        if (!(o >> 11 & 1 && o >> D & 1)) r[D] = a;
        return; }
    case 13: {
        bool t = false;
        switch (o >> 9 & 7) { case 0: t = Z; break; case 1: t = C; break; case 2: t = N; break; case 3: t = V; break; case 4: t = C && !Z; break; case 5: t = N == V; break; case 6: t = !Z && N == V; break; case 7: ERR("trap"); return; }
        if (o >> 8 & 1) t = !t;
        if (t) { r[15] = P+2*(int8_t)i8; w.cycles += 2; }
        return; }
    case 14: if (o >> 11 & 1) break; r[15] = P+((int32_t)((uint32_t)o << 21) >> 20); w.cycles += 2; return;
    case 15: {
        uint16_t q = read(pc+2, 2); r[15] = pc+4;
        if ((o & 0xf800) == 0xf000 && (q & 0xd000) == 0xd000) {
            uint32_t S = o >> 10 & 1, i1 = !((q >> 13 & 1) ^ S), i2 = !((q >> 11 & 1) ^ S);
            uint32_t off = (S ? 0xff000000 : 0) | i1 << 23 | i2 << 22 | (o & 0x3ff) << 12 | (q & 0x7ff) << 1;
            r[14] = r[15] | 1; r[15] = P+off; w.cycles += 2;
            return;
        }
        if (o == 0xf3bf) return;                      // barriers
        break; }
    }
    ERR("instruction %04x", o);
}

void emu_load(const char *path) {
    memset(emu_flash, 0xff, sizeof emu_flash);
    FILE *f = fopen(path, "rb");
    if (!f || !fread(emu_flash, 1, 96*1024, f)) { printf("cannot read %s\n", path); exit(1); }
    fclose(f);
}

void emu_reset(void) {
    memset(regs, 0, sizeof regs); memset(gpio, 0, sizeof gpio); memset(odr, 0, sizeof odr); memset(syst, 0, sizeof syst);
    memset(&ic, 0, sizeof ic); ep[0] = ep[1] = istr = 0; keys = 0;
    R(0x40022010) = 0x80; gpio[0][0] = 0x28000000;
    primask = in_irq = irq_pending = 0; w.muted = true;
    r[13] = read(0, 4); if (!w.min_sp) w.min_sp = r[13]; r[15] = read(4, 4) & ~1u; r[14] = 0xffffffff;
}

void emu_run(double ms) {
    uint64_t end = w.cycles+(uint64_t)(ms*HZ/1000);
    int k = 0, resets = w.resets;
    while (w.cycles < end && !w.error[0] && !w.bootloader) {
        step();
        if (w.resets != resets) { resets = w.resets; emu_reset(); }
        if (!(++k & 63)) world();
        if (!(k & 4095)) host_poll();
        if ((syst[0] & 7) == 7 && w.cycles >= syst_next) {
            while (syst_next <= w.cycles) syst_next += syst[1]+1;                         // ticks missed during a flash erase are lost, as on the chip
            irq_pending = true;
        }
        if (irq_pending && !primask && !in_irq) { irq_pending = false; irq_enter(); }
    }
}
