// Start-up, pins, peripherals, automatic tuning and the main loop. Pin numbers follow hardware/gen/main_board.py.
#include "app.h"
#include "mcu.h"
#include "hw.h"

#define CPU 48000000
// port B: 0 GATE, 1 LED_OFF, 2 ACC, 10 BTN_LOAD, 11 SLIDE, 12 LED_LATCH, 8 TRIG, 9 REL.   port A: 4 DAC_CS, 8 UNMUTE
#define PIN(p, n, v) (BSRR(p) = 1u << ((n)+((v) ? 0 : 16)))

extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss, _estack;
static volatile uint32_t ticks;
static volatile bool tuning;
static volatile uint16_t adc[5];                      // pitch sense, TUNE, CV IN, 12 V, reference
static uint8_t din_in[64], din_at, din_out[128];
static uint8_t out_head, out_tail;
static uint16_t dac_now[2] = {0xffff, 0xffff};
__attribute__((section(".noinit"))) static uint32_t magic;
#define GO_UPDATE 0xb007b007
const uint8_t *flash_mem = (const uint8_t *)0x08018000;

static inline uint32_t millis(void) { return ticks/(TICK_HZ/1000); }
void lock(void) { __asm volatile("cpsid i"); }
void unlock(void) { __asm volatile("cpsie i"); }
static void wait_ms(uint32_t ms) { uint32_t t = ticks; while (ticks-t < ms*(TICK_HZ/1000)) ; }

// ---------------------------------------------------------------- flash
static void flash_begin(uint32_t mode) {
    while (FLASH_SR & 1) ;
    if (FLASH_CR & 0x80) { FLASH_KEYR = 0x45670123; FLASH_KEYR = 0xcdef89ab; }
    FLASH_CR = mode;
}
static void flash_end(void) { while (FLASH_SR & 1) ; FLASH_SR = 0x34; FLASH_CR = 0x80; }
void flash_erase(uint32_t at) { flash_begin(2); FLASH_AR = 0x08018000+at; FLASH_CR = 0x42; flash_end(); }
void flash_half(uint32_t at, uint16_t v) { flash_begin(1); REG16(0x08018000+at) = v; flash_end(); }

// ---------------------------------------------------------------- DAC, MIDI out, voice pins
static void dac(int ch, uint16_t code) {              // MCP4822: 4.096 V full scale, updates when CS rises
    if (dac_now[ch] == code) return;
    dac_now[ch] = code;
    PIN(GPIOA, 4, 0);
    SPI_DR(SPI1) = (ch ? 0x9000 : 0x1000) | code;
    while (!(SPI_SR(SPI1) & 2)) ;
    while (SPI_SR(SPI1) & 0x80) ;
    PIN(GPIOA, 4, 1);
}

void midi_out(uint8_t st, uint8_t a, uint8_t b) {
    int n = st >= 0xf8 ? 1 : 3;
    usb_send(n == 1 ? 0x0f | st << 8 : st >> 4 | st << 8 | a << 16 | (uint32_t)b << 24);
    uint8_t d[3] = {st, a, b};
    if (((out_tail-out_head-1) & 127) < n) return;
    for (int i = 0; i < n; i++) { din_out[out_head] = d[i]; out_head = (out_head+1) & 127; }
}

static void pins(void) {                              // all at the same instant, so charge and release never overlap
    uint32_t on = vout.gate_out | vout.acc << 2 | vout.trig << 8 | vout.rel << 9 | vout.slide << 11;
    BSRR(GPIOB) = on | (~on & 0x0b05) << 16;
}

static int reference(void) { return adc[4] ? adc[4] : 1; }                // the chip knows what this reads at exactly 3.3 V

static int knob(void) {                               // TUNE: +-1 octave, with a dead spot in the middle
    static int slow, now;
    slow += (adc[1]*16-slow)/64;
    int v = slow/16-2048, a = v < 0 ? -v : v;
    a = a < 60 ? 0 : (a-60)*4800/(2048-60-40);
    if (a > 4800) a = 4800;
    if (v < 0) a = -a;
    if (a-now > 8 || now-a > 8 || !a) now = a;        // 2 cents of hold, so it can't dither
    return now;
}

void SysTick_Handler(void) {
    ticks++;
    usb_poll();
    while (din_at != 64-DMA_CNDTR(3)) { midi_byte(SRC_DIN, din_in[din_at]); din_at = (din_at+1) & 63; }
    if (USART1_ISR & 0x0f) USART1_ICR = 0x0f;
    if (out_head != out_tail && USART1_ISR & 0x80) { USART1_TDR = din_out[out_tail]; out_tail = (out_tail+1) & 127; }
    if (tuning) return;
    static int cv;
    cv += (adc[2]*8*(int)VREFINT_CAL/reference()-cv)/4;
    app_cv(cv, !(IDR(GPIOB) >> 3 & 1));
    app_tick();
    voice_tick(adc[0], knob());
    dac(0, vout.dac_a);
    dac(1, ui_cv_test() ? cv_code(4*4800) : vout.dac_b);
    pins();
}

// ---------------------------------------------------------------- buttons and lights share one 48-bit transfer
static uint64_t panel(uint64_t lights) {
    PIN(GPIOB, 10, 0); PIN(GPIOB, 10, 0); PIN(GPIOB, 10, 1);              // copy the buttons into the shift registers
    uint64_t in = 0;
    for (int part = 2; part >= 0; part--) {
        SPI_DR(SPI2) = (uint16_t)(lights >> 16*part);
        while (!(SPI_SR(SPI2) & 1)) ;
        in = in << 16 | SPI_DR(SPI2);
    }
    PIN(GPIOB, 12, 1); PIN(GPIOB, 12, 1); PIN(GPIOB, 12, 0);
    return ~(__builtin_bswap64(in) >> 16) & 0x1fff1fffffff;
}

// ---------------------------------------------------------------- display: SSD1306, 128 x 32
static bool display_ok = true;

static bool i2c(uint8_t kind, const uint8_t *p, int n) {
    if (!display_ok) return false;
    uint32_t t = ticks;
    I2C1_ICR = 0x3f38;
    I2C1_CR2 = (0x3c << 1) | (n+1) << 16 | 1 << 25 | 1 << 13;             // address, count, stop when done, start
    for (int i = -1; i < n; i++) {
        while (!(I2C1_ISR & 2)) if (I2C1_ISR & 0x10 || ticks-t > TICK_HZ/50) { display_ok = false; return false; }
        I2C1_TXDR = i < 0 ? kind : p[i];
    }
    while (!(I2C1_ISR & 0x20)) if (ticks-t > TICK_HZ/50) { display_ok = false; return false; }
    return true;
}

static void display_way(void) {
    uint8_t c[] = {set.flip ? 0xa0 : 0xa1, set.flip ? 0xc0 : 0xc8};
    i2c(0, c, sizeof c);
}

static void display_init(void) {
    static const uint8_t c[] = {0xae, 0xd5, 0x80, 0xa8, 31, 0xd3, 0, 0x40, 0x8d, 0x14, 0x20, 0, 0xda, 0x02, 0x81, 0x8f, 0xd9, 0xf1, 0xdb, 0x40, 0xa4, 0xa6};
    display_ok = true;
    i2c(0, c, sizeof c);
    display_way();
}

static void display(void) {                           // one changed quarter of the screen per call
    static uint8_t fb[512], shown[512], row = 255, flip;
    static bool on;
    if (row == 255) { memset(shown, 0xff, sizeof shown); row = 0; flip = set.flip; }
    if (flip != set.flip) { flip = set.flip; display_way(); memset(shown, 0xff, sizeof shown); }
    if (row == 0) { ui_draw(fb); }
    if (memcmp(fb+128*row, shown+128*row, 128)) {
        uint8_t at[] = {0x21, 0, 127, 0x22, row, row};
        if (i2c(0, at, sizeof at) && i2c(0x40, fb+128*row, 128)) memcpy(shown+128*row, fb+128*row, 128);
    }
    row = (row+1) & 3;
    if (!on && row == 0) { uint8_t c = 0xaf; on = true; i2c(0, &c, 1); }
}

static void show(const char *a, const char *b) {      // straight to the screen, for jobs that hold up the main loop
    uint8_t fb[512];
    memset(fb, 0, sizeof fb);
    draw_text(fb, 0, 0, a, false);
    draw_text(fb, 0, 2, b, true);
    uint8_t at[] = {0x21, 0, 127, 0x22, 0, 3};
    static const uint8_t on = 0xaf;
    if (i2c(0, at, sizeof at)) for (int r = 0; r < 4; r++) i2c(0x40, fb+128*r, 128);
    i2c(0, &on, 1);
}

// ---------------------------------------------------------------- automatic tuning
static bool edge(uint32_t *at) {                      // time of the oscillator's next falling edge
    uint32_t t = ticks;
    while (!(TIM_SR(TIM2) & 2)) if (ticks-t > TICK_HZ/8) return false;
    *at = TIM_CCR1(TIM2);                             // reading it clears the flag
    return true;
}

static bool measure(int code, int *qc, int *sense) {
    dac(0, code);
    wait_ms(12);
    uint32_t a, b, n = 0;
    (void)TIM_CCR1(TIM2);
    if (!edge(&a) || !edge(&a)) return false;
    do { if (!edge(&b)) return false; n++; } while (n < 2 || b-a < CPU/25);               // at least 40 ms
    *qc = tune_from_ticks(b-a, n, CPU);
    int s = 0;
    for (int i = 0; i < 16; i++) { s += adc[0]; wait_ms(1); }
    *sense = (s+8)/16;
    return true;
}

static bool auto_tune(void) {
    Tune t = tune;
    int qc, sense;
    bool ok = true;
    lock(); if (seq.playing) app_stop(); seq_live_clear(); unlock();
    wait_ms(20);
    tuning = true;
    PIN(GPIOA, 8, 0);                                 // mute
    PIN(GPIOB, 0, 0); PIN(GPIOB, 8, 0); PIN(GPIOB, 11, 0); PIN(GPIOB, 9, 1);
    for (int i = 0; ok && i < TUNE_N; i++) {
        ok = measure(i < 16 ? 256*i : 4095, &qc, &sense);
        t.qc[i] = i < 16 ? qc : qc+(qc-t.qc[15])/255;                     // the last point is one code short of 4096
    }
    if (ok) ok = measure(512, &qc, &sense);
    t.adc_lo = sense;
    if (ok) ok = measure(3584, &qc, &sense);
    t.adc_hi = sense;
    ok = ok && tune_ok(&t);
    if (ok) { tune = t; store_dirty(ID_TUNE); }
    dac(0, vout.dac_a);
    wait_ms(10);
    tuning = false;
    PIN(GPIOA, 8, 1);
    return ok;
}

static bool cv_cal(void) {                            // a cable joins CV OUT to CV IN
    int r[2];
    tuning = true;
    for (int i = 0; i < 2; i++) {
        dac(1, i ? cv_code(4*4800) : 0);
        wait_ms(50);
        int s = 0;
        for (int k = 0; k < 64; k++) { s += adc[2]*(int)VREFINT_CAL/reference(); wait_ms(1); }
        r[i] = s/8;
    }
    tuning = false;
    if (r[0] > 200 || r[1]-r[0] < 1587*8*95/100 || r[1]-r[0] > 1587*8*105/100) return false;
    set.cvin_zero = r[0]; set.cvin_full = r[1];
    store_dirty(ID_SETTINGS);
    return true;
}

// ---------------------------------------------------------------- start-up
static void start_clocks(void) {
    FLASH_ACR = 0x11;                                 // one wait state and prefetch, needed at 48 MHz
    RCC_CR2 |= 1 << 16;
    while (!(RCC_CR2 & 1 << 17)) ;
    RCC_CFGR = 3;                                     // run from the 48 MHz oscillator that USB keeps in step
    while ((RCC_CFGR & 0xc) != 0xc) ;
    RCC_AHBENR |= 1 << 17 | 1 << 18 | 1;              // ports A and B, DMA
    RCC_APB2ENR |= 1 | 1 << 9 | 1 << 12 | 1 << 14;    // SYSCFG, ADC, SPI1, USART1
    RCC_APB1ENR |= 3 | 1 << 14 | 1 << 21 | 1 << 23 | 1 << 27;             // TIM2, TIM3, SPI2, I2C1, USB, CRS
    CRS_CR |= 0x60;
}

static void start_pins(void) {
    BSRR(GPIOA) = 1 << 4 | 1u << (8+16);
    BSRR(GPIOB) = 1 << 1 | 1 << 9 | 1 << 10 | 1u << 16 | 1u << 18 | 1u << 27 | 1u << 24 | 1u << 28;
    // A: 0-3 analog, 4 output, 5 7 SPI1, 8 output, 9 10 MIDI, 11 12 USB, 13 14 debug, 15 oscillator
    AFR(GPIOA, 1) = 0x20000110;
    MODER(GPIOA) = 0xa829b9ff;
    // B: 0-2 outputs, 3 gate in, 4 5 encoder, 6 7 display, 8-12 outputs, 13-15 SPI2
    OTYPER(GPIOB) = 0xc0;
    AFR(GPIOB, 0) = 0x11110000;
    MODER(GPIOB) = 0xa955aa15;
}

static void start_peripherals(void) {
    SPI_CR2(SPI1) = 0xf00;
    SPI_CR1(SPI1) = 0x0354;                           // 16 bits at 6 MHz
    SPI_CR2(SPI2) = 0xf00;
    SPI_CR1(SPI2) = 0x0364;                           // 16 bits at 1.5 MHz
    TIM_ARR(TIM2) = 0xffffffff;
    TIM_CCMR1(TIM2) = 0x31;                           // capture on channel 1, ignoring anything shorter than 8 clocks
    TIM_CCER(TIM2) = 3;                               // falling edges
    TIM_CR1(TIM2) = 1;
    TIM_CCMR1(TIM3) = 0xf1f1;                         // quadrature encoder with the longest filter
    TIM_SMCR(TIM3) = 3;
    TIM_ARR(TIM3) = 0xffff;
    TIM_CR1(TIM3) = 0x201;
    I2C1_TIMINGR = 0x00310309;                        // 400 kHz from 8 MHz
    I2C1_CR1 = 1;
    USART1_BRR = CPU/31250;
    USART1_CR3 = 1 << 6;
    DMA_CPAR(3) = USART1_RDR; DMA_CMAR(3) = (uint32_t)din_in; DMA_CNDTR(3) = 64; DMA_CCR(3) = 0xa1;
    USART1_CR1 = 0xd;
    ADC_CFGR2 = 2u << 30;                             // 12 MHz
    ADC_CR = 1u << 31;                                // calibrate
    while (ADC_CR & 1u << 31) ;
    ADC_CCR = 1 << 22;
    ADC_CHSELR = 0x2000f;
    ADC_SMPR = 7;
    for (volatile int i = 0; i < 100; i++) ;
    do ADC_CR |= 1; while (!(ADC_ISR & 1));
    DMA_CPAR(1) = 0x40012440; DMA_CMAR(1) = (uint32_t)adc; DMA_CNDTR(1) = 5; DMA_CCR(1) = 0x5a1;
    ADC_CFGR1 = 1 << 13 | 1 << 12 | 3;                // over and over, by DMA
    ADC_CR |= 4;
}

int main(void) {
    start_clocks();
    start_pins();
    settings_default();
    seq_init();
    tune_default(&tune);
    store_load();
    if (set.cur < PATTERNS) seq.cur = set.cur;
    if (set.clock > 3 || set.channel > 16 || set.tempo < 200 || set.tempo > 3000) settings_default();
    start_peripherals();
    tuning = true;
    SYST_RVR = CPU/TICK_HZ-1; SYST_CVR = 0; SYST_CSR = 7;
    panel(0); panel(0);
    PIN(GPIOB, 1, 0);                                 // lights on, all dark so far
    usb_init();
    wait_ms(300);                                     // the 12 V supply and the references settle
    display_init();
    show("PARASYNTH ONE", "TUNING");
    bool v12 = adc[3]*(int)VREFINT_CAL/reference() > 2400;                // above about 10.7 V
    if (!auto_tune()) ui_message(v12 ? "TUNE FAIL" : "NO 12 VOLT");       // the last good table, or the calculated one, stays in use

    uint16_t knob_at = TIM_CNT(TIM3);
    uint32_t last = millis(), drawn = 0, loud = 0;
    for (;;) {
        uint32_t ms = millis();
        if (ms != last) {
            last = ms;
            lock(); uint64_t l = ui_lights(); unlock();
            uint64_t raw = panel(l);
            int turn = (int16_t)((uint16_t)TIM_CNT(TIM3)-knob_at)/4;      // four counts a click
            knob_at += turn*4;
            lock(); ui_scan(raw, set.knob_rev ? -turn : turn, ms); unlock();
            if (seq.playing || vout.gate || vout.gate_out) loud = ms;
            store_poll(ms, ms-loud > 3000);
        }
        if (ms-drawn >= 8) { drawn = ms; display(); }
        switch (ui_request()) {
        case DO_TUNE: show("PARASYNTH ONE", "TUNING"); ui_message(auto_tune() ? "TUNED" : "TUNE FAIL"); break;
        case DO_CVCAL: ui_message(cv_cal() ? "CV IN OK" : "CAL FAILED"); break;
        case DO_UPDATE:
            show("USB UPDATE", "WAITING");
            magic = GO_UPDATE;
            SCB_AIRCR = 0x05fa0004;
            for (;;) ;
        }
    }
}

// ---------------------------------------------------------------- vectors
static void Default_Handler(void) { for (;;) ; }

__attribute__((naked, noreturn)) static void run_bootloader(void) {       // the chip's own USB loader
    __asm volatile("ldr r0, =0x1fffc800\n ldr r1, [r0]\n mov sp, r1\n ldr r0, [r0, #4]\n bx r0\n .ltorg");
}

__attribute__((noreturn)) void Reset_Handler(void) {
    if (magic == GO_UPDATE) {
        magic = 0;
        RCC_APB2ENR |= 1;
        SYSCFG_CFGR1 = 1;                             // its vectors go to address 0
        run_bootloader();
    }
    magic = 0;
    uint32_t *s = &_sidata;
    for (uint32_t *d = &_sdata; d < &_edata; ) *d++ = *s++;
    for (uint32_t *d = &_sbss; d < &_ebss; ) *d++ = 0;
    main();
    for (;;) ;
}

__attribute__((section(".vectors"), used)) static void (*const vectors[48])(void) = {
    (void (*)(void))&_estack, Reset_Handler, Default_Handler, Default_Handler, 0, 0, 0, 0, 0, 0, 0, Default_Handler, 0, 0, Default_Handler, SysTick_Handler,
    [16 ... 47] = Default_Handler};
