# Runs the programs in firmware/ on the whole chip, against a model of the device on the other end.
# The FIFOs don't exist yet, so the test forces the CPU's FIFO wires. RTL only.
# Run from test/:  make -B COCOTB_TEST_MODULES=test_firmware

import random

import cocotb
from cocotb.handle import Force
from cocotb.triggers import FallingEdge, RisingEdge

from chip import *


class Fifos:
    """4 TX and 4 RX FIFOs, 4 numbers deep, like the real ones will be."""

    def __init__(self, dut):
        self.cpu = dut.user_project.u_cpu
        self.to_chip, self.tx, self.rx, self.from_chip = ([[] for _ in range(4)] for _ in range(4))
        self._drive()
        cocotb.start_soon(self._run(dut.clk))

    def _drive(self):
        cpu = self.cpu
        cpu.tx_empty.value = Force(sum((not f) << p for p, f in enumerate(self.tx)))
        cpu.rx_full.value = Force(sum((len(f) >= 4) << p for p, f in enumerate(self.rx)))
        cpu.rx_empty.value = Force(sum((not f) << p for p, f in enumerate(self.rx)))
        cpu.tx_data.value = Force(sum((f[0] if f else 0) << 16 * p for p, f in enumerate(self.tx)))
        cpu.rx_data.value = Force(sum((f[0] if f else 0) << 16 * p for p, f in enumerate(self.rx)))

    async def _run(self, clk):
        cpu = self.cpu
        while True:
            await FallingEdge(clk)
            pop, push = int(cpu.tx_pop.value), int(cpu.rx_push.value)
            number = int(cpu.rx_wdata.value) if push else None
            await RisingEdge(clk)
            for p in range(4):
                if pop >> p & 1:
                    self.tx[p].pop(0)
                if push >> p & 1:
                    self.rx[p].append(number)
                elif self.rx[p]:
                    self.from_chip[p].append(self.rx[p].pop(0))
                if self.to_chip[p] and len(self.tx[p]) < 4:
                    self.tx[p].append(self.to_chip[p].pop(0))
            self._drive()


async def ready(dut):
    chip = Chip(dut)
    fifos = Fifos(dut)
    await chip.start()
    return chip, fifos


async def wait_for(chip, done, limit):
    for _ in range(limit):
        if done():
            return
        await chip.clocks(1)
    assert False, f"not done after {limit} clocks"


async def uart_send(chip, bytes_, bit=434.0, pin=8, stop=1):
    chip.pin_in(pin, 1)
    await chip.clocks(1000)
    edge = float(chip.now)
    for byte in bytes_:
        for level in [0] + [byte >> i & 1 for i in range(8)] + [stop]:
            chip.pin_in(pin, level)
            edge += bit
            await chip.until(round(edge))
        chip.pin_in(pin, 1)
        if not stop:
            edge += 2 * bit
            await chip.until(round(edge))


@cocotb.test()
async def uart_tx_sends_with_no_gaps(dut):
    chip, fifos = await ready(dut)
    await chip.load_asm(0, "uart_tx.asm")
    sent = [random.randrange(256) for _ in range(6)]
    got, starts = [], []
    listener = cocotb.start_soon(uart_listen(chip, 8, 7, 434, got, starts))
    await chip.run(1)
    fifos.to_chip[0] += sent
    await wait_for(chip, lambda: len(got) == 6, 40000)
    await chip.clocks(9000)
    fifos.to_chip[0].append(0x5A)
    await listener
    assert got == sent + [0x5A]
    assert [b - a for a, b in zip(starts[:6], starts[1:6])] == [4340] * 5
    assert await chip.cpu_state() == dict(halted=0, fault=0, flags=0)
    assert await chip.read(0, READ_STATUS) >> 3 & 1 == 0, "never late"


@cocotb.test()
async def uart_rx_hears_fast_slow_and_broken_senders(dut):
    chip, fifos = await ready(dut)
    chip.pin_in(8, 1)
    await chip.load_asm(1, "uart_rx.asm", at=200)
    await chip.run(0b0010)
    sent = []
    for speed in (1.0, 0.97, 1.03):
        bytes_ = [random.randrange(256) for _ in range(4)] + [0x00, 0xFF]
        await uart_send(chip, bytes_, 434 * speed)
        sent += bytes_
    await chip.clocks(1000)
    assert fifos.from_chip[1] == sent
    assert (await chip.cpu_state())["flags"] == 0
    await uart_send(chip, [0x00], stop=0)
    await uart_send(chip, [0x77])
    await chip.clocks(1000)
    assert fifos.from_chip[1] == sent + [0x77], "the broken frame is dropped, the next one arrives"
    assert (await chip.cpu_state())["flags"] == 0b1000


@cocotb.test()
async def uart_both_ways_at_once(dut):
    chip, fifos = await ready(dut)
    chip.pin_in(8, 1)
    await chip.load_asm(0, "uart_tx.asm")
    await chip.load_asm(1, "uart_rx.asm", at=100)
    await chip.run(0b0011)
    out, back = [random.randrange(256) for _ in range(5)], [random.randrange(256) for _ in range(5)]
    got, starts = [], []
    listener = cocotb.start_soon(uart_listen(chip, 8, 5, 434, got, starts))
    fifos.to_chip[0] += out
    await uart_send(chip, back)
    await listener
    await chip.clocks(1000)
    assert got == out and fifos.from_chip[1] == back


@cocotb.test()
async def spi_controller_talks_to_a_device(dut):
    chip, fifos = await ready(dut)
    answers = [random.randrange(256) for _ in range(5)]
    heard, ups = [], []

    async def device():
        for answer in answers:
            while chip.uo_pin(10):
                await chip.clocks(1)
            bits, i = [], 7
            chip.pin_in(8, answer >> i & 1)
            last = 0
            while not chip.uo_pin(10):
                sck = chip.uo_pin(8)
                if sck and not last:
                    bits.append(chip.uo_pin(9))
                    ups.append(chip.now)
                if last and not sck and i:
                    i -= 1
                    chip.pin_in(8, answer >> i & 1)
                last = sck
                await chip.clocks(1)
            heard.append(sum(b << 7 - k for k, b in enumerate(bits)) if len(bits) == 8 else bits)

    await chip.load_asm(3, "spi_controller.asm", at=300)
    assert chip.uo_pin(10) == 1, "CS rests high before the program starts"
    cocotb.start_soon(device())
    await chip.run(0b1000)
    sent = [random.randrange(256) for _ in range(5)]
    fifos.to_chip[3] += sent
    await wait_for(chip, lambda: len(fifos.from_chip[3]) == 5, 5000)
    assert heard == sent
    assert fifos.from_chip[3] == answers
    assert {b - a for a, b in zip(ups[:8], ups[1:8])} == {8}, "SCK is 8 clocks = 6.25 MHz"


class I2cDevice:
    """An I2C target with both wires pulled up. Checks the rules of the bus while it listens."""

    def __init__(self, chip, address, stretch=0):
        self.chip, self.address, self.stretch = chip, address, stretch
        self.events, self.hold_scl, self.hold_sda = [], 0, False
        cocotb.start_soon(self._run())

    async def _run(self):
        chip, last, bits, active, sda_changed = self.chip, (1, 1), [], False, 0
        while True:
            await FallingEdge(chip.dut.clk)
            out, enable = chip.uio()
            assert not enable & out & 3, "open-drain pins must never push a 1"
            scl = int(not enable & 1 and not self.hold_scl)
            sda = int(not enable >> 1 & 1 and not self.hold_sda)
            self.hold_scl = max(0, self.hold_scl - 1)
            chip.dut.uio_in.value = scl | sda << 1
            (old_scl, old_sda), last = last, (scl, sda)
            if scl and old_scl and sda != old_sda:
                self.events.append("STOP" if sda else "START")
                bits, active = [], not sda
                self.first = True
            if not active:
                continue
            if scl and not old_scl and len(bits) < 8:
                bits.append(sda)
            elif scl and not old_scl:
                bits.append("ack")
            if old_scl and not scl:
                if len(bits) == 8:
                    byte = sum(b << 7 - i for i, b in enumerate(bits))
                    self.events.append(byte)
                    self.hold_sda = not self.first or byte == self.address << 1
                    self.first = False
                    self.hold_scl = self.stretch
                elif len(bits) == 9:
                    bits, self.hold_sda = [], False
                    self.hold_scl = self.stretch


def message(*bytes_):
    return [b << 8 | (i == len(bytes_) - 1) for i, b in enumerate(bytes_)]


@cocotb.test()
@cocotb.parametrize(stretch=[0, 700])
async def i2c_write_to_a_device(dut, stretch):
    """stretch = clocks the device holds SCL low after every falling edge."""
    chip, fifos = await ready(dut)
    dut.uio_in.value = 3
    device = I2cDevice(chip, 0x42, stretch)
    await chip.load_asm(0, "i2c_write.asm")
    await chip.run(1)
    await chip.clocks(2000)
    assert device.events == [], "quiet bus until there is something to send"

    fifos.to_chip[0] += message(0x84, 0xA5, 0x00, 0xFF) + message(0x84, 0x3C)
    await wait_for(chip, lambda: device.events.count("STOP") == 2, 120000)
    assert device.events == ["START", 0x84, 0xA5, 0x00, 0xFF, "STOP", "START", 0x84, 0x3C, "STOP"]
    assert (await chip.cpu_state())["flags"] == 0

    device.events.clear()
    fifos.to_chip[0] += message(0x50, 0x11, 0x22) + message(0x84, 0x77)
    await wait_for(chip, lambda: device.events.count("STOP") == 2, 120000)
    assert device.events == ["START", 0x50, "STOP", "START", 0x84, 0x77, "STOP"], "nobody at 0x28: stop, then carry on"
    assert await chip.cpu_state() == dict(halted=0, fault=0, flags=1)
    assert await chip.read(0, READ_STATUS) >> 3 & 1 == 0 and await chip.read(1, READ_STATUS) >> 3 & 1 == 0, "never late"
