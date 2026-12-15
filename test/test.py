# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

# Whole-chip tests, through the real pins only (so they also run on the gate-level netlist).
# Programs and settings go in through the temporary host stand-in, see chip.py

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

from chip import *
from isa import *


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


def job(p, t, data=0, count=1, period=0):
    """Instructions that give port p one job starting at time t. Uses r0."""
    return (CONST(0, period) + [PSET(p, PERIOD, 0), LDI(0, count), PSET(p, COUNT, 0)]
            + CONST(0, data) + [PSET(p, DATA, 0)] + CONST(0, t) + [PARM(p, 0)])


def uart_tx(p, bytes_, bit=434):
    """UART TX sketch from docs/internal_notes.md, with LDI in place of PULL until the FIFOs exist."""
    words = CONST(1, bit) + [PSET(p, PERIOD, 1), LDI(1, 10), PSET(p, COUNT, 1)] + CONST(3, 10 * bit) + [NOW(0), ADDI(0, 200)]
    for byte in bytes_:
        words += [LDI(1, byte), ALU(SHL, 1, sh=1), ADDI(1, -512), PSET(p, DATA, 1), PARM(p, 0), ALU(ADD, 0, 3)]
    return words + [HALT]


@cocotb.test()
async def test_program_loads_and_reads_back(dut):
    chip = Chip(dut)
    await chip.start()
    words = [LDI(0, 5), 0xFFFF, 0x1234, HALT]
    await chip.load(0, 508, words)
    await chip.frame(F_ADDR, 0, 508)
    for word in words:
        assert await chip.read(0, READ_WORD) == word
    assert await chip.cpu_state() == dict(halted=0, fault=0, flags=0), "nothing runs before run is set"


@cocotb.test()
async def test_4_programs_run_and_report(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.load(0, 0, [WAIT(FLAG_SET, 1 << 3), FLAG(1, 2), HALT])
    await chip.load(1, 100, [LDI(0, 200), DJNZ(0, 101), FLAG(1, 1), HALT])
    await chip.load(2, 200, [0x0002])
    await chip.load(3, 300, [JMP(300)])
    await chip.run(0b1111)
    await chip.clocks(1000)
    assert await chip.cpu_state() == dict(halted=0b0011, fault=0b0100, flags=0b0110)


@cocotb.test()
async def test_drive_on_time_on_chosen_pin(dut):
    chip = Chip(dut)
    await chip.start()
    t = 6000
    await chip.setup(3, out_start=10, out_en=1)
    await chip.load(0, 0, job(3, t, data=1) + [HALT])
    await chip.run(1)
    await chip.clocks(60)
    assert chip.now < t - 50, "setup took too long for this T"
    rise_at = None
    while chip.now < t + 50:
        await chip.clocks(1)
        if rise_at is None and chip.uo_pin(10):
            rise_at = chip.now
    assert rise_at == t + 1, f"pin 10 rose at now = {rise_at}, expected T + 1"
    assert int(dut.uo_out.value) == 0b00010000, "only uo[4] (pin 10) is high"
    assert chip.uio() == (0, 0)


@cocotb.test()
async def test_uart_tx_115200_from_a_program(dut):
    chip = Chip(dut)
    await chip.start()
    sent = [0xB2, 0x00, 0xFF]
    await chip.setup(1, mode=SHIFT_OUT, out_start=8, out_en=1, idle=1)
    assert chip.uo_pin(8) == 1, "line rests at 1 before the program starts"
    await chip.load(0, 0, uart_tx(1, sent))
    got, starts = [], []
    listener = cocotb.start_soon(uart_listen(chip, 8, len(sent), 434, got, starts))
    await chip.run(1)
    await listener
    assert got == sent
    assert [b - a for a, b in zip(starts, starts[1:])] == [4340, 4340], "frames back to back, no gap, no drift"
    assert (await chip.read(1, READ_STATUS)) >> 3 & 1 == 0, "never late"


@cocotb.test()
async def test_2_uarts_and_a_busy_program(dut):
    sent = {8: [0x55, 0xC3], 12: [0x0F, 0xA9]}
    baud = {8: 434, 12: 217}
    edges = []
    for busy in (False, True):
        chip = Chip(dut)
        await chip.start()
        await chip.setup(1, mode=SHIFT_OUT, out_start=8, out_en=1, idle=1)
        await chip.setup(6, mode=SHIFT_OUT, out_start=12, out_en=1, idle=1)
        await chip.owners({1: 0, 6: 1, 7: 3})
        await chip.load(0, 0, uart_tx(1, sent[8], baud[8]))
        await chip.load(1, 100, uart_tx(6, sent[12], baud[12]))
        await chip.load(2, 200, [ADDI(0, 1), JMP(200)] if busy else [HALT, HALT])
        await chip.load(3, 300, [PARM(1, 0), HALT] if busy else [HALT, HALT])
        got, starts = {8: [], 12: []}, {8: [], 12: []}
        listeners = [cocotb.start_soon(uart_listen(chip, pin, 2, baud[pin], got[pin], starts[pin])) for pin in (8, 12)]
        await chip.run(0b1111)
        for listener in listeners:
            await listener
        assert got == sent
        state = await chip.cpu_state()
        assert state["fault"] == (0b1000 if busy else 0), "program 3 touched port 1, which belongs to program 0"
        edges.append(starts)
        chip.stop()
    assert edges[0] == edges[1], "a busy program and a faulted one must not move anyone's edges"


@cocotb.test()
async def test_stop_puts_pins_back_to_idle(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(1, mode=SHIFT_OUT, out_start=8, out_en=1, idle=1)
    await chip.load(0, 0, uart_tx(1, [0x00, 0x00, 0x00]))
    await chip.run(1)
    while chip.uo_pin(8):
        await chip.clocks(1)
    await chip.run(0)
    for _ in range(5000):
        await chip.clocks(1)
        assert chip.uo_pin(8) == 1, "the frame must stop and the line go back to 1"


@cocotb.test()
async def test_group_of_4_on_uio(dut):
    chip = Chip(dut)
    await chip.start()
    t = 6000
    await chip.setup(2, out_start=4, width=2, out_en=1)
    await chip.load(0, 0, job(2, t, data=0b1010) + [HALT])
    await chip.run(1)
    await chip.until(t)
    assert chip.uio() == (0, 0b11110000), "pins on, all low before T"
    await chip.until(t + 1)
    assert chip.uio() == (0b10100000, 0b11110000), "4 bits land on pins 4-7 together"


@cocotb.test()
async def test_same_t_two_ports_same_clock(dut):
    chip = Chip(dut)
    await chip.start()
    t = 12000
    await chip.setup(0, out_start=9, out_en=1)
    await chip.setup(5, out_start=13, out_en=1)
    await chip.owners({0: 0, 5: 3})
    await chip.load(0, 0, job(0, t, data=1) + [HALT])
    await chip.load(3, 100, job(5, t, data=1) + [HALT])
    await chip.run(0b1001)
    assert chip.now < t - 100
    rise = {}
    while chip.now < t + 50:
        await chip.clocks(1)
        for pin in (9, 13):
            if pin not in rise and chip.uo_pin(pin):
                rise[pin] = chip.now
    assert rise.get(9) == rise.get(13) == t + 1, f"rise times {rise}"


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

    t = 16000
    await chip.setup(0, out_start=2, out_en=1, open_drain=1, idle=1)
    await chip.setup(1, mode=SHIFT_IN, in_start=2)
    words = job(0, t, data=0) + job(1, t + 20) + [ADDI(0, 10), WAIT(TIME, 0), PGET(1, 1, RECEIVED), BR(N, 60)]
    words += job(0, t + 2000, data=1) + job(1, t + 2020) + [ADDI(0, 10), WAIT(TIME, 0), PGET(1, 1, RECEIVED), BR(NN, 60)]
    words += [FLAG(1, 3), HALT]
    words += [NOP] * (60 - len(words)) + [FLAG(1, 0), HALT]
    await chip.load(0, 0, words)
    await chip.run(1)
    assert chip.now < t - 200
    assert chip.uio() == (0, 0), "rests let go"
    await chip.until(t + 10)
    assert chip.uio() == (0, 0b100), "0 on open-drain: pin on, pulling low"
    await chip.until(t + 2010)
    assert chip.uio() == (0, 0), "1 on open-drain: pin lets go"
    await chip.until(t + 2200)
    state = await chip.cpu_state()
    assert state == dict(halted=1, fault=0, flags=0b1000), "program read SDA as 0, then as 1"


@cocotb.test()
async def test_spi_in_clocked_by_trig_sel_pin(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.setup(4, mode=SHIFT_IN, msb=1, in_start=10, trig_sel=9, trig_mode=1)
    byte = 0xA5
    await chip.load(0, 0, [LDI(0, 8), PSET(4, COUNT, 0), PARM(4, 0), WAIT(HIGH, 11), PGET(1, 4, RECEIVED)]
                    + [LDI(2, byte), ALU(SUB, 1, 2), BR(NZ, 9), FLAG(1, 1), HALT])
    await chip.run(1)
    await chip.clocks(40)
    for i in range(7, -1, -1):
        chip.pin_in(10, (byte >> i) & 1)
        await chip.clocks(6)
        chip.pin_in(9, 1)
        await chip.clocks(6)
        chip.pin_in(9, 0)
    await chip.clocks(6)
    assert await chip.read(4) == byte, "8 bits taken on the 8 rising edges of pin 9"
    chip.pin_in(11, 1)
    await chip.clocks(60)
    assert await chip.cpu_state() == dict(halted=1, fault=0, flags=0b0010), "the program got the same byte"


@cocotb.test()
async def test_square_wave_firmware(dut):
    chip = Chip(dut)
    await chip.start()
    await chip.load_asm(2, "square_wave.asm", at=40)
    await chip.run(0b0100)
    edges, level = [], 0
    while len(edges) < 5:
        await chip.clocks(1)
        if chip.uo_pin(8) != level:
            level ^= 1
            edges.append(chip.now)
    assert [b - a for a, b in zip(edges, edges[1:])] == [5000] * 4
