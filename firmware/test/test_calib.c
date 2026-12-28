// Host test of calib.h: pin model from the resistor values, random threshold, noise, live traffic. cc -O2 -o t test_calib.c && ./t
#include <stdio.h>
#include <stdlib.h>
#include "../src/calib.h"
typedef struct { double vth, dom, vd, noise; } bus;
static int pin(void *p, int code) {
    bus *b = p; int hi = 0;
    for (int i = 0; i < 2000; i++) {
        double vd = (rand() < b->dom * RAND_MAX) ? b->vd : 0, n = b->noise * (2.0 * rand() / RAND_MAX - 1);
        double v = (vd * CAL_RB + code * 3.3 / 256 * CAL_RA) / (CAL_RA + CAL_RB);
        hi += v + n > b->vth;
    }
    return hi / 2;
}
int main(void) {
    int bad = 0, n = 0; double lo = 9, hi = 0;
    for (int k = 0; k < 1500; k++) {
        bus b = {0.9 + 0.9 * rand() / RAND_MAX, 0.8 * rand() / RAND_MAX, 1.5 + 1.5 * rand() / RAND_MAX, 0.02 * rand() / RAND_MAX};
        int c = can_calibrate(pin, &b); n++;
        if (c < 0) { bad++; printf("refused vth %.2f\n", b.vth); continue; }
        double trip = (b.vth * (CAL_RA + CAL_RB) - c * 3.3 / 256 * CAL_RA) / CAL_RB;   // bus volts where the pin flips
        if (trip < lo) lo = trip; if (trip > hi) hi = trip;
        if (trip < 0.5 || trip > 0.9) { bad++; printf("trip %.3f vth %.2f dom %.2f\n", trip, b.vth, b.dom); }
    }
    printf("%d buses, trip point %.3f..%.3f V (ISO window 0.5-0.9), bad %d\n", n, lo, hi, bad);
    bus dead = {2.5, 0, 2, 0}, stuck = {1.4, 1, 2.2, 0};
    int a = can_calibrate(pin, &dead), s = can_calibrate(pin, &stuck);
    printf("unreachable threshold -> %d (want -1), bus stuck dominant -> %d (want -2)\n", a, s);
    int slip = 0, tot = 0, readable = 0;
    for (double v = 0.9; v <= 1.8; v += 0.02) for (double d = 1.5; d <= 3; d += 0.1) {
        bus b = {v, 1, d, 0}; int c = can_calibrate(pin, &b); tot++;
        if (c >= 0) { slip++; readable += pin(&b, c) > 500; }      // would it read the stuck bus as dominant?
    }
    printf("stuck bus, all chips: %d of %d slip past; of those %d would look normal\n", slip, tot, readable);
    return bad || a != CAL_ERR_LOW || s != CAL_ERR_HIGH;
}
