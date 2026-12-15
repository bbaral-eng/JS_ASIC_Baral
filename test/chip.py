# Talks to the whole chip through its pins, with the temporary host stand-in (src/host_stub.v):
#   ui[0] = CS (low = selected), ui[1] = SCK, ui[2] = MOSI, uo[0] = MISO
#   one 24-bit frame = field (5 bits), port or program (3 bits), value (16 bits), written when CS rises

from pathlib import Path

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge

from asm import assemble_file

FIRMWARE = Path(__file__).resolve().parent.parent / "firmware"

HALF = 4  # clocks per SCK half period (SCK = clock / 8)

F_START, F_RUN, F_OWNER, F_JOB, F_PINS, F_SETUP, F_ADDR, F_READ, F_WORD, F_NONE = 0, 1, 2, 3, 4, 5, 6, 7, 8, 31
READ_DATA, READ_STATUS, READ_CPU, READ_WORD = range(4)
DRIVE, SHIFT_OUT, SHIFT_IN, CAPTURE = 0, 1, 2, 3


class Chip:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b001
        self.now = 0
        self.owner = {}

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
        self.tasks = [cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())]
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.uio_in.value = 0
        dut.rst_n.value = 0
        for _ in range(10):
            await RisingEdge(dut.clk)
        await FallingEdge(dut.clk)
        dut.rst_n.value = 1
        self.tasks.append(cocotb.start_soon(self._count()))
        await self.clocks(4)

    def stop(self):
        for task in self.tasks:
            task.cancel()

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

    async def setup(self, p, mode=DRIVE, msb=0, out_start=0, in_start=0, trig_sel=0, width=0, out_en=0,
                    open_drain=0, scale=0, trig_mode=0, idle=0):
        await self.frame(F_JOB, p, mode | msb << 7)
        await self.frame(F_SETUP, p, scale | trig_mode << 3 | idle << 8)
        # Pins last: the port must already rest at idle when it is connected, or the wire drops to 0 for a moment
        await self.frame(F_PINS, p, out_start | in_start << 4 | trig_sel << 8 | width << 12
                         | out_en << 14 | open_drain << 15)

    async def load(self, program, slot, words):
        await self.frame(F_ADDR, 0, slot)
        for word in words:
            await self.frame(F_WORD, 0, word)
        await self.frame(F_START, program, slot)

    async def owners(self, owner):
        await self.frame(F_OWNER, 0, sum(program << 2 * p for p, program in owner.items()))

    async def run(self, mask):
        await self.frame(F_RUN, 0, mask)

    async def read(self, p, what=READ_DATA):
        await self.frame(F_READ, p, what)
        return await self.frame(F_NONE, 0, 0)

    async def cpu_state(self):
        state = await self.read(0, READ_CPU)
        return dict(halted=state & 15, fault=state >> 4 & 15, flags=state >> 8 & 15)

    async def load_asm(self, program, path, at=0):
        """Assembles a firmware file, sets up its ports and puts it in the SRAM."""
        code = assemble_file(FIRMWARE / path, at)
        for p, setup in code.ports.items():
            await self.setup(p, **setup)
            self.owner[p] = program
        await self.owners(self.owner)
        await self.load(program, at, code.words)
        return code


async def uart_listen(chip, pin, count, bit, bytes_, starts):
    """Receives like a real UART: finds the falling edge, then looks at the middle of each bit."""
    while not chip.uo_pin(pin):
        await chip.clocks(1)
    for _ in range(count):
        while chip.uo_pin(pin):
            await chip.clocks(1)
        start = chip.now
        bits = []
        for i in range(10):
            await chip.until(start + i * bit + bit // 2)
            bits.append(chip.uo_pin(pin))
        assert bits[0] == 0 and bits[9] == 1, f"pin {pin}: bad start or stop bit {bits}"
        bytes_.append(sum(b << i for i, b in enumerate(bits[1:9])))
        starts.append(start)
