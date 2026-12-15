# Tests for src/cpu/cpu.v (the whole CPU). The test plays the host, timer, pins, FIFOs and ports.
# Run from test/:  make -B TOPLEVEL=cpu COCOTB_TEST_MODULES=test_cpu

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, Timer

from isa import *
from load_program import load_program

INPUTS = ("host_en", "host_we", "host_addr", "host_wdata", "run", "now", "pins", "tx_data", "tx_empty", "rx_full",
          "rx_data", "rx_empty", "port_rx", "port_busy", "port_full", "port_ready", "port_late", "port_overrun", "port_owner")


clock = None


async def setup(dut, programs, starts=(0, 128, 256, 384), run=None):
    """programs = {program number: [instructions]}. Returns on the first clock the programs may run."""
    global clock
    if clock is None or clock.done():
        clock = cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    for name in INPUTS:
        getattr(dut, name).value = 0
    dut.start.value = sum(s << 9 * p for p, s in enumerate(starts))
    await FallingEdge(dut.clk)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    for p, words in programs.items():
        load_program(dut.u_sram, words, start=starts[p])
    await FallingEdge(dut.clk)
    dut.run.value = sum(1 << p for p in programs) if run is None else run


async def clocks(dut, count):
    for _ in range(count):
        await FallingEdge(dut.clk)


async def until_halted(dut, mask, limit=2000):
    for _ in range(limit):
        await FallingEdge(dut.clk)
        assert int(dut.fault.value) == 0, "unexpected fault"
        if int(dut.halted.value) & mask == mask:
            return
    assert False, f"programs {mask:04b} did not reach HALT"


def reg(dut, p, r): return int(dut.u_regfile.regs[p * 4 + r].value)
def pc(dut, p): return int(dut.pcs.value) >> 9 * p & 511


@cocotb.test()
async def host_loads_reads_back_and_runs(dut):
    await setup(dut, {}, run=0)
    program = [LDI(0, 7), ADDI(0, 434), HALT]
    for i, word in enumerate(program):
        dut.host_en.value, dut.host_we.value, dut.host_addr.value, dut.host_wdata.value = 1, 1, 256 + i, word
        await FallingEdge(dut.clk)
    for i, word in enumerate(program):
        dut.host_we.value, dut.host_addr.value = 0, 256 + i
        await FallingEdge(dut.clk)
        assert int(dut.host_rdata.value) == word
    dut.host_en.value, dut.host_we.value, dut.host_addr.value, dut.host_wdata.value = 0, 1, 256, 0xFFFF
    await FallingEdge(dut.clk)
    dut.run.value = 0b0100
    await until_halted(dut, 0b0100)
    assert reg(dut, 2, 0) == 441, "host_we without host_en must not write"
    assert int(dut.halted.value) == 0b0100


@cocotb.test()
async def every_program_runs_its_first_instruction(dut):
    await setup(dut, {p: [LDI(0, 10 + p), HALT] for p in range(4)})
    await until_halted(dut, 0b1111)
    assert [reg(dut, p, 0) for p in range(4)] == [10, 11, 12, 13]


@cocotb.test()
async def shared_program_gives_each_its_own_registers(dut):
    words = [NOW(1), LDI(0, 5), ADDI(2, 0), DJNZ(0, 3), HALT]
    await setup(dut, {0: words}, starts=(0, 0, 0, 0), run=0b1111)
    await until_halted(dut, 0b1111)
    assert [reg(dut, p, 0) for p in range(4)] == [0, 0, 0, 0]


@cocotb.test()
async def waiting_program_never_slows_another(dut):
    counting = [LDI(0, 0), ADDI(0, 1), JMP(129)]
    results = []
    for other in ([JMP(0)], [PULL(0)], [HALT], [0x0002]):
        dut.run.value = 0
        await setup(dut, {0: other, 1: counting})
        dut.tx_empty.value = 0b1111
        await clocks(dut, 4 * 101 + 2)
        results.append((pc(dut, 1), reg(dut, 1, 0)))
    assert len(set(results)) == 1, results
    assert results[0][1] in (50, 51)


@cocotb.test()
async def stop_and_restart_from_start_slot(dut):
    await setup(dut, {0: [LDI(0, 1), HALT], 1: [0x0002]})
    await clocks(dut, 20)
    assert (int(dut.halted.value), int(dut.fault.value)) == (0b0001, 0b0010)
    dut.run.value = 0
    await clocks(dut, 1)
    assert (int(dut.halted.value), int(dut.fault.value)) == (0, 0)
    load_program(dut.u_sram, [LDI(0, 99), HALT], start=40)
    dut.start.value = 40
    await clocks(dut, 1)
    dut.run.value = 1
    await until_halted(dut, 1)
    assert reg(dut, 0, 0) == 99


@cocotb.test()
async def stop_takes_effect_at_once(dut):
    for wait in range(8, 12):
        dut.run.value = 0
        await setup(dut, {0: [PARM(0, 0), JMP(0)]})
        await clocks(dut, wait)
        dut.run.value = 0
        for _ in range(12):
            await Timer(1, "ns")
            assert int(dut.port_arm.value) == 0, "a stopped program started a port"
            await FallingEdge(dut.clk)


@cocotb.test()
async def host_using_sram_never_breaks_a_program(dut):
    programs = {p: [LDI(0, 0), LDI(1, 50), ADDI(0, 3), DJNZ(1, 128 * p + 2), HALT] for p in range(4)}
    await setup(dut, programs)
    for i in range(1200):
        dut.host_en.value = random.random() < 0.4
        dut.host_we.value = random.random() < 0.5
        dut.host_addr.value = 100 + random.randrange(20)
        dut.host_wdata.value = random.randrange(65536)
        await FallingEdge(dut.clk)
    dut.host_en.value = 0
    await until_halted(dut, 0b1111, 4000)
    assert int(dut.fault.value) == 0
    assert [reg(dut, p, 0) for p in range(4)] == [150] * 4


@cocotb.test()
async def slow_time_units(dut):
    for scale in range(8):
        dut.run.value = 0
        target = 0x1234
        await setup(dut, {0: CONST(1, target) + [NOW(0, scale), WAIT(TIME, 1 << 3 | scale), NOW(2, scale), HALT]})
        now = (target << scale) - 100
        dut.now.value = now
        for _ in range(130):
            await FallingEdge(dut.clk)
            now += 1
            dut.now.value = now
        assert int(dut.halted.value) == 1
        assert reg(dut, 0, 0) in (((target << scale) - 100 + i >> scale) for i in range(20))
        assert target <= reg(dut, 0, 2) <= target + (9 >> scale) + 1


@cocotb.test()
async def two_programs_pass_numbers_both_ways(dut):
    words0 = [LDI(0, 11), PUSH(0, 1), WAIT(RX_DATA), PULL(1, other=1), HALT]
    words1 = [PULL(0, other=1), ADDI(0, 100), PUSH(0, 0), HALT]
    await setup(dut, {0: words0, 1: words1})
    dut.tx_empty.value = 0b1111
    fifos = [[], [], [], []]
    for _ in range(80):
        dut.rx_empty.value = sum((not f) << p for p, f in enumerate(fifos))
        dut.rx_data.value = sum((f[0] if f else 0xDEAD) << 16 * p for p, f in enumerate(fifos))
        await Timer(1, "ns")
        push, pop = int(dut.rx_push.value), int(dut.rx_pop.value)
        num = int(dut.rx_wdata.value) if push else None
        assert int(dut.tx_pop.value) == 0
        await FallingEdge(dut.clk)
        for p in range(4):
            if pop >> p & 1: fifos[p].pop(0)
            if push >> p & 1: fifos[p].append(num)
    assert int(dut.halted.value) == 0b0011 and fifos == [[], [], [], []]
    assert (reg(dut, 1, 0), reg(dut, 0, 1)) == (111, 111)


def port_lines(dut):
    return tuple(int(s.value) for s in (dut.port_cancel, dut.port_flag_clr, dut.port_rx_read))


@cocotb.test()
async def stop_and_fault_quiet_only_their_own_ports(dut):
    owners = [0, 1, 2, 3, 0, 1, 2, 3]
    forever = {0: [JMP(0)], 1: [WAIT(HIGH, 0), 0x0002], 2: [WAIT(HIGH, 0), HALT], 3: [JMP(384)]}
    await setup(dut, forever)
    dut.port_owner.value = sum(o << 2 * p for p, o in enumerate(owners))
    await clocks(dut, 20)
    assert port_lines(dut) == (0, 0, 0)
    dut.pins.value = 1
    await clocks(dut, 20)
    assert (int(dut.fault.value), int(dut.halted.value)) == (0b0010, 0b0100)
    assert port_lines(dut) == (0b00100010, 0, 0), "fault: cancel, but keep late, overrun and results to look at"
    dut.run.value = 0b0111
    await clocks(dut, 1)
    assert port_lines(dut) == (0b10101010, 0b10001000, 0b10001000)
    dut.run.value = 0b0000
    await clocks(dut, 1)
    assert port_lines(dut) == (0xFF, 0xFF, 0xFF)


@cocotb.test()
async def program_cancels_or_clears_its_port(dut):
    for value, want in ((0, (0, 0, 0)), (1, (1 << 6, 0, 0)), (2, (0, 1 << 6, 0)), (3, (1 << 6, 1 << 6, 0))):
        dut.run.value = 0
        await setup(dut, {0: [LDI(0, value), PSET(6, CONTROL, 0), HALT]})
        seen = []
        for _ in range(30):
            await Timer(1, "ns")
            if port_lines(dut) != (0, 0, 0): seen.append(port_lines(dut))
            await FallingEdge(dut.clk)
        assert seen == ([want] if value else [])
        assert (int(dut.halted.value), int(dut.port_data.value), int(dut.port_count.value)) == (1, 0, 0)


@cocotb.test()
async def data_instructions(dut):
    assert ADDI(0, 434) == 0x41B2
    await setup(dut, {0: CONST(0, 1000) + [ADDI(0, 434), HALT],
                      1: CONST(0, 0x1234) + [LDI(0, 0xAB), LDI(1, 5), ADDI(1, -6), HALT],
                      2: CONST(0, 0x8001) + [ALU(SHR, 0, sh=1), HALT],
                      3: [LDI(0, 9), LDI(1, 9), ALU(SUB, 0, 1, nw=1), HALT]})
    await until_halted(dut, 0b1111)
    assert reg(dut, 0, 0) == 1434
    assert reg(dut, 1, 0) == 0x00AB
    assert reg(dut, 1, 1) == 0xFFFF
    assert reg(dut, 2, 0) == 0x4000 and dut.c.value[2] == 1
    assert reg(dut, 3, 0) == 9 and dut.z.value[3] == 1, "compare must set z and save nothing"


@cocotb.test()
async def branches_both_ways(dut):
    makes = {Z: ([LDI(0, 0), ADDI(0, 0)], [LDI(0, 1), ADDI(0, 0)]),
             C: (CONST(0, 0xFFFF) + [ADDI(0, 1)], [LDI(0, 1), ADDI(0, 1)]),
             N: ([LDI(0, 0), ADDI(0, -1)], [LDI(0, 0), ADDI(0, 1)])}
    for cond, (yes, no) in makes.items():
        for words, flag in ((yes, 1), (no, 0)):
            for invert in (0, 1):
                body = words + [BR(cond + invert, 20), LDI(3, 1), HALT]
                body += [NOP] * (20 - len(body)) + [LDI(3, 2), HALT]
                dut.run.value = 0
                await setup(dut, {0: body})
                await until_halted(dut, 1)
                assert reg(dut, 0, 3) == (2 if flag != invert else 1), (cond, flag, invert)


@cocotb.test()
async def wait_time_survives_the_wrap(dut):
    for target in (500, 5, 65530):
        dut.run.value = 0
        await setup(dut, {0: CONST(0, target) + [WAIT(TIME, 0 << 3), HALT]})
        now = (target - 200) & 0xFFFF
        dut.now.value = now
        done_at = None
        for _ in range(260):
            await FallingEdge(dut.clk)
            now = (now + 1) & 0xFFFF
            dut.now.value = now
            if int(dut.halted.value) & 1 and done_at is None:
                done_at = now
        late_by = (done_at - target) & 0xFFFF
        assert 4 <= late_by <= 9, f"target {target}: halted {late_by} clocks after"


@cocotb.test()
async def wait_pins_fifos_flags(dut):
    async def check(word, block, release):
        dut.run.value = 0
        await setup(dut, {0: [word, HALT]})
        block()
        await clocks(dut, 40)
        assert (int(dut.halted.value), pc(dut, 0)) == (0, 0), f"{word:#06x} did not wait"
        release()
        await clocks(dut, 12)
        assert int(dut.halted.value) == 1, f"{word:#06x} did not go on"

    def put(sig, value): return lambda: setattr(sig, "value", value)
    everything = (1 << 19) - 1
    for pin in range(19):
        await check(WAIT(HIGH, pin), put(dut.pins, everything ^ 1 << pin), put(dut.pins, 1 << pin))
        await check(WAIT(LOW, pin), put(dut.pins, 1 << pin), put(dut.pins, everything ^ 1 << pin))
    await check(WAIT(TX_DATA), put(dut.tx_empty, 0b0001), put(dut.tx_empty, 0b1110))
    await check(WAIT(RX_ROOM), put(dut.rx_full, 0b0001), put(dut.rx_full, 0b1110))

    for f in range(4):
        dut.run.value = 0
        await setup(dut, {0: [WAIT(FLAG_SET, f << 3), WAIT(FLAG_CLEAR, f << 3), HALT],
                          1: [WAIT(HIGH, 0), FLAG(1, f), WAIT(HIGH, 1), FLAG(0, f), HALT]})
        await clocks(dut, 40)
        assert pc(dut, 0) == 0
        dut.pins.value = 1
        await clocks(dut, 40)
        assert int(dut.flags.value) == 1 << f and pc(dut, 0) == 1
        dut.pins.value = 3
        await until_halted(dut, 0b0011)
        assert int(dut.flags.value) == 0


@cocotb.test()
async def pull_takes_exactly_one_number(dut):
    await setup(dut, {2: [PULL(1), PULL(3), HALT]})
    fifo = [0x00A5, 0x1234, 0x9999]
    for i in range(80):
        have = i > 25
        dut.tx_empty.value = 0b1011 | (0 if have else 0b0100)
        dut.tx_data.value = fifo[0] << 32 if have else 0xDEAD << 32
        await Timer(1, "ns")
        pop = int(dut.tx_pop.value)
        assert pop in (0, 0b0100) and (have or pop == 0)
        await FallingEdge(dut.clk)
        if pop:
            fifo.pop(0)
    assert fifo == [0x9999]
    assert (reg(dut, 2, 1), reg(dut, 2, 3)) == (0x00A5, 0x1234)


@cocotb.test()
async def push_to_self_and_others(dut):
    await setup(dut, {1: CONST(0, 0xBEEF) + [PUSH(0), PUSH(0, 3), PUSH(0, 0), HALT]})
    dut.rx_full.value = 0b1000
    pushed = []
    for i in range(120):
        if i == 70:
            assert [p for p, _ in pushed] == [0b0010], "must wait while program 3's FIFO is full"
            dut.rx_full.value = 0
        await Timer(1, "ns")
        if int(dut.rx_push.value):
            pushed.append((int(dut.rx_push.value), int(dut.rx_wdata.value)))
        await FallingEdge(dut.clk)
    assert pushed == [(0b0010, 0xBEEF), (0b1000, 0xBEEF), (0b0001, 0xBEEF)]


@cocotb.test()
async def port_setup_and_start(dut):
    for p in range(8):
        dut.run.value = 0
        await setup(dut, {3: CONST(0, 0xA55A) + [PSET(p, DATA, 0)] + CONST(1, 434) + [PSET(p, PERIOD, 1), LDI(2, 10),
                             PSET(p, COUNT, 2)] + CONST(3, 0x4321) + [PARM(p, 3), HALT]})
        dut.port_owner.value = 3 << 2 * p
        dut.port_full.value = 1 << p
        armed = []
        for i in range(120):
            if i == 80:
                assert not armed, "PARM must wait while the port is full"
                dut.port_full.value = 0xFF ^ 1 << p
            await Timer(1, "ns")
            if int(dut.port_arm.value):
                armed.append((int(dut.port_arm.value), int(dut.port_t.value)))
            await FallingEdge(dut.clk)
        assert armed == [(1 << p, 0x4321)]
        assert int(dut.port_data.value) == 0xA55A << 16 * p
        assert int(dut.port_period.value) == 434 << 16 * p
        assert int(dut.port_count.value) == 10 << 5 * p
        assert int(dut.halted.value) == 0b1000


@cocotb.test()
async def port_read(dut):
    for p in range(8):
        dut.run.value = 0
        await setup(dut, {0: [PGET(0, p, STATUS), PGET(1, p, CAPTURED), PGET(2, p, RECEIVED), HALT]})
        for bit, sig in enumerate((dut.port_busy, dut.port_full, dut.port_ready, dut.port_late, dut.port_overrun)):
            sig.value = 1 << p if 0b10101 >> bit & 1 else 0xFF ^ 1 << p
        dut.port_rx.value = 0x8001 << 16 * p
        reads = []
        for _ in range(30):
            await Timer(1, "ns")
            if int(dut.port_rx_read.value):
                reads.append(int(dut.port_rx_read.value))
            await FallingEdge(dut.clk)
        assert reg(dut, 0, 0) == 0b10101
        assert reg(dut, 0, 1) == reg(dut, 0, 2) == 0x8001
        assert reads == [1 << p, 1 << p], "status must not count as reading the result"
        assert (dut.z.value[0], dut.n.value[0]) == (0, 1)


@cocotb.test()
async def another_programs_port_is_a_fault(dut):
    for word in (PSET(5, DATA, 0), PARM(5, 0), PGET(0, 5, RECEIVED)):
        dut.run.value = 0
        await setup(dut, {1: [LDI(0, 7), word, HALT], 2: [PARM(5, 0), HALT]})
        dut.port_owner.value = 2 << 10
        dut.port_rx.value = 0xFFFF << 80
        touched = 0
        for _ in range(40):
            await Timer(1, "ns")
            if int(dut.ctx.value) == 1:
                touched |= int(dut.port_arm.value) | int(dut.port_rx_read.value) & 1 << 5
            await FallingEdge(dut.clk)
        assert (int(dut.fault.value), int(dut.halted.value)) == (0b0010, 0b0100)
        assert touched == 0 and int(dut.port_data.value) == 0
        assert reg(dut, 1, 0) == 7 and pc(dut, 1) == 129, "must stay on the bad instruction"


@cocotb.test()
async def bad_instruction_is_a_fault_and_does_nothing(dut):
    for word in (0x0002, LDI(0, 1) | 1 << 8, JMP(5) | 1 << 9, BR(6, 5), PULL(0) | 1, WAIT(HIGH, 19), WAIT(RX_DATA, 1), NOW(0) | 1 << 7, FLAG(2, 0)):
        dut.run.value = 0
        await setup(dut, {0: [LDI(0, 77), word, HALT]})
        await clocks(dut, 30)
        assert (int(dut.fault.value), int(dut.halted.value)) == (1, 0), f"{word:#06x}"
        assert reg(dut, 0, 0) == 77 and pc(dut, 0) == 1 and int(dut.flags.value) == 0


class Model:
    """The CPU written again in Python from the ISA tables, one step per clock."""

    def __init__(self, mem, starts, regs):
        self.mem, self.pc, self.regs = mem, list(starts), regs
        self.zf, self.nf, self.cf = [0] * 4, [0] * 4, [0] * 4
        self.halted, self.fault = [0] * 4, [0] * 4
        self.flags, self.data, self.period, self.count = [0] * 4, [0] * 8, [0] * 8, [0] * 8

    def step(self, x, env):
        out = dict(tx_pop=0, rx_pop=0, rx_push=0, port_arm=0, port_rx_read=0, port_flag_clr=0,
                   port_cancel=sum(self.fault[o] << q for q, o in enumerate(env["owner"])))
        if self.halted[x] or self.fault[x]:
            return out
        w = self.mem[self.pc[x]]
        op, r = w >> 12, self.regs[x]
        a, b, p, f = w >> 10 & 3, w >> 8 & 3, w >> 9 & 7, w >> 7 & 3
        addr = w & 511
        legal = {0: w in (0, 1),
                 1: (w >> 8 & 3) == 0 if (w >> 5 & 7) >= 6 else (w & 15) == 0,
                 2: b == 0, 3: b == 0, 4: True, 5: w >> 9 & 7 == 0, 6: (w >> 9 & 7) < 6, 7: w >> 9 & 1 == 0,
                 8: w & 0x38F == 0,
                 9: {0: w & 15 == 0, 1: (w >> 4 & 31) < 19 and w & 15 == 0, 2: (w >> 4 & 31) < 19 and w & 15 == 0,
                     3: addr == 0, 4: addr == 0, 5: w & 0x7F == 0, 6: w & 0x7F == 0, 7: addr == 0}[p],
                 10: addr == 0, 11: w & 0x7F == 0 and (w >> 9 & 1 == 1 or f == 0),
                 12: w & 31 == 0, 13: w & 0x7F == 0, 14: f < 3 and w & 31 == 0,
                 15: w >> 10 & 3 < 2 and w & 255 == 0}[op]
        if not legal or (op in (12, 13, 14) and env["owner"][p] != x):
            self.fault[x] = 1
            return out
        nxt = (self.pc[x] + 1) & 511

        def arith(fn, u, v, sh=0):
            if fn == ADD: return (u + v) & 0xFFFF, (u + v) >> 16
            if fn == SUB: return (u - v) & 0xFFFF, int(u < v)
            if fn == SHL: return (u << sh) & 0xFFFF, (u << sh) >> 16 & 1
            if fn == SHR: return u >> sh, (u >> sh - 1) & 1 if sh else 0
            return {AND: u & v, OR: u | v, XOR: u ^ v, MOV: v}[fn], 0

        time = env["now"] >> (w >> 4 & 7) & 0xFFFF

        def zn(value): self.zf[x], self.nf[x] = int(value == 0), value >> 15

        if op == 0 and w == 1:
            self.halted[x] = 1
            return out
        if op == 1:
            value, carry = arith(w >> 5 & 7, r[a], r[b], w & 15)
            zn(value)
            self.cf[x] = carry
            if not w >> 4 & 1: r[a] = value
        if op == 2: r[a] = w & 255
        if op == 3: r[a] = (w & 255) << 8 | r[a] & 255
        if op == 4:
            imm = w & 0x3FF
            value, self.cf[x] = arith(ADD, r[a], (imm - 1024 if imm > 511 else imm) & 0xFFFF)
            zn(value)
            r[a] = value
        if op == 5: nxt = addr
        if op == 6 and [self.zf[x], not self.zf[x], self.cf[x], not self.cf[x], self.nf[x], not self.nf[x]][p]: nxt = addr
        if op == 7:
            r[a] = (r[a] - 1) & 0xFFFF
            if r[a]: nxt = addr
        if op == 8: r[a] = time
        if op == 9:
            pin = env["pins"] >> (w >> 4 & 31) & 1
            done = [(time - r[f]) & 0xFFFF < 0x8000, pin, not pin, not env["tx_empty"] >> x & 1,
                    not env["rx_full"] >> x & 1, self.flags[f], not self.flags[f], not env["rx_empty"] >> x & 1][p]
            if not done: return out
        if op == 10:
            fifo = "rx" if w >> 9 & 1 else "tx"
            if env[fifo + "_empty"] >> x & 1: return out
            r[a] = env[fifo + "_data"][x]
            out[fifo + "_pop"] = 1 << x
        if op == 11:
            to = f if w >> 9 & 1 else x
            if env["rx_full"] >> to & 1: return out
            out["rx_push"], out["rx_wdata"] = 1 << to, r[a]
        if op == 12:
            value = r[w >> 5 & 3]
            if f == DATA: self.data[p] = value
            if f == PERIOD: self.period[p] = value
            if f == COUNT: self.count[p] = value & 31
            if f == CONTROL:
                out["port_cancel"] |= (value & 1) << p
                out["port_flag_clr"] = (value >> 1 & 1) << p
        if op == 13:
            if env["port_full"] >> p & 1: return out
            out["port_arm"], out["port_t"] = 1 << p, r[f]
        if op == 14:
            names = ("port_busy", "port_full", "port_ready", "port_late", "port_overrun")
            value = sum((env[s] >> p & 1) << i for i, s in enumerate(names)) if f == STATUS else env["port_rx"][p]
            zn(value)
            r[w >> 5 & 3] = value
            if f != STATUS: out["port_rx_read"] = 1 << p
        if op == 15: self.flags[b] = w >> 10 & 1
        self.pc[x] = nxt
        return out


def random_word(x):
    def r(n): return random.randrange(n)
    mine = 4 * r(2) + x if random.random() < 0.997 else r(8)
    return random.choice([
        lambda: NOP,
        lambda: ALU(r(6), r(4), r(4), nw=r(2)), lambda: ALU(r(6), r(4), r(4)), lambda: ALU(6 + r(2), r(4), sh=r(16), nw=r(2)),
        lambda: LDI(r(4), r(256)), lambda: LUI(r(4), r(256)), lambda: ADDI(r(4), r(1024)), lambda: ADDI(r(4), r(1024)),
        lambda: JMP(r(512)), lambda: BR(r(6), r(512)), lambda: BR(r(6), r(512)), lambda: DJNZ(r(4), r(512)), lambda: NOW(r(4), r(8)),
        lambda: WAIT(TIME, r(32)), lambda: WAIT(1 + r(2), r(19)), lambda: WAIT(random.choice([3, 4, 7])), lambda: WAIT(5 + r(2), r(4) << 3),
        lambda: PULL(r(4), r(2)), lambda: PUSH(r(4), random.choice([None, 0, 1, 2, 3])),
        lambda: PSET(mine, r(4), r(4)), lambda: PARM(mine, r(4)), lambda: PGET(r(4), mine, r(3)),
        lambda: FLAG(r(2), r(4)), lambda: HALT if r(40) == 0 else NOP, lambda: r(65536) if r(40) == 0 else NOP,
    ])()


@cocotb.test()
async def random_programs_match_the_model(dut):
    seen = set()
    for _ in range(25):
        dut.run.value = 0
        # 4 programs jump anywhere in all 512 slots, so every port is owned by whoever the round says
        mem = [random_word(random.randrange(4)) for _ in range(512)]
        starts = [random.randrange(512) for _ in range(4)]
        await setup(dut, {0: mem}, starts=(0, 0, 0, 0), run=0)
        regs = [[random.randrange(65536) for _ in range(4)] for _ in range(4)]
        for x in range(4):
            for r in range(4):
                dut.u_regfile.regs[x * 4 + r].value = regs[x][r]
        dut.start.value = sum(s << 9 * p for p, s in enumerate(starts))
        await clocks(dut, 2)
        model = Model(mem, starts, regs)
        dut.run.value = 0b1111
        await FallingEdge(dut.clk)
        for i in range(1500):
            env = {k: random.randrange(1 << n) for k, n in (("now", 24), ("pins", 19), ("tx_empty", 4), ("rx_empty", 4), ("rx_full", 4),
                   ("port_busy", 8), ("port_full", 8), ("port_ready", 8), ("port_late", 8), ("port_overrun", 8))}
            env["tx_data"] = [random.randrange(65536) for _ in range(4)]
            env["rx_data"] = [random.randrange(65536) for _ in range(4)]
            env["port_rx"] = [random.randrange(65536) for _ in range(8)]
            x = int(dut.ctx.value)
            word = mem[model.pc[x]]
            owner = [random.randrange(4) for _ in range(8)]
            if word >> 12 in (12, 13, 14) and random.random() < 0.998:
                owner[word >> 9 & 7] = x
            env["owner"] = owner
            for k, v in env.items():
                if k == "owner":
                    dut.port_owner.value = sum(o << 2 * p for p, o in enumerate(v))
                elif isinstance(v, list):
                    getattr(dut, k).value = sum(d << 16 * i for i, d in enumerate(v))
                else:
                    getattr(dut, k).value = v
            await Timer(1, "ns")
            if not (model.halted[x] or model.fault[x]):
                seen.add(word >> 12)
            want = model.step(x, env)
            for k, v in want.items():
                assert int(getattr(dut, k).value) == v, f"clock {i} program {x} word {word:#06x}: {k}"
            await FallingEdge(dut.clk)
            where = f"clock {i} program {x} word {word:#06x}"
            assert [pc(dut, p) for p in range(4)] == model.pc, where
            assert [[reg(dut, p, r) for r in range(4)] for p in range(4)] == model.regs, where
            for name, bits in (("z", model.zf), ("n", model.nf), ("c", model.cf), ("halted", model.halted),
                               ("fault", model.fault), ("flags", model.flags)):
                assert int(getattr(dut, name).value) == sum(int(v) << i for i, v in enumerate(bits)), f"{where}: {name}"
            assert int(dut.port_data.value) == sum(v << 16 * i for i, v in enumerate(model.data)), where
            assert int(dut.port_period.value) == sum(v << 16 * i for i, v in enumerate(model.period)), where
            assert int(dut.port_count.value) == sum(v << 5 * i for i, v in enumerate(model.count)), where
            if all(h or f for h, f in zip(model.halted, model.fault)):
                break
    assert seen == set(range(16)), f"types never run: {set(range(16)) - seen}"
