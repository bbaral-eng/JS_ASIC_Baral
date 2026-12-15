# Unit tests for src/cpu/pc.v alone (the test plays the host and the decoder).
# tb_pc.v renames the output to pc_q: the simulator cannot read a signal named like its module.
# Run from test/:  make -B TOPLEVEL=tb_pc COCOTB_TEST_MODULES=test_pc

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge


def pc_of(dut):
    return int(dut.pc_q.value)


async def setup(dut, start=0):
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.start.value = start
    dut.stall.value = 0
    dut.jump.value = 0
    dut.target.value = 0
    dut.rst_n.value = 0
    for _ in range(2):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1


async def step(dut, n=1):
    for _ in range(n):
        await RisingEdge(dut.clk)
    await FallingEdge(dut.clk)
    return pc_of(dut)


@cocotb.test()
async def reset_goes_to_start(dut):
    for start in (0, 100, 511):
        await setup(dut, start)
        assert pc_of(dut) == start, f"start={start}: pc={pc_of(dut)}"


@cocotb.test()
async def counts_up_by_one(dut):
    await setup(dut, 0)
    for expect in range(1, 21):
        pc = await step(dut)
        assert pc == expect, f"pc={pc}, expected {expect}"


@cocotb.test()
async def stall_holds(dut):
    await setup(dut, 10)
    assert await step(dut, 3) == 13
    dut.stall.value = 1
    for _ in range(5):
        assert await step(dut) == 13, "pc moved during stall"
    dut.stall.value = 0
    assert await step(dut) == 14, "pc did not resume after stall"


@cocotb.test()
async def jump_goes_to_target(dut):
    await setup(dut, 0)
    assert await step(dut, 4) == 4
    dut.jump.value = 1
    dut.target.value = 1
    assert await step(dut) == 1, "jump did not land on target"
    dut.jump.value = 0
    assert await step(dut) == 2, "pc did not count after jump"


@cocotb.test()
async def loop_0_to_4(dut):
    await setup(dut, 0)
    seen = [pc_of(dut)]
    dut.target.value = 0
    for _ in range(14):
        dut.jump.value = 1 if seen[-1] == 4 else 0
        seen.append(await step(dut))
    assert seen == [0, 1, 2, 3, 4] * 3, f"loop went {seen}"


@cocotb.test()
async def stall_beats_jump(dut):
    await setup(dut, 7)
    dut.stall.value = 1
    dut.jump.value = 1
    dut.target.value = 300
    assert await step(dut) == 7, "jump happened during stall"


@cocotb.test()
async def reset_beats_everything(dut):
    await setup(dut, 50)
    assert await step(dut, 5) == 55
    dut.stall.value = 1
    dut.jump.value = 1
    dut.target.value = 300
    dut.rst_n.value = 0
    assert await step(dut) == 50, "reset did not win"


@cocotb.test()
async def wraps_511_to_0(dut):
    await setup(dut, 510)
    assert await step(dut) == 511
    assert await step(dut) == 0, "511 + 1 should roll over to 0"
