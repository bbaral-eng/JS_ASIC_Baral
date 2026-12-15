# Unit tests for src/cpu/alu.v alone (no clock: the ALU is pure math).
# Run from test/:  make -B TOPLEVEL=alu COCOTB_TEST_MODULES=test_alu

import random

import cocotb
from cocotb.triggers import Timer


ADD, SUB, AND, OR, XOR, MOV, SHL, SHR = range(8)
EDGES = [0x0000, 0x0001, 0x0002, 0x5555, 0x7FFF, 0x8000, 0x8001, 0xAAAA, 0xFFFE, 0xFFFF]


def expected(fn, a, b, sh):
    c = 0
    if fn == ADD:
        y, c = (a + b) % 65536, int(a + b > 65535)
    elif fn == SUB:
        y, c = (a - b) % 65536, int(b > a)
    elif fn == AND:
        y = a & b
    elif fn == OR:
        y = a | b
    elif fn == XOR:
        y = a ^ b
    elif fn == MOV:
        y = b
    elif fn == SHL:
        y = (a * 2**sh) % 65536
        c = (a >> (16 - sh)) & 1 if sh else 0
    else:
        y = a // 2**sh
        c = (a >> (sh - 1)) & 1 if sh else 0
    return y, int(y == 0), int(y >= 0x8000), c


async def check(dut, fn, a, b=0, sh=0):
    dut.fn.value, dut.a.value, dut.b.value, dut.sh.value = fn, a, b, sh
    await Timer(1, "ns")
    got = tuple(int(s.value) for s in (dut.y, dut.z, dut.n, dut.c))
    want = expected(fn, a, b, sh)
    assert got == want, f"fn={fn} a={a:#06x} b={b:#06x} sh={sh}: (y,z,n,c)={got}, expected {want}"
    return got


async def sweep(dut, fn):
    for a in EDGES:
        for b in EDGES:
            await check(dut, fn, a, b, random.randrange(16))
    for _ in range(2000):
        await check(dut, fn, random.randrange(65536), random.randrange(65536), random.randrange(16))


async def sweep_shift(dut, fn):
    for sh in range(16):
        for a in EDGES + [1 << i for i in range(16)]:
            await check(dut, fn, a, random.randrange(65536), sh)
    for _ in range(2000):
        await check(dut, fn, random.randrange(65536), random.randrange(65536), random.randrange(16))


@cocotb.test()
async def add(dut):
    assert await check(dut, ADD, 1000, 4340) == (5340, 0, 0, 0)
    assert await check(dut, ADD, 65535, 1) == (0, 1, 0, 1)
    await sweep(dut, ADD)


@cocotb.test()
async def sub(dut):
    assert await check(dut, SUB, 5, 5) == (0, 1, 0, 0)
    assert await check(dut, SUB, 3, 5) == (65534, 0, 1, 1)
    await sweep(dut, SUB)


@cocotb.test()
async def and_(dut):
    await sweep(dut, AND)


@cocotb.test()
async def or_(dut):
    await sweep(dut, OR)


@cocotb.test()
async def xor_(dut):
    await sweep(dut, XOR)


@cocotb.test()
async def mov(dut):
    await sweep(dut, MOV)


@cocotb.test()
async def shl(dut):
    assert await check(dut, SHL, 0x0041, sh=1) == (0x0082, 0, 0, 0)
    assert await check(dut, SHL, 0x8000, sh=1) == (0, 1, 0, 1)
    await sweep_shift(dut, SHL)


@cocotb.test()
async def shr(dut):
    assert await check(dut, SHR, 0x8001, sh=1) == (0x4000, 0, 0, 1)
    await sweep_shift(dut, SHR)
