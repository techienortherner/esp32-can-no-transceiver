#include <stdio.h>
#include "cannox.h"
#include "calib.h"
#include "esp_rom_gpio.h"
#include "esp_rom_sys.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "soc/gpio_sig_map.h"
#ifndef VIRTUAL_ESP32
#include "driver/dac_oneshot.h"
#include "driver/rtc_io.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_adc/adc_cali_scheme.h"

static dac_oneshot_handle_t dac;
static adc_oneshot_unit_handle_t adc[2];
static adc_cali_handle_t cali[2];

void cannox_set_dac(int code) { dac_oneshot_output_voltage(dac, code); }

int cannox_mv(int unit, int ch)
{
    adc_oneshot_chan_cfg_t c = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    adc_oneshot_config_channel(adc[unit - 1], ch, &c);           // note: this also switches off the pin's pulls
    esp_rom_delay_us(500);
    int sum = 0, r = 0, v = 0;
    for (int i = 0; i < 64; i++) { adc_oneshot_read(adc[unit - 1], ch, &r); sum += r; }
    adc_cali_raw_to_voltage(cali[unit - 1], sum / 64, &v);
    return v;
}
void cannox_rx_digital(void)
{
    rtc_gpio_deinit(PIN_RX);
    gpio_set_direction(PIN_RX, GPIO_MODE_INPUT);
    gpio_set_pull_mode(PIN_RX, GPIO_FLOATING);
    esp_rom_delay_us(200);
}
static int pct_high(void *ctx, int code)                         // per-mille of samples reading high, see calib.h
{
    cannox_set_dac(code);
    esp_rom_delay_us(20);
    int hi = 0;
    for (int i = 0; i < 4000; i++) { hi += gpio_get_level(PIN_RX); esp_rom_delay_us(1); }
    return hi / 4;
}
#endif

static void tx_idle(void)
{
#ifndef VIRTUAL_ESP32
    rtc_gpio_deinit(PIN_TX);
#endif
    gpio_set_level(PIN_TX, 0);                                   // low = recessive; set before the pin becomes an output
    gpio_set_pull_mode(PIN_TX, GPIO_FLOATING);
    gpio_set_direction(PIN_TX, GPIO_MODE_INPUT_OUTPUT);          // input too, so the guard can see the pin
    gpio_set_drive_capability(PIN_TX, GPIO_DRIVE_CAP_3);
}

void cannox_init(void)
{
    tx_idle();
    gpio_set_direction(PIN_RX, GPIO_MODE_INPUT);
    gpio_set_pull_mode(PIN_RX, GPIO_FLOATING);
#ifndef VIRTUAL_ESP32
    for (int i = 0; i < 2; i++) {
        adc_oneshot_unit_init_cfg_t u = {.unit_id = i ? ADC_UNIT_2 : ADC_UNIT_1};
        ESP_ERROR_CHECK(adc_oneshot_new_unit(&u, &adc[i]));
        adc_cali_line_fitting_config_t k = {.unit_id = u.unit_id, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
        ESP_ERROR_CHECK(adc_cali_create_scheme_line_fitting(&k, &cali[i]));
    }
#ifdef BENCH
    bench_wiring();                                              // before the DAC takes its pin
    tx_idle();
#endif
    dac_oneshot_config_t c = {.chan_id = DAC_CH};
    ESP_ERROR_CHECK(dac_oneshot_new_channel(&c, &dac));
#endif
}

int cannox_calibrate(void)
{
#ifdef VIRTUAL_ESP32
    printf("CAL skipped (virtual ESP32 has no DAC)\n");
    return 0;
#else
    int v[3];
    for (int i = 0; i < 3; i++) { cannox_set_dac(i == 2 ? 255 : i * 128); v[i] = cannox_mv(1, RX_ADC1); }
    cannox_rx_digital();
    printf("RX pin %d / %d / %d mV at DAC 0 / 128 / 255\n", v[0], v[1], v[2]);
    int code = can_calibrate(pct_high, NULL);
    if (code < 0) {
        printf("CAL FAILED %d: %s\n", code, code == CAL_ERR_LOW ? "RX pin never goes high" : "bus stuck dominant or wires swapped");
        return code;
    }
    cannox_set_dac(code);
    printf("CAL ok, DAC code %d\n", code);
    if (v[2] > 2500) printf("WARNING: no 120 ohm seen between CANH and CANL. Connect the bus, then restart to calibrate again.\n");
    return code;
#endif
}

esp_err_t cannox_start(int kbit, twai_mode_t mode)
{
    // The driver first wires TX up non-inverted, which would hold the bus dominant. So it gets a spare pin, and the real one is
    // connected afterwards, inverted: here a HIGH pin is a dominant bit, for both TX and RX.
    twai_general_config_t g = TWAI_GENERAL_CONFIG_DEFAULT(PIN_PARK, PIN_RX, mode);
    twai_timing_config_t t125 = TWAI_TIMING_CONFIG_125KBITS(), t250 = TWAI_TIMING_CONFIG_250KBITS();
    twai_timing_config_t t500 = TWAI_TIMING_CONFIG_500KBITS(), t1m = TWAI_TIMING_CONFIG_1MBITS();
    const twai_timing_config_t *t = kbit == 125 ? &t125 : kbit == 250 ? &t250 : kbit == 500 ? &t500 : kbit == 1000 ? &t1m : NULL;
    if (!t) return ESP_ERR_INVALID_ARG;
    twai_filter_config_t f = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    esp_err_t e = twai_driver_install(&g, t, &f);
    if (e != ESP_OK) return e;
    esp_rom_gpio_connect_in_signal(PIN_RX, TWAI_RX_IDX, true);
    esp_rom_gpio_connect_out_signal(PIN_TX, TWAI_TX_IDX, true, false);
    return twai_start();
}
void cannox_stop(void)
{
    twai_stop();
    twai_driver_uninstall();
    gpio_reset_pin(PIN_TX);
    tx_idle();
}

// CAN never has more than 12 dominant bits in a row (96 us at 125k). This looks at our own TX pin, which the diode shields from other
// nodes, so high for 150 us without a break means it is stuck.
static void stuck_check(void *arg)
{
    for (int i = 0; i < 150; i++) { if (!gpio_get_level(PIN_TX)) return; esp_rom_delay_us(1); }
    gpio_reset_pin(PIN_TX);                                      // disconnects it from the CAN controller as well
    tx_idle();
    esp_rom_printf("TX pin was stuck high: released, restarting\n");
    esp_restart();
}
void cannox_guard(void)
{
    // ESP-IDF's task watchdog only prints a warning by default. Make it reset the chip, and watch both cores and this task.
    esp_task_wdt_config_t w = {.timeout_ms = 1000, .idle_core_mask = 3, .trigger_panic = true};
    ESP_ERROR_CHECK(esp_task_wdt_reconfigure(&w));
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    esp_timer_handle_t t;
    esp_timer_create_args_t a = {.callback = stuck_check, .name = "can_stuck"};
    ESP_ERROR_CHECK(esp_timer_create(&a, &t));
    ESP_ERROR_CHECK(esp_timer_start_periodic(t, 10000));
}
