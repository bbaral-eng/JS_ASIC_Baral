# Unit tests for src/cpu/regfile.v alone (the test plays the decoder and cpu.v).
# Run from test/:  make -B TOPLEVEL=regfile COCOTB_TEST_MODULES=test_regfile

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer


async def setup(dut):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    for sig in (dut.ctx, dut.rd, dut.rs, dut.we, dut.wdata):
        sig.value = 0
    await FallingEdge(dut.clk)


async def write(dut, ctx, rd, value, we=1):
    dut.ctx.value, dut.rd.value, dut.wdata.value, dut.we.value = ctx, rd, value, we
    await FallingEdge(dut.clk)
    dut.we.value = 0


async def read(dut, ctx, rd, rs):
    dut.ctx.value, dut.rd.value, dut.rs.value = ctx, rd, rs
    await Timer(1, "ns")
    return int(dut.rd_val.value), int(dut.rs_val.value)


async def fill(dut):
    model = {}
    for ctx in range(4):
        for r in range(4):
            model[ctx, r] = 0x1000 * ctx + 0x0100 * r + 0x5A
            await write(dut, ctx, r, model[ctx, r])
    return model


async def check_all(dut, model):
    for ctx in range(4):
        for rd in range(4):
            for rs in range(4):
                got = await read(dut, ctx, rd, rs)
                want = (model[ctx, rd], model[ctx, rs])
                assert got == want, f"program {ctx} r{rd}, r{rs}: got {got}, expected {want}"
    await FallingEdge(dut.clk)


@cocotb.test()
async def all_16_hold_their_own_number(dut):
    await setup(dut)
    await check_all(dut, await fill(dut))


@cocotb.test()
async def programs_never_touch_each_other(dut):
    await setup(dut)
    model = await fill(dut)
    for ctx in range(4):
        model[ctx, 0] = 0xFFFF - ctx
        await write(dut, ctx, 0, model[ctx, 0])
        await check_all(dut, model)


@cocotb.test()
async def we_0_saves_nothing(dut):
    await setup(dut)
    model = await fill(dut)
    for ctx in range(4):
        for r in range(4):
            await write(dut, ctx, r, 0xDEAD, we=0)
    await check_all(dut, model)


@cocotb.test()
async def saves_only_at_the_clock_edge(dut):
    await setup(dut)
    await write(dut, 1, 0, 1000)
    dut.ctx.value, dut.rd.value, dut.wdata.value, dut.we.value = 1, 0, 5340, 1
    await Timer(1, "ns")
    assert int(dut.rd_val.value) == 1000, "old number must stay until the edge"
    await FallingEdge(dut.clk)
    assert int(dut.rd_val.value) == 5340, "new number must be there after the edge"


@cocotb.test()
async def random_traffic(dut):
    await setup(dut)
    model = await fill(dut)
    for _ in range(3000):
        ctx, rd, rs = (random.randrange(4) for _ in range(3))
        got = await read(dut, ctx, rd, rs)
        assert got == (model[ctx, rd], model[ctx, rs])
        we, value = random.randrange(2), random.randrange(65536)
        await write(dut, ctx, rd, value, we)
        if we:
            model[ctx, rd] = value
    await check_all(dut, model)
