# CAN on an ESP32 with no transceiver chip

One diode, a few resistors, and the ESP32's own CAN controller.

![Schematic](docs/schematic.svg)

**Status:** one board built. It sent itself 1000 random frames at each of 125k, 250k, 500k and 1 Mbit through the real parts, and all
4000 came back intact. **It has not been connected to another CAN node yet**, so acknowledging, arbitration and hearing a normal
transceiver are only proven in simulation. If you try it, please open an issue with what happened, good or bad.

> **For the bench.** There is no surge, ESD or miswiring protection. Don't put it on a
> vehicle or machine that anyone relies on. A real transceiver costs about a dollar and is better in every way except this one.

## How it works

CAN is the voltage *between* two wires. A GPIO only measures against its own ground. So:

- **Tie the ESP32's ground to CANL.** Now an ordinary pin reads CANH minus CANL, which is most of a transceiver's job.
  This is why the ESP32 has to float, on a battery or an isolated supply.
- **Send** with one GPIO through a diode into CANH. High is dominant; low, the diode blocks and other nodes have the bus.
- **Receive** through a divider. A GPIO's switching point is not specified and varies from chip to chip, so the other half of the
  divider goes to the DAC. At start-up the firmware finds the DAC code where the pin flips on a recessive bus, then backs off so it
  flips at 0.7 V of bus instead (the CAN standard's window is 0.5 to 0.9 V).
- Both signals are inverted in the ESP32's GPIO matrix, so the normal TWAI driver works unchanged.

The obvious circuit, two GPIOs and two diodes sharing the bus's ground, fails: driving from 3.3 V drags both wires down, and the pin
can no longer tell a recessive bus from a dominant one. `python3 sim/sim.py` shows it.

## Parts

| Part | Where | Colour bands |
|---|---|---|
| Original ESP32 (it needs the DAC; S3 and C3 have none) | | |
| 1N4148, or a Schottky such as 1N5819 | GPIO27 side to CANH, **band toward CANH** | |
| 15 Ω | GPIO27 to the diode | brown green black |
| 10k | GPIO27 to GND | brown black orange |
| 4.7k | CANH to GPIO32 | yellow violet red |
| 3.3k | GPIO26 to GPIO32 | orange orange red |
| 120 Ω at each end of the bus | CANH to CANL | brown red brown |

Make the 120 Ω removable. Most real buses already have both of theirs (about 60 Ω between the wires with everything off), and a third one
weakens everybody's signal.

CANL goes straight to the ESP32's GND. A 1N4007 passes in simulation but turns off slowly and overloads the pin a little.

## Build and flash

With [PlatformIO](https://platformio.org/):

    cd firmware
    pio run -e bench -t upload && pio device monitor     # check the soldering first
    pio run -e esp32 -t upload && pio device monitor     # then the normal program

Or flash a ready-made file from the [releases](../../releases) page: `esptool --chip esp32 write-flash 0 can-bench-test.bin`.

**Connect the bus and its 120 Ω before powering up, or press EN afterwards.** Calibration happens once, at start-up, through those parts.

The example sends `18FFA080` twice a second at 250k, prints what it hears, and answers `18EF80F9` on `18EFF980` with every bit flipped.
### In your own project

Take `cannox.c`, `cannox.h` and `calib.h`:

```c
cannox_init();                                    // first thing: holds the bus free
while (cannox_calibrate() < 0) vTaskDelay(100);   // bus and its 120 ohm already connected
cannox_start(250, TWAI_MODE_NORMAL);              // or TWAI_MODE_LISTEN_ONLY: never sends or acknowledges
cannox_guard();                                   // see "If it crashes"
for (;;) {
    esp_task_wdt_reset();                         // at least once a second, or the guard resets the chip
    // twai_receive(), twai_transmit() as usual
}
```

Listen-only mode is the driver's own and has not been tried on this circuit yet.

## If it crashes

A stuck sender would block everyone else, so `cannox_guard()` makes every failure end in a reset. In reset the pin floats and the 10k holds
the bus free, so don't leave that resistor out. Measured on the board by crashing it on purpose:

| Failure | Chip resets after | Back on the bus after |
|---|---|---|
| `abort()` | about 0.1 s | 0.5 s |
| CAN task hangs | 1.0 s | 1.5 s |
| Hang with interrupts off | 0.5 s | 1.0 s |
| Software leaves the TX pin high | let go within about 10 ms | 0.5 s |

The CAN controller is separate hardware, so a crashed program does not by itself hold the bus. What software cannot fix is a pin that has
failed inside the chip. A series capacitor was tried in simulation and rejected: it weakens the signal too much.

## If it doesn't work

Look at the resistor bands first. The first board had a 10 Ω where the 10k goes and a 120k where the 120 Ω goes.

| `RX pin a / b / c mV` | Meaning |
|---|---|
| about 142 / 970 / 1880 | Good, one 120 Ω (142 is how this ADC reads zero) |
| c about 3100 | No 120 Ω connected |
| c about 400 | The DAC pin is dragged to ground: a short, or a damaged DAC. Use the other one (`cannox.h`) |

| Message | Meaning |
|---|---|
| `CAL FAILED -1` | GPIO32 never goes high: check the 3.3k and the DAC pin |
| `CAL FAILED -2` | Bus stuck dominant, or CANH and CANL swapped |
| `bus-off, recovering` | It keeps reading back something other than what it sent: a shorted bus, a wrong speed on another node, or a stale calibration |
| Restarts about once a second | `cannox_guard()` is on and nothing calls `esp_task_wdt_reset()` |
| `CAN up` and then silence | Normal until another node sends something. With nobody to acknowledge, it just keeps retrying |

A program that probes serial ports (some OBD tools, ModemManager) can reset the board every time it opens the port.

## Measured

One board, 1N4148, one 120 Ω, powered over USB with nothing else grounded to the bus. The 4000-frame test was repeated after the parts
were set in hot glue, with the same result:

| | Designed | Measured |
|---|---|---|
| CANH while sending | 2.1 V | 2.0 V (CAN minimum is 1.5 V) |
| GPIO32, GPIO26 at 3.3 V, bus idle | 1.96 V | 1.95 V |
| DAC code chosen | | 188; anything from 110 to 225 worked at 250k and 500k |
| Frames intact, trip point set wrong on purpose | 0 | 0 of 20 |

## Simulated

Needs `ngspice` and `numpy`. Real bit-stuffed frames, ACKs and arbitration run through the circuit against a standard node, and both
ends decode them.

    python3 sim/check.py            # pass/fail, under a minute
    python3 sim/corners.py A 2      # worst cases (B: shared ground with a lifting diode, N: must-fail)
                                    # A gives 15/17: heavy leakage and an out-of-reach threshold are meant to fail
    python3 sim/diodes.py

- Passes at 1 Mbit with a weak node, a 30 Ω pin, a 3.0 V supply and 4 Vpp of 1 MHz ground noise together.
- **Fails when it doesn't really float:** 4.7 nF to the bus's ground plus that noise is too much. A cheap wall adapter can have that much.
- A chip whose pin switches above about 1.8 V is out of the DAC's reach. The firmware reports it and stays off the bus.

`sim/get_qemu.sh` and `sim/qemu_test.sh` run the firmware on a virtual ESP32. That covers the program's logic only: QEMU has no pins or
DAC. `sim/cosim.py sim/bus.log` then plays the frames it sent through the circuit.

## Prior art

CAN without transceivers is an old trick between chips that share a ground: see Siemens application note AP2921, *On-Board Communication
via CAN without Transceiver*. What's here is aimed at the normal two-wire bus.

## Licence

MIT. Designed, simulated and debugged with Claude Code; soldered by a human.
