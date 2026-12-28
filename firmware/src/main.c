// Example: sends 18FFA080 twice a second, prints everything it hears, and answers 18EF80F9 on 18EFF980 with the data inverted.
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_task_wdt.h"
#include "cannox.h"

#define KBIT 250

void app_main(void)
{
    cannox_init();
    int code;
    while ((code = cannox_calibrate()) < 0) vTaskDelay(pdMS_TO_TICKS(1000));      // stays off the bus until it can hear it
#ifdef BENCH
    bench_run(code);
    for (;;) vTaskDelay(1000);
#endif
    ESP_ERROR_CHECK(cannox_start(KBIT, TWAI_MODE_NORMAL));
    cannox_guard();
    printf("CAN up %dk\n", KBIT);
    uint32_t n = 0;
    TickType_t last = xTaskGetTickCount();
    for (;;) {
        esp_task_wdt_reset();
        twai_message_t m = {0};      // twai_receive() leaves ss/self unset: garbage there turns the echo into a self-test frame
        if (twai_receive(&m, pdMS_TO_TICKS(20)) == ESP_OK) {
            printf("RX %08lX [%d]", (unsigned long)m.identifier, m.data_length_code);
            for (int i = 0; i < m.data_length_code && i < 8; i++) printf(" %02X", m.data[i]);
            printf("\n");
            if (m.extd && m.identifier == 0x18EF80F9) {
                m.identifier = 0x18EFF980;
                for (int i = 0; i < 8; i++) m.data[i] ^= 0xFF;
                esp_err_t e = twai_transmit(&m, pdMS_TO_TICKS(50));
                if (e != ESP_OK) printf("TX echo error %s\n", esp_err_to_name(e));
            }
        }
        if (xTaskGetTickCount() - last >= pdMS_TO_TICKS(500)) {
            last = xTaskGetTickCount();
            twai_status_info_t s;
            twai_get_status_info(&s);
            if (s.state == TWAI_STATE_BUS_OFF) { printf("bus-off, recovering\n"); twai_initiate_recovery(); }
            else if (s.state == TWAI_STATE_STOPPED) twai_start();
            else {
                twai_message_t h = {.extd = 1, .identifier = 0x18FFA080, .data_length_code = 8};
                memcpy(h.data, &n, 4); memcpy(h.data + 4, "NOXC", 4); n++;
                twai_transmit(&h, 0);
            }
        }
    }
}
