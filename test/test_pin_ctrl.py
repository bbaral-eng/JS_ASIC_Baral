# Unit tests for src/pin_ctrl.v alone (no clock: the switchboard is pure wiring).
# Run from test/:  make -B TOPLEVEL=pin_ctrl COCOTB_TEST_MODULES=test_pin_ctrl

import random

import cocotb
from cocotb.triggers import Timer


OUT_PINS = 14
IN_PINS = 13


class Board:
    def __init__(self, dut):
        self.dut = dut
        self.ports = [dict(out_start=0, in_start=0, trig_sel=0, width=0, out_en=0,
                           open_drain=0, pin_out=0) for _ in range(8)]
        self.ui = 0
        self.uio = 0

    def port(self, p, **kw):
        self.ports[p].update(kw)

    async def apply(self):
        packed = dict(out_start=0, in_start=0, trig_sel=0, width=0, out_en=0, open_drain=0, pin_out=0)
        size = dict(out_start=4, in_start=4, trig_sel=4, width=2, out_en=1, open_drain=1, pin_out=8)
        for p, cfg in enumerate(self.ports):
            for name, bits in size.items():
                packed[name] |= (cfg[name] & ((1 << bits) - 1)) << (p * bits)
        for name, val in packed.items():
            getattr(self.dut, name).value = val
        self.dut.ui_sync.value = self.ui
        self.dut.uio_sync.value = self.uio
        await Timer(1, unit="ns")

    def outputs(self):
        d = self.dut
        return int(d.uo_pins.value), int(d.uio_out.value), int(d.uio_oe.value)

    def pin_level(self, p):
        return (int(self.dut.pin_level.value) >> (p * 8)) & 0xFF

    def trig_in(self, p):
        return (int(self.dut.trig_in.value) >> p) & 1

    def model(self):
        val, drv, od = [0] * OUT_PINS, [0] * OUT_PINS, [0] * OUT_PINS
        for cfg in self.ports:
            if not cfg["out_en"]:
                continue
            for k in range(1 << cfg["width"]):
                pin = cfg["out_start"] + k
                if pin < OUT_PINS:
                    val[pin] = (cfg["pin_out"] >> k) & 1
                    drv[pin] = 1
                    od[pin] = cfg["open_drain"]
        uo = sum(val[8 + i] << i for i in range(6))
        uio_out = sum((val[i] & (1 - od[i])) << i for i in range(8))
        uio_oe = sum((drv[i] & (1 - (od[i] & val[i]))) << i for i in range(8))
        in_pins = self.uio | ((self.ui >> 3) << 8)
        levels = [(in_pins >> cfg["in_start"]) & 0xFF for cfg in self.ports]
        trigs = [(in_pins >> cfg["trig_sel"]) & 1 for cfg in self.ports]
        return (uo, uio_out, uio_oe), levels, trigs


@cocotb.test()
async def test_nothing_driven_by_default(dut):
    b = Board(dut)
    for p in range(8):
        b.port(p, pin_out=0xFF)
    await b.apply()
    assert b.outputs() == (0, 0, 0), "ports with out_en = 0 must not drive any pin"


@cocotb.test()
async def test_one_pin_on_uo(dut):
    b = Board(dut)
    b.port(1, out_start=9, out_en=1, pin_out=1)
    await b.apply()
    assert b.outputs() == (0b000010, 0, 0), "port 1 at pin 9 should drive uo[3] only"
    b.port(1, pin_out=0xFE)
    await b.apply()
    assert b.outputs() == (0, 0, 0), "only bit 0 of the port counts at width 0"


@cocotb.test()
async def test_one_pin_on_uio(dut):
    b = Board(dut)
    b.port(0, out_start=3, out_en=1, pin_out=1)
    await b.apply()
    assert b.outputs() == (0, 0b00001000, 0b00001000)
    b.port(0, pin_out=0)
    await b.apply()
    assert b.outputs() == (0, 0, 0b00001000), "driving 0 still turns the pin on"


@cocotb.test()
async def test_group_of_4_adjacent_pins(dut):
    b = Board(dut)
    b.port(2, out_start=4, width=2, out_en=1, pin_out=0b1010)
    await b.apply()
    assert b.outputs() == (0, 0b10100000, 0b11110000)


@cocotb.test()
async def test_group_of_8_crosses_uio_into_uo(dut):
    b = Board(dut)
    b.port(6, out_start=4, width=3, out_en=1, pin_out=0b11011001)
    await b.apply()
    uo, uio_out, uio_oe = b.outputs()
    assert uio_out == 0b10010000 and uio_oe == 0b11110000, "low 4 bits land on pins 4-7"
    assert uo == 0b001101, "high 4 bits land on pins 8-11 (uo[5:2])"


@cocotb.test()
async def test_group_cut_off_past_pin_13(dut):
    b = Board(dut)
    b.port(3, out_start=12, width=3, out_en=1, pin_out=0xFF)
    await b.apply()
    assert b.outputs() == (0b110000, 0, 0), "only pins 12 and 13 exist"


@cocotb.test()
async def test_highest_port_wins_a_shared_pin(dut):
    b = Board(dut)
    b.port(2, out_start=3, out_en=1, pin_out=1)
    b.port(5, out_start=3, out_en=1, pin_out=0)
    await b.apply()
    assert b.outputs() == (0, 0, 0b00001000), "port 5 (value 0) beats port 2 (value 1)"


@cocotb.test()
async def test_two_ports_on_neighbour_pins(dut):
    b = Board(dut)
    b.port(4, out_start=8, out_en=1, pin_out=1)
    b.port(6, out_start=9, out_en=1, pin_out=1)
    await b.apply()
    assert b.outputs() == (0b000011, 0, 0)


@cocotb.test()
async def test_open_drain_pulls_low_or_lets_go(dut):
    b = Board(dut)
    b.port(0, out_start=2, out_en=1, open_drain=1, pin_out=0)
    b.port(1, out_start=5, out_en=1, pin_out=1)
    await b.apply()
    assert b.outputs() == (0, 0b00100000, 0b00100100), "0: pin 2 on and low; pin 5 normal"
    b.port(0, pin_out=1)
    await b.apply()
    assert b.outputs() == (0, 0b00100000, 0b00100000), "1: pin 2 lets go; pin 5 unchanged"


@cocotb.test()
async def test_open_drain_ignored_on_uo(dut):
    b = Board(dut)
    b.port(0, out_start=10, out_en=1, open_drain=1, pin_out=1)
    await b.apply()
    assert b.outputs() == (0b000100, 0, 0), "uo pins can't let go, so they push"


@cocotb.test()
async def test_pin_level_slides_from_in_start(dut):
    b = Board(dut)
    b.port(2, in_start=9)
    b.ui = 0b10010000
    b.uio = 0xFF
    await b.apply()
    assert b.pin_level(2) == 0b00001001, "bit 0 = pin 9 (ui[4]), bit 3 = pin 12 (ui[7]), rest 0"


@cocotb.test()
async def test_two_ports_read_one_pin(dut):
    b = Board(dut)
    b.port(0, out_start=2, out_en=1, open_drain=1, pin_out=0)
    b.port(0, in_start=2)
    b.port(3, in_start=2)
    for level in (0, 1):
        b.uio = level << 2
        await b.apply()
        assert b.pin_level(0) & 1 == level and b.pin_level(3) & 1 == level, \
            "I2C: the driving port and a second port both hear SDA"


@cocotb.test()
async def test_trig_in_follows_trig_sel(dut):
    b = Board(dut)
    b.port(4, trig_sel=10)
    b.port(7, trig_sel=1)
    b.ui = 1 << 5
    b.uio = 0
    await b.apply()
    assert b.trig_in(4) == 1 and b.trig_in(7) == 0
    b.ui = 0
    b.uio = 1 << 1
    await b.apply()
    assert b.trig_in(4) == 0 and b.trig_in(7) == 1


@cocotb.test()
async def test_host_pins_never_reach_ports(dut):
    b = Board(dut)
    for p in range(8):
        b.port(p, in_start=p, trig_sel=p)
    b.ui = 0b00000111
    b.uio = 0
    await b.apply()
    assert all(b.pin_level(p) == 0 for p in range(8)), "ui[2:0] belong to the host"
    assert int(dut.trig_in.value) == 0


@cocotb.test()
async def test_random_against_model(dut):
    rng = random.Random(7)
    b = Board(dut)
    for _ in range(400):
        for p in range(8):
            b.port(p, out_start=rng.randrange(14), in_start=rng.randrange(13),
                   trig_sel=rng.randrange(13), width=rng.randrange(4),
                   out_en=rng.randrange(2), open_drain=rng.randrange(2),
                   pin_out=rng.randrange(256))
        b.ui = rng.randrange(256)
        b.uio = rng.randrange(256)
        await b.apply()
        want_out, want_levels, want_trigs = b.model()
        assert b.outputs() == want_out, f"outputs differ for {b.ports}"
        assert [b.pin_level(p) for p in range(8)] == want_levels
        assert [b.trig_in(p) for p in range(8)] == want_trigs
