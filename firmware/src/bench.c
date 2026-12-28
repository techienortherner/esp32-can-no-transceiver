// Bench checks. They drive the bus for milliseconds at a time: never run them on a bus anyone depends on.
#ifdef BENCH
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "cannox.h"
#include "esp_random.h"
#include "esp_rom_sys.h"

static void drive(gpio_num_t p, int v)                           // -1 = let go
{
    gpio_reset_pin(p); gpio_set_pull_mode(p, GPIO_FLOATING);
    if (v < 0) { gpio_set_direction(p, GPIO_MODE_INPUT); return; }
    gpio_set_level(p, v); gpio_set_direction(p, GPIO_MODE_OUTPUT);
}
// Drive one end of the network hard, read the other. Compare with the table in the README.
void bench_wiring(void)
{
    static const struct { signed char dac, tx; const char *what; int lo, hi; } T[] = {
        {0, 0, "both low", 0, 200}, {1, 0, "DAC pin high (3.3k, 4.7k, 120R)", 1750, 2150}, {-1, 1, "TX pin high (15R, diode, 4.7k)", 1500, 2600}};
    for (int i = 0; i < 3; i++) {
        drive(PIN_DAC, T[i].dac); drive(PIN_TX, T[i].tx);
        int v = cannox_mv(1, RX_ADC1);
        drive(PIN_TX, 0);
        printf("BENCH %-32s RX pin %4d mV  %s\n", T[i].what, v, v >= T[i].lo && v <= T[i].hi ? "ok" : "CHECK WIRING");
    }
    for (int i = 0; i < 2; i++) {                                // a pin that cannot pull itself high is shorted
        gpio_num_t p = i ? PIN_TX : PIN_DAC;
        gpio_reset_pin(p); gpio_set_level(p, 1); gpio_set_direction(p, GPIO_MODE_INPUT_OUTPUT);
        esp_rom_delay_us(300);
        printf("BENCH GPIO%d can go high: %s\n", p, gpio_get_level(p) ? "ok" : "NO, SHORTED");
        drive(p, i ? 0 : -1);
    }
    cannox_rx_digital();
}
// Frames go out of PIN_TX, through the real parts and back in on PIN_RX. The controller checks every bit it sends.
static int loop_frames(int kbit, int code, int n)
{
    cannox_set_dac(code);
    esp_rom_delay_us(200);
    if (cannox_start(kbit, TWAI_MODE_NO_ACK) != ESP_OK) return -1;
    int good = 0;
    for (int i = 0; i < n; i++) {
        twai_message_t m = {.extd = 1, .self = 1, .ss = 1, .identifier = esp_random() & 0x1FFFFFFF, .data_length_code = 8}, r = {0};
        esp_fill_random(m.data, 8);
        if (i % 4 == 0) memset(m.data, i % 8 ? 0xFF : 0, 8);     // worst cases for bit stuffing
        if (twai_transmit(&m, pdMS_TO_TICKS(20)) != ESP_OK) break;
        if (twai_receive(&r, pdMS_TO_TICKS(20)) == ESP_OK && r.identifier == m.identifier && !memcmp(r.data, m.data, 8)) good++;
    }
    cannox_stop();
    cannox_rx_digital();
    return good;
}
void bench_run(int cal)
{
    static const int K[] = {125, 250, 500, 1000};
    printf("LOOP wrong trip point on purpose (must be 0): %d/20\n", loop_frames(250, 0, 20));
    for (int i = 0; i < 4; i++) printf("LOOP %d kbit: %d/1000 frames back intact\n", K[i], loop_frames(K[i], cal, 1000));
    printf("LOOP 250 kbit, DAC codes that work:");
    for (int c = 100; c < 256; c += 5) if (loop_frames(250, c, 10) == 10) printf(" %d", c);
    printf("\nLOOP done\n");
}
#endif
