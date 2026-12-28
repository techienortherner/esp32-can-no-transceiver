// CAN on an ESP32 with no transceiver: one diode, a few resistors, ESP32 ground tied to CANL. Circuit: docs/schematic.svg
#pragma once
#include <stdbool.h>
#include "esp_err.h"
#include "driver/gpio.h"
#include "driver/twai.h"

#define PIN_TX   GPIO_NUM_27
#define PIN_RX   GPIO_NUM_32      // must be an ADC1 pin: the wiring report measures it
#define RX_ADC1  4                // ADC1 channel of PIN_RX
#define PIN_DAC  GPIO_NUM_26      // or GPIO_NUM_25 with DAC_CHAN_0 and ADC2 channel 8
#define DAC_CH   DAC_CHAN_1
#define DAC_ADC2 9
#define TX_ADC2  7                // ADC2 channel of PIN_TX
#define PIN_PARK GPIO_NUM_4       // leave unconnected, see cannox_start()

// Holds the bus recessive. Call first thing.
void cannox_init(void);
// Sets the receive trip point. The bus must be connected and terminated. Returns the DAC code, or CAL_ERR_* (calib.h).
int cannox_calibrate(void);
// Installs and starts the TWAI driver at 125, 250, 500 or 1000 kbit/s. After this use the normal twai_*() calls.
esp_err_t cannox_start(int kbit, twai_mode_t mode);
void cannox_stop(void);
// Call from the task that runs CAN, after cannox_start(); then call esp_task_wdt_reset() in its loop at least once a second.
// Any crash or hang now ends in a reset, and a TX pin stuck high is let go within about 10 ms. In reset the 10k holds the bus free.
void cannox_guard(void);

#ifndef VIRTUAL_ESP32
void cannox_set_dac(int code);
int cannox_mv(int adc_unit, int channel);     // averaged millivolts; about 142 means zero
void cannox_rx_digital(void);                 // give PIN_RX back to the digital input after an ADC reading
void bench_run(int cal_code);
void bench_wiring(void);
#endif
