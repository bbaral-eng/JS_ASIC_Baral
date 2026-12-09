# SPDX-FileCopyrightText: © 2024 Tiny Tapeout
# SPDX-License-Identifier: Apache-2.0

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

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


async def start_chip(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.ui_in.value = 0
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    for _ in range(5):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


def port0(dut):
    return int(dut.uo_out.value) & 1


async def arm_port0(dut, t, data):
    dut.uio_in.value = t
    dut.ui_in.value = 0b01 | (data << 1)
    await FallingEdge(dut.clk)
    dut.ui_in.value = 0


@cocotb.test()
async def test_port_drive_on_time(dut):
    await start_chip(dut)
    now = 0
    rise_at = None
    while now < 120:
        if now == 40:
            await arm_port0(dut, t=100, data=1)
        else:
            await FallingEdge(dut.clk)
        now += 1
        if port0(dut) == 1 and rise_at is None:
            rise_at = now
    assert rise_at == 101, f"pin rose when now = {rise_at}, expected 101 (T + 1)"


@cocotb.test()
async def test_port_drive_late_arm(dut):
    await start_chip(dut)
    for _ in range(150):
        await FallingEdge(dut.clk)
    await arm_port0(dut, t=100, data=1)
    for clocks in range(1, 10):
        if port0(dut) == 1:
            break
        await FallingEdge(dut.clk)
    assert port0(dut) == 1, "late arm (T already passed) should fire at once"
    assert clocks <= 4, f"late arm took {clocks} clocks to fire"
