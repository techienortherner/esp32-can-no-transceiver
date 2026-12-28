// Receive threshold calibration - plain C so the host test runs the very same code.
// Pin = bus through Ra + DAC through Rb. The code where the pin flips while the bus is RECESSIVE cancels
// out this chip's own (unspecified) input threshold; stepping down CAL_STEP codes puts the trip at 0.7 V of bus.
#pragma once
#include <stdint.h>
#define CAL_RA 4700
#define CAL_RB 3300
#define CAL_TRIP_MV 700
#define CAL_VDD_MV 3300
#define CAL_STEP ((CAL_TRIP_MV * CAL_RB / CAL_RA * 256 + CAL_VDD_MV / 2) / CAL_VDD_MV)
// Lowest believable flip code: a pin threshold of 0.8 V. Below it the bus itself is lifting the pin.
#define CAL_MIN_FLIP (800 * (CAL_RA + CAL_RB) / CAL_RA * 256 / CAL_VDD_MV)
#define CAL_ERR_LOW  (-1)   // pin never reads high even at full DAC: threshold out of reach, or not wired
// A stuck bus can still slip past when this chip's threshold is high; then our own bits read back wrong and TWAI goes bus-off.
#define CAL_ERR_HIGH (-2)   // pin high at any DAC code: bus dominant/shorted, or CANH/CANL swapped
// pct_high(ctx, code): set DAC, sample the pin a few thousand times, return per-mille of samples reading high.
// Live traffic is fine: bit stuffing guarantees recessive time, so "always high" can only mean recessive is high too.
typedef int (*pct_high_fn)(void *ctx, int code);
static inline int can_calibrate(pct_high_fn f, void *ctx)
{
    if (f(ctx, 255) < 990) return CAL_ERR_LOW;
    int c = 254;
    while (c >= 0 && f(ctx, c) >= 990) c--;
    if (c < CAL_MIN_FLIP) return CAL_ERR_HIGH;
    return c - CAL_STEP;
}
