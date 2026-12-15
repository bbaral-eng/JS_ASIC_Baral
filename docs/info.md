## How it works

A small chip that can be reprogrammed to speak wired protocols such as UART, SPI and I2C. The protocol is a program, not fixed hardware, so a new protocol needs new software and no new chip.

The work is split in two:

- **The CPU decides what to do.** It runs 4 programs at once. They take turns, one instruction per clock, so each program gets every 4th clock and none can slow another down. All 4 share one 512 x 16 SRAM for their instructions.
- **8 timed ports decide when it happens.** A program gives a port some data and a time. The port changes or reads its pins on that exact clock, whatever the CPU is doing.

One port can:

- set pins at a chosen time
- send 1 to 16 bits at a steady rate
- read 1 to 16 bits at a steady rate
- record the time of the next change on a pin

A port uses 1, 2, 4 or 8 neighbouring pins. It can also follow the edges of a clock on another pin instead of its own time. Each port holds one job while doing another, so there are no gaps between bytes. If a job starts too late, the port sets a `late` flag.

Time is a 24-bit counter that goes up once per clock (20 ns at 50 MHz). UART at 115200 baud is 434 clocks per bit.

**Current state:** the queues that carry data between the host and the programs are not built yet, and the host link is a temporary version. Until then the instructions `PULL` and `PUSH` wait forever, so on the chip itself only programs that make their own data can run, such as `square_wave.asm`.

More detail is in the repository: `docs/architecture.md`, `docs/isa.md`, `docs/host_interface.md` and `docs/verification.md`.

## How to test

In simulation, from the `test` folder:

    pip install -r requirements.txt
    make -B

This loads real programs through the chip's pins and checks what comes out.

On the chip, with a 50 MHz clock and a microcontroller as the host:

1. Turn a program into numbers: `python tools/asm.py firmware/square_wave.asm -o square_wave.hex`
2. Hold `rst_n` low for at least 10 clocks, then release it.
3. Through the host pins (`ui[0]` CS, `ui[1]` SCK, `ui[2]` MOSI), set up port 0: mode 0, out pin 8, owner program 0. The frames are listed in `docs/host_interface.md`.
4. Write the numbers into the SRAM from slot 0 and set program 0's start to 0.
5. Set `run` to 1. Pin 8 (`uo[2]`) now changes every 5000 clocks, which is a 5 kHz square wave.

## External hardware

- A microcontroller to load the programs, such as the one on the Tiny Tapeout demo board
- The device you want to talk to
- For I2C: a pull-up resistor (about 4.7 kOhm) on each of the two wires
