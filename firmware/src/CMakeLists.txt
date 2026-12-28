idf_component_register(SRCS "main.c" "cannox.c" "bench.c" INCLUDE_DIRS "."
    REQUIRES driver esp_driver_gpio esp_driver_dac esp_adc esp_rom esp_timer)
