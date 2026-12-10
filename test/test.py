# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

# Whole-chip tests, through the real pins only (so they also run on the gate-level netlist).
# Settings and jobs go in through the temporary host stand-in (src/host_stub.v):
#   ui[0] = CS (low = selected), ui[1] = SCK, ui[2] = MOSI, uo[0] = MISO
#   one 24-bit frame = field (5 bits), port (3 bits), value (16 bits), written when CS rises

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

HALF = 4  # clocks per SCK half period (SCK = clock / 8)

F_T, F_DATA, F_PERIOD, F_JOB, F_PINS, F_SETUP, F_CMD, F_READ, F_NONE = 0, 1, 2, 3, 4, 5, 6, 7, 31
DRIVE, SHIFT_OUT, SHIFT_IN, CAPTURE = 0, 1, 2, 3


@cocotb.test()
async def test_reset(dut):
    clock = Clock(dut.clk, 10, unit="us")
    cocotb.start_soon(clock.start())

    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0

    for _ in range(10):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)

    dut.rst_n.value = 1

    assert dut.uo_out.value == 0
    assert dut.uio_out.value == 0
    assert dut.uio_oe.value == 0


class Chip:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b001
        self.now = 0

    def _ui(self, bit, level):
        self.ui = (self.ui & ~(1 << bit)) | (level << bit)
        self.dut.ui_in.value = self.ui

    def pin_in(self, pin, level):
        self._ui(pin - 5, level)

    def uo_pin(self, pin):
        return (int(self.dut.uo_out.value) >> (pin - 6)) & 1

    def uio(self):
        return int(self.dut.uio_out.value), int(self.dut.uio_oe.value)

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.uio_in.value = 0
        dut.rst_n.value = 0
        for _ in range(10):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        cocotb.start_soon(self._count())
        await self.clocks(4)

    async def _count(self):
        while True:
            await RisingEdge(self.dut.clk)
            self.now += 1

    async def clocks(self, n):
        for _ in range(n):
            await FallingEdge(self.dut.clk)

    async def until(self, n):
        while self.now < n:
            await FallingEdge(self.dut.clk)

    async def frame(self, field, port, value):
        word = (field << 19) | (port << 16) | (value & 0xFFFF)
        miso = 0
        self._ui(0, 0)
        await self.clocks(HALF)
        for i in range(23, -1, -1):
            self._ui(2, (word >> i) & 1)
            self._ui(1, 0)
            await self.clocks(HALF)
            if i >= 8:
                miso = (miso << 1) | (int(self.dut.uo_out.value) & 1)
            self._ui(1, 1)
            await self.clocks(HALF)
        self._ui(1, 0)
        await self.clocks(HALF)
        self._ui(0, 1)
        await self.clocks(HALF)
        return miso

    async def setup(self, p, out_start=0, in_start=0, trig_sel=0, width=0, out_en=0,
                    open_drain=0, scale=0, trig_mode=0, idle=0):
        await self.frame(F_PINS, p, out_start | in_start << 4 | trig_sel << 8 | width << 12
                         | out_en << 14 | open_drain << 15)
        await self.frame(F_SETUP, p, scale | trig_mode << 3 | idle << 8)

    async def load(self, p, t=0, data=0, mode=DRIVE, count=1, period=0, msb=0):
        await self.frame(F_T, p, t)
        await self.frame(F_DATA, p, data)
        await self.frame(F_PERIOD, p, period)
        await self.frame(F_JOB, p, mode | count << 2 | msb << 7)

    async def arm(self, p):
        await self.frame(F_CMD, p, 1)

    async def read(self, p, status=False):
        await self.frame(F_READ, p, int(status))
        return await self.frame(F_NONE, 0, 0)


@cocotb.test()
async def test_drive_on_time_on_chosen_pin(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(3, out_start=10, out_en=1)
    await chip.load(3, t=2000, data=1)
    await chip.arm(3)
    assert chip.now < 1900, "setup took too long for this T"
    rise_at = None
    while chip.now < 2050:
        await chip.clocks(1)
        if rise_at is None and chip.uo_pin(10):
            rise_at = chip.now
    assert rise_at == 2001, f"pin 10 rose at now = {rise_at}, expected T + 1"
    assert int(dut.uo_out.value) == 0b00010000, "only uo[4] (pin 10) is high"
    assert chip.uio() == (0, 0)


@cocotb.test()
async def test_uart_tx_frame_on_uo(dut):
    chip = Chip(dut)
    await chip.start()
    period, t = 16, 2400
    frame = (1 << 9) | (0xB2 << 1)
    await chip.setup(1, out_start=8, out_en=1)
    await chip.load(1, t=t, data=frame, mode=SHIFT_OUT, count=10, period=period)
    await chip.arm(1)
    for bit in range(10):
        await chip.until(t + 1 + bit * period + period // 2)
        assert chip.uo_pin(8) == (frame >> bit) & 1, f"bit {bit} wrong on pin 8"
    await chip.until(t + 1 + 12 * period)
    assert chip.uo_pin(8) == 1, "pin holds the stop bit"


@cocotb.test()
async def test_group_of_4_on_uio(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(2, out_start=4, width=2, out_en=1)
    await chip.load(2, t=2000, data=0b1010)
    await chip.arm(2)
    await chip.until(2000)
    assert chip.uio() == (0, 0b11110000), "pins on, all low before T"
    await chip.until(2001)
    assert chip.uio() == (0b10100000, 0b11110000), "4 bits land on pins 4-7 together"


@cocotb.test()
async def test_same_t_two_ports_same_clock(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(0, out_start=9, out_en=1)
    await chip.setup(5, out_start=13, out_en=1)
    await chip.load(0, t=3000, data=1)
    await chip.arm(0)
    await chip.load(5, t=3000, data=1)
    await chip.arm(5)
    rise = {}
    while chip.now < 3050:
        await chip.clocks(1)
        for pin in (9, 13):
            if pin not in rise and chip.uo_pin(pin):
                rise[pin] = chip.now
    assert rise.get(9) == rise.get(13) == 3001, f"rise times {rise}"


@cocotb.test()
async def test_i2c_open_drain_and_second_port_reads_sda(dut):
    chip = Chip(dut)
    await chip.start()

    async def sda_line():
        while True:
            await FallingEdge(dut.clk)
            pulled_low = (int(dut.uio_oe.value) >> 2) & 1 and not (int(dut.uio_out.value) >> 2) & 1
            dut.uio_in.value = 0 if pulled_low else 0b100
    cocotb.start_soon(sda_line())

    await chip.setup(0, out_start=2, out_en=1, open_drain=1)
    await chip.setup(1, in_start=2)
    await chip.load(0, t=2600, data=0)
    await chip.arm(0)
    await chip.load(1, t=2620, mode=SHIFT_IN, count=1)
    await chip.arm(1)
    await chip.until(2610)
    assert chip.uio() == (0, 0b100), "0 on open-drain: pin on, pulling low"
    status = await chip.read(1, status=True)
    assert status & 0b100, "port 1 has a result (ready)"
    assert await chip.read(1) >> 15 == 0, "port 1 heard SDA low"

    await chip.load(0, t=4000, data=1)
    await chip.arm(0)
    await chip.load(1, t=4020, mode=SHIFT_IN, count=1)
    await chip.arm(1)
    await chip.until(4010)
    assert chip.uio() == (0, 0), "1 on open-drain: pin lets go"
    await chip.until(4030)
    assert await chip.read(1) >> 15 == 1, "port 1 heard SDA pulled back up"


@cocotb.test()
async def test_spi_in_clocked_by_trig_sel_pin(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(4, in_start=10, trig_sel=9, trig_mode=1)
    await chip.load(4, mode=SHIFT_IN, count=8, msb=1)
    await chip.arm(4)
    byte = 0xA5
    for i in range(7, -1, -1):
        chip.pin_in(10, (byte >> i) & 1)
        await chip.clocks(6)
        chip.pin_in(9, 1)
        await chip.clocks(6)
        chip.pin_in(9, 0)
    await chip.clocks(6)
    assert await chip.read(4) == byte, "8 bits taken on the 8 rising edges of pin 9"
