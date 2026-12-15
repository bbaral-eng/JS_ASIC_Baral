# Unit tests for src/cpu/program_sram.v with IHP's own model of the SRAM (test/sram_model).
# Run from test/:  make -B TOPLEVEL=program_sram COCOTB_TEST_MODULES=test_program_sram

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

from load_program import load_program


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    for sig in (dut.en, dut.we, dut.addr, dut.wdata):
        sig.value = 0
    await FallingEdge(dut.clk)


async def write(dut, addr, word, en=1):
    dut.en.value, dut.we.value, dut.addr.value, dut.wdata.value = en, 1, addr, word
    await FallingEdge(dut.clk)
    dut.en.value, dut.we.value = 0, 0


async def read(dut, addr):
    dut.en.value, dut.we.value, dut.addr.value = 1, 0, addr
    await FallingEdge(dut.clk)
    return int(dut.rdata.value)


@cocotb.test()
async def all_512_slots_hold_their_own_word(dut):
    await setup(dut)
    words = [random.randrange(65536) for _ in range(512)]
    for addr, word in enumerate(words):
        await write(dut, addr, word)
    for addr in random.sample(range(512), 512):
        assert await read(dut, addr) == words[addr], f"slot {addr}"


@cocotb.test()
async def answers_one_clock_late(dut):
    await setup(dut)
    await write(dut, 5, 0x1111)
    await write(dut, 6, 0x2222)
    assert await read(dut, 5) == 0x1111
    dut.addr.value = 6
    await Timer(1, "ns")
    assert int(dut.rdata.value) == 0x1111, "must still show slot 5 until the clock edge"
    await FallingEdge(dut.clk)
    assert int(dut.rdata.value) == 0x2222, "must show slot 6 after the clock edge"


@cocotb.test()
async def en_0_does_nothing(dut):
    await setup(dut)
    await write(dut, 7, 0x1234)
    assert await read(dut, 7) == 0x1234
    await write(dut, 7, 0xDEAD, en=0)
    dut.addr.value = 8
    await FallingEdge(dut.clk)
    assert int(dut.rdata.value) == 0x1234, "output must hold while en = 0"
    assert await read(dut, 7) == 0x1234, "write must be ignored while en = 0"


@cocotb.test()
async def load_program_helper(dut):
    await setup(dut)
    program = [0x24B2, 0x3401, 0x1300, 0x0001]
    load_program(dut, program, start=100)
    await FallingEdge(dut.clk)
    for i, word in enumerate(program):
        assert await read(dut, 100 + i) == word
