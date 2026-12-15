# Unit tests for src/timed_port.v alone (the test plays the time counter).
# Run from test/:  make -B TOPLEVEL=timed_port COCOTB_TEST_MODULES=test_timed_port

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge


SYNC = 2   # pin_in.v delay: the port sees the real pin 2 clocks late


class Port:
    # level_fn / trig_fn describe the REAL pin at time `now`; the port sees them SYNC clocks later
    def __init__(self, dut, start_now=0, level_fn=None, trig_fn=None,
                 scale=0, width=0, trig_mode=0, idle=0):
        self.dut = dut
        self.t24 = start_now
        self.now = start_now & 0xFFFF
        self.level_fn = level_fn or (lambda now: 0)
        self.trig_fn = trig_fn or (lambda now: 0)
        self.cfg = dict(scale=scale, width=width, trig_mode=trig_mode, idle=idle)

    def _drive_inputs(self):
        seen = (self.t24 - SYNC) & 0xFFFF
        self.dut.pin_level.value = self.level_fn(seen)
        self.dut.trig_in.value = self.trig_fn(seen)

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
        for sig in (dut.arm, dut.t, dut.data, dut.mode, dut.count, dut.period, dut.msb_first,
                    dut.cancel, dut.rx_read, dut.flag_clr):
            sig.value = 0
        for name, val in self.cfg.items():
            getattr(dut, name).value = val
        dut.now.value = self.t24
        self._drive_inputs()
        dut.rst_n.value = 0
        for _ in range(3):
            await RisingEdge(dut.clk)
        dut.rst_n.value = 1
        cocotb.start_soon(self._tick())

    async def _tick(self):
        while True:
            await RisingEdge(self.dut.clk)
            self.t24 = (self.t24 + 1) & 0xFFFFFF
            self.now = self.t24 & 0xFFFF
            self.dut.now.value = self.t24
            self._drive_inputs()

    async def wait_until(self, n):
        while self.now != n:
            await FallingEdge(self.dut.clk)

    async def arm(self, t, data, mode, count=1, period=0, msb=0):
        dut = self.dut
        dut.t.value, dut.data.value, dut.mode.value = t, data, mode
        dut.count.value, dut.period.value, dut.msb_first.value = count, period, msb
        dut.arm.value = 1
        await FallingEdge(dut.clk)
        dut.arm.value = 0

    async def pulse(self, name):
        sig = getattr(self.dut, name)
        sig.value = 1
        await FallingEdge(self.dut.clk)
        sig.value = 0

    def pin(self):
        return int(self.dut.pin_out.value) & 1

    def pins(self):
        return int(self.dut.pin_out.value)


async def record(port, clocks):
    trace = {}
    for _ in range(clocks):
        await FallingEdge(port.dut.clk)
        trace[port.now] = port.pin()
    return trace


def expected_frame(t, bits, period):
    # bit i is on the pin from now = t + 1 + i*period (1-clock lag, same as DRIVE)
    exp = {}
    for i, b in enumerate(bits):
        for k in range(period):
            exp[(t + 1 + i * period + k) & 0xFFFF] = b
    return exp


@cocotb.test()
async def test_shift_out_uart_frame(dut):
    port = Port(dut)
    await port.start()
    await FallingEdge(dut.clk)
    byte = 0xB2
    frame = (1 << 9) | (byte << 1)          # stop(1), 8 data bits, start(0)
    bits = [(frame >> i) & 1 for i in range(10)]
    t, period = 50, 8
    await port.wait_until(20)
    await port.arm(t, frame, mode=1, count=10, period=period)
    trace = await record(port, 150)
    for now, want in expected_frame(t, bits, period).items():
        assert trace[now] == want, f"now={now}: pin={trace[now]}, expected {want}"
    assert all(trace[n] == 1 for n in trace if n > t + 10 * period), "pin should hold the stop bit"


@cocotb.test()
async def test_drive_ignores_count(dut):
    port = Port(dut)
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=30, data=0b01, mode=0, count=10, period=4)
    trace = await record(port, 100)
    assert all(v == 0 for n, v in trace.items() if n <= 30)
    assert all(v == 1 for n, v in trace.items() if n > 30), "DRIVE must not shift"


@cocotb.test()
async def test_shift_out_across_rollover(dut):
    port = Port(dut, start_now=65500)
    await port.start()
    await FallingEdge(dut.clk)
    t, period = 65530, 4
    bits = [1, 0, 1, 1]
    data = sum(b << i for i, b in enumerate(bits))
    await port.arm(t, data, mode=1, count=4, period=period)
    trace = await record(port, 60)
    for now, want in expected_frame(t, bits, period).items():
        assert trace[now] == want, f"now={now}: pin={trace[now]}, expected {want}"


SHIFT_IN = 2


@cocotb.test()
async def test_sample_exact_clock(dut):
    port = Port(dut, level_fn=lambda now: 1 if now == 50 else 0)
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=50, data=0, mode=SHIFT_IN, count=1)
    assert int(dut.ready.value) == 0
    await port.wait_until(60)
    assert int(dut.rx_data.value) >> 15 == 1, "should read the level present at now = T"
    assert int(dut.ready.value) == 1
    assert port.pin() == 0, "SHIFT_IN must not drive the pin"


@cocotb.test()
async def test_sample_reads_zero_and_read_clears_ready(dut):
    port = Port(dut, level_fn=lambda now: 1 if now < 40 else 0)
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=20, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(30)
    assert int(dut.rx_data.value) >> 15 == 1 and int(dut.ready.value) == 1
    await port.arm(t=50, data=0xFFFF, mode=SHIFT_IN, count=1)
    assert int(dut.ready.value) == 1, "an arm alone does not clear ready"
    await port.pulse("rx_read")
    assert int(dut.ready.value) == 0, "reading rx_data clears ready"
    await port.wait_until(60)
    assert int(dut.rx_data.value) >> 15 == 0, "a 0 reading must be stored too"
    assert int(dut.ready.value) == 1


@cocotb.test()
async def test_shift_in_uart_byte(dut):
    # other device sends 0xB2 LSB first, 8 clocks per bit, bit i from now = 40 + 8i
    byte, start, period = 0xB2, 40, 8
    port = Port(dut, level_fn=lambda now: (byte >> ((now - start) // period)) & 1
                if start <= now < start + 8 * period else 1)
    await port.start()
    await FallingEdge(dut.clk)
    t = start + period // 2                 # sample mid-bit
    await port.arm(t, data=0, mode=SHIFT_IN, count=8, period=period)
    await port.wait_until(t + 7 * period + SYNC)   # last sample happens on this clock's edge
    assert int(dut.ready.value) == 0, "ready before the last bit"
    await port.wait_until(t + 7 * period + SYNC + 1)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) >> 8 == byte, f"rx_data={int(dut.rx_data.value):#06x}"
    assert port.pin() == 0, "SHIFT_IN must not drive the pin"


@cocotb.test()
async def test_shift_in_16_bits_exact_clocks(dut):
    # each 1-bit is on the pin only at its exact sample clock, so early, late,
    # or extra samples all change the result
    word, t, period = 0xA5C3, 30, 5
    sample_at = {(t + i * period): (word >> i) & 1 for i in range(16)}
    port = Port(dut, level_fn=lambda now: sample_at.get(now, 0))
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t, data=0xFFFF, mode=SHIFT_IN, count=16, period=period)
    await port.wait_until(t + 16 * period + 10)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == word, f"rx_data={int(dut.rx_data.value):#06x}"


CAPTURE = 3


def step(edges, start=0):
    # level starts at `start` and flips at each now listed in `edges`
    def level(now):
        return start ^ (sum(1 for e in edges if now >= e) & 1)
    return level


@cocotb.test()
async def test_capture_rising_edge(dut):
    port = Port(dut, level_fn=step([105]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.wait_until(100)
    await port.arm(t=102, data=0, mode=CAPTURE)
    await port.wait_until(105 + SYNC)
    assert int(dut.ready.value) == 0, "ready before the edge"
    await port.wait_until(106 + SYNC)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 105, f"rx_data={int(dut.rx_data.value)}"
    assert port.pin() == 0, "CAPTURE must not drive the pin"


@cocotb.test()
async def test_capture_idle_high_no_fake_edge(dut):
    port = Port(dut, level_fn=step([210], start=1))
    await port.start()
    await FallingEdge(dut.clk)
    await port.wait_until(190)
    await port.arm(t=200, data=0, mode=CAPTURE)
    await port.wait_until(210 + SYNC)
    assert int(dut.ready.value) == 0, "a steady high pin is not an edge"
    await port.wait_until(211 + SYNC)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 210, f"rx_data={int(dut.rx_data.value)}"


@cocotb.test()
async def test_capture_ignores_edge_before_due(dut):
    port = Port(dut, level_fn=step([303, 320]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.wait_until(290)
    await port.arm(t=305, data=0, mode=CAPTURE)
    await port.wait_until(321 + SYNC)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 320, f"rx_data={int(dut.rx_data.value)}"


@cocotb.test()
async def test_capture_edge_on_due_clock(dut):
    port = Port(dut, level_fn=step([50]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=50, data=0, mode=CAPTURE)
    await port.wait_until(51 + SYNC)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 50, f"rx_data={int(dut.rx_data.value)}"


@cocotb.test()
async def test_capture_is_one_shot(dut):
    port = Port(dut, level_fn=step([40, 43, 47]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=30, data=0, mode=CAPTURE)
    await port.wait_until(60)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 40, "later edges must not overwrite the first"


@cocotb.test()
async def test_capture_pulse_width(dut):
    port = Port(dut, level_fn=step([105, 130]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=90, data=0, mode=CAPTURE)
    await port.wait_until(110)
    rise = int(dut.rx_data.value)
    await port.pulse("rx_read")
    await port.arm(t=port.now, data=0, mode=CAPTURE)
    assert int(dut.ready.value) == 0, "read cleared ready"
    await port.wait_until(140)
    fall = int(dut.rx_data.value)
    assert (rise, fall) == (105, 130), f"rise={rise} fall={fall}"
    assert fall - rise == 25


@cocotb.test()
async def test_capture_across_rollover(dut):
    port = Port(dut, start_now=65500, level_fn=lambda now: 1 if 3 <= now < 65000 else 0)
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=65530, data=0, mode=CAPTURE)
    await port.wait_until(10)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) == 3, f"rx_data={int(dut.rx_data.value)}"


@cocotb.test()
async def test_capture_waits_past_half_the_timer(dut):
    edge = 100 + 40000
    port = Port(dut, level_fn=step([edge]))
    await port.start()
    await FallingEdge(dut.clk)
    await port.arm(t=100, data=0, mode=CAPTURE)
    await port.wait_until(edge + SYNC + 1)
    assert int(dut.ready.value) == 1, "edge 40,000 clocks after T must still be caught"
    assert int(dut.rx_data.value) == edge, f"rx_data={int(dut.rx_data.value)}"


DRIVE, SHIFT_OUT = 0, 1


def check_levels(trace, spans):
    # spans: list of (first_now, last_now, level)
    for lo, hi, want in spans:
        for n in range(lo, hi + 1):
            assert trace[n] == want, f"now={n}: pin={trace[n]}, expected {want}"


@cocotb.test()
async def test_hold_back_to_back_drive(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 125))
    await port.arm(t=100, data=1, mode=DRIVE)
    await port.arm(t=104, data=0, mode=DRIVE)
    trace = await rec
    check_levels(trace, [(21, 100, 0), (101, 104, 1), (105, 140, 0)])


@cocotb.test()
async def test_hold_third_arm_dropped_when_full(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=100, data=1, mode=DRIVE)
    await port.arm(t=110, data=0, mode=DRIVE)
    await port.arm(t=120, data=1, mode=DRIVE)
    trace = await record(port, 140)
    check_levels(trace, [(101, 110, 1), (111, 160, 0)])


@cocotb.test()
async def test_hold_refill_on_finish_clock(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 75))
    await port.arm(t=50, data=1, mode=DRIVE)
    await port.arm(t=60, data=0, mode=DRIVE)
    await port.wait_until(50)
    await port.arm(t=70, data=1, mode=DRIVE)
    trace = await rec
    check_levels(trace, [(51, 60, 1), (61, 70, 0), (71, 90, 1)])


@cocotb.test()
async def test_hold_each_job_keeps_its_period(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 120))
    a_bits, a_t, a_p = [1, 0, 1, 0], 50, 8
    b_bits, b_t, b_p = [0, 1, 0], 100, 3
    await port.arm(a_t, sum(b << i for i, b in enumerate(a_bits)), mode=SHIFT_OUT, count=4, period=a_p)
    await port.wait_until(54)
    await port.arm(b_t, sum(b << i for i, b in enumerate(b_bits)), mode=SHIFT_OUT, count=3, period=b_p)
    trace = await rec
    exp = expected_frame(a_t, a_bits, a_p) | expected_frame(b_t, b_bits, b_p)
    for now, want in exp.items():
        assert trace[now] == want, f"now={now}: pin={trace[now]}, expected {want}"


@cocotb.test()
async def test_hold_back_to_back_shift_in(dut):
    a, b, start, period = 0xB2, 0x5C, 40, 8
    frame = a | (b << 8)
    port = Port(dut, level_fn=lambda now: (frame >> ((now - start) // period)) & 1
                if start <= now < start + 16 * period else 1)
    await port.start()
    await FallingEdge(dut.clk)
    ta = start + period // 2
    tb = ta + 8 * period
    await port.arm(ta, data=0, mode=SHIFT_IN, count=8, period=period)
    await port.arm(tb, data=0xFFFF, mode=SHIFT_IN, count=8, period=period)
    await port.wait_until(ta + 7 * period + SYNC + 1)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) >> 8 == a, f"first byte rx_data={int(dut.rx_data.value):#06x}"
    await port.wait_until(tb + 3 * period)
    assert int(dut.rx_data.value) >> 8 == a, "next job moving up must not erase the first result"
    await port.wait_until(tb + 7 * period + SYNC + 1)
    assert int(dut.rx_data.value) >> 8 == b, f"second byte rx_data={int(dut.rx_data.value):#06x}"


@cocotb.test()
async def test_msb_shift_out_spi_byte(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 80))
    byte, t, period = 0xB2, 50, 4
    bits = [(byte >> (7 - i)) & 1 for i in range(8)]
    await port.arm(t, byte << 8, mode=SHIFT_OUT, count=8, period=period, msb=1)
    trace = await rec
    for now, want in expected_frame(t, bits, period).items():
        assert trace[now] == want, f"now={now}: pin={trace[now]}, expected {want}"


@cocotb.test()
async def test_msb_shift_in_byte(dut):
    byte, start, period = 0xB2, 40, 8
    port = Port(dut, level_fn=lambda now: (byte >> (7 - (now - start) // period)) & 1
                if start <= now < start + 8 * period else 1)
    await port.start()
    await FallingEdge(dut.clk)
    t = start + period // 2
    await port.arm(t, data=0, mode=SHIFT_IN, count=8, period=period, msb=1)
    await port.wait_until(t + 7 * period + SYNC + 1)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) & 0xFF == byte, f"rx_data={int(dut.rx_data.value):#06x}"


@cocotb.test()
async def test_msb_each_queued_job_keeps_its_order(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 80))
    await port.arm(50, 0b0011, mode=SHIFT_OUT, count=4, period=4)
    await port.arm(70, 0x4001, mode=SHIFT_OUT, count=2, period=4, msb=1)
    trace = await rec
    exp = expected_frame(50, [1, 1, 0, 0], 4) | expected_frame(70, [0, 1], 4)
    for now, want in exp.items():
        assert trace[now] == want, f"now={now}: pin={trace[now]}, expected {want}"




@cocotb.test()
async def test_late_stays_clear_when_on_time(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=40, data=1, mode=DRIVE)
    await port.arm(t=60, data=0b1010, mode=SHIFT_OUT, count=4, period=5)
    await port.wait_until(100)
    assert int(dut.late.value) == 0


@cocotb.test()
async def test_late_set_when_armed_after_t_and_sticky(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(60)
    await port.arm(t=50, data=1, mode=DRIVE)
    await port.wait_until(63)
    assert int(dut.late.value) == 1
    assert port.pin() == 1, "a late job still runs"
    await port.arm(t=90, data=0, mode=DRIVE)
    await port.wait_until(100)
    assert int(dut.late.value) == 1, "LATE must stay set"
    await port.pulse("flag_clr")
    await port.wait_until(110)
    assert int(dut.late.value) == 0, "flag_clr clears it"


@cocotb.test()
async def test_late_not_set_by_waiting_capture(dut):
    port = Port(dut, level_fn=step([80]))
    await port.start()
    await port.wait_until(20)
    await port.arm(t=40, data=0, mode=CAPTURE)
    await port.wait_until(90)
    assert int(dut.rx_data.value) == 80
    assert int(dut.late.value) == 0, "waiting for an edge is not lateness"


@cocotb.test()
async def test_late_set_when_queued_job_passes_t(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=50, data=0b1111, mode=SHIFT_OUT, count=4, period=8)
    await port.arm(t=70, data=0, mode=DRIVE)
    await port.wait_until(74)
    assert int(dut.late.value) == 0, "first job is on time"
    await port.wait_until(80)
    assert int(dut.late.value) == 1, "second job's T passed while it waited in line"


@cocotb.test()
async def test_full_flag_and_dropped_arm(dut):
    port = Port(dut, level_fn=lambda now: 1 if now == 50 else 0)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 120))
    await port.arm(t=50, data=0, mode=SHIFT_IN, count=1)
    assert int(dut.full.value) == 0, "one job is not full"
    await port.arm(t=100, data=1, mode=DRIVE)
    assert int(dut.full.value) == 1, "two jobs is full"
    await port.wait_until(50 + SYNC)
    await port.arm(t=110, data=0, mode=DRIVE)
    assert int(dut.ready.value) == 1, "the SHIFT_IN finished on this clock"
    assert int(dut.full.value) == 1, "DRIVE@100 moved up, DRIVE@110 took the next slot"
    await port.arm(t=105, data=0, mode=DRIVE)
    assert int(dut.ready.value) == 1, "a dropped arm must not clear ready"
    assert int(dut.rx_data.value) >> 15 == 1
    trace = await rec
    check_levels(trace, [(101, 110, 1), (111, 140, 0)])


@cocotb.test()
async def test_cancel_frees_a_stuck_capture(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 120))
    await port.arm(t=30, data=0, mode=CAPTURE)
    assert int(dut.busy.value) == 1, "busy: a job is waiting"
    await port.arm(t=60, data=1, mode=DRIVE)
    assert int(dut.full.value) == 1
    await port.wait_until(50)
    await port.pulse("cancel")
    assert int(dut.full.value) == 0, "cancel empties both slots"
    assert int(dut.busy.value) == 0, "nothing left: not busy"
    await port.wait_until(90)
    await port.arm(t=100, data=1, mode=DRIVE)
    await port.wait_until(110)
    assert int(dut.busy.value) == 0, "DRIVE done: not busy"
    trace = await rec
    check_levels(trace, [(22, 100, 0), (101, 139, 1)])


@cocotb.test()
async def test_cancel_returns_pins_to_idle(dut):
    port = Port(dut, idle=0xFF)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=30, data=0, mode=SHIFT_OUT, count=8, period=10)
    await port.wait_until(50)
    assert int(dut.pin_out.value) & 1 == 0, "sending 0s"
    await port.pulse("cancel")
    assert int(dut.pin_out.value) == 0xFF and int(dut.busy.value) == 0
    await port.wait_until(150)
    assert int(dut.pin_out.value) == 0xFF, "nothing left to send"


@cocotb.test()
async def test_overrun_set_only_when_result_unread(dut):
    port = Port(dut)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=40, data=0, mode=SHIFT_IN, count=1)
    await port.arm(t=60, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(80)
    assert int(dut.overrun.value) == 1, "2nd result landed on an unread 1st"
    await port.pulse("flag_clr")
    assert int(dut.overrun.value) == 0
    await port.pulse("rx_read")
    await port.arm(t=100, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(110)
    await port.pulse("rx_read")
    await port.arm(t=120, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(140)
    assert int(dut.overrun.value) == 0, "results read in time: no overrun"
    assert int(dut.ready.value) == 1


@cocotb.test()
async def test_idle_level_after_reset(dut):
    port = Port(dut, idle=0xFF)
    await port.start()
    await port.wait_until(10)
    assert port.pins() == 0xFF, "pin starts at its idle level, not 0"


@cocotb.test()
async def test_capture_and_shift_in_use_the_same_pin_time(dut):
    port = Port(dut, level_fn=step([70, 120]))
    await port.start()
    await port.wait_until(20)
    await port.arm(t=60, data=0, mode=CAPTURE)
    await port.arm(t=119, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(80)
    assert int(dut.rx_data.value) == 70, "CAPTURE: pin rose at 70"
    await port.pulse("rx_read")
    await port.arm(t=120, data=0, mode=SHIFT_IN, count=1)
    await port.wait_until(119 + SYNC + 1)
    assert int(dut.rx_data.value) >> 15 == 1, "SHIFT_IN: pin still 1 at 119"
    await port.pulse("rx_read")
    await port.wait_until(125)
    assert int(dut.rx_data.value) >> 15 == 0, "SHIFT_IN: pin 0 at 120, where it fell"
    assert int(dut.overrun.value) == 0


@cocotb.test()
async def test_scale_shift_out_in_units_of_8_clocks(dut):
    port = Port(dut, scale=3)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 140))
    bits, t, period = [1, 0, 1, 1], 10, 2
    await port.arm(t, sum(b << i for i, b in enumerate(bits)), mode=SHIFT_OUT, count=4, period=period)
    trace = await rec
    for i, b in enumerate(bits):
        first = 8 * (t + i * period) + 1
        for n in range(first, first + 16):
            assert trace[n] == b, f"now={n}: pin={trace[n]}, expected {b}"


@cocotb.test()
async def test_scale_capture_reports_units(dut):
    port = Port(dut, scale=3, level_fn=step([85]))
    await port.start()
    await port.wait_until(20)
    await port.arm(t=5, data=0, mode=CAPTURE)
    await port.wait_until(100)
    assert int(dut.rx_data.value) == 85 >> 3


@cocotb.test()
async def test_scale_waits_past_the_16_bit_horizon(dut):
    port = Port(dut, scale=7)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=300, data=1, mode=DRIVE)
    await port.wait_until(300 * 128)
    assert port.pin() == 0, "38,400 clocks ahead: not yet"
    await port.wait_until(300 * 128 + 1)
    assert port.pin() == 1
    assert int(dut.late.value) == 0


def sck(first, gap, n):
    return lambda now: 1 if first <= now < first + gap * n and (now - first) % gap < gap // 2 else 0


@cocotb.test()
async def test_trigger_shift_in_on_rising_edges(dut):
    bits = [1, 0, 1, 1]
    data_fn = lambda now: bits[(now - 25) // 10] if 25 <= now < 65 else 0
    port = Port(dut, level_fn=data_fn, trig_fn=sck(30, 10, 4), trig_mode=1)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=9999, data=0, mode=SHIFT_IN, count=4)
    await port.wait_until(60 + SYNC)
    assert int(dut.ready.value) == 0, "ready before the 4th rising edge"
    await port.wait_until(61 + SYNC)
    assert int(dut.ready.value) == 1
    assert int(dut.rx_data.value) >> 12 == 0b1101, f"rx_data={int(dut.rx_data.value):#06x}"
    assert int(dut.late.value) == 0, "LATE only applies to time triggers"


@cocotb.test()
async def test_trigger_shift_out_on_falling_edges(dut):
    port = Port(dut, trig_fn=sck(30, 10, 4), trig_mode=2)
    await port.start()
    await port.wait_until(20)
    rec = cocotb.start_soon(record(port, 70))
    bits = [1, 0, 1, 1]
    await port.arm(t=0, data=sum(b << i for i, b in enumerate(bits)), mode=SHIFT_OUT, count=4)
    trace = await rec
    for i, b in enumerate(bits):
        first = 35 + 10 * i + SYNC + 1
        for n in range(first, first + 10 if i < 3 else first + 15):
            assert trace[n] == b, f"now={n}: pin={trace[n]}, expected {b}"
    assert all(trace[n] == 0 for n in range(22, 35 + SYNC + 1)), "nothing before the 1st falling edge"


@cocotb.test()
async def test_group_4_pins_shift_out_lsb_and_msb(dut):
    port = Port(dut, width=2)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=50, data=0xB2, mode=SHIFT_OUT, count=2, period=5)
    await port.arm(t=70, data=0xB200, mode=SHIFT_OUT, count=2, period=5, msb=1)
    seen = {}
    for _ in range(70):
        await FallingEdge(dut.clk)
        seen[port.now] = port.pins() & 0xF
    for lo, hi, want in [(51, 55, 0x2), (56, 70, 0xB), (71, 75, 0xB), (76, 89, 0x2)]:
        for n in range(lo, hi + 1):
            assert seen[n] == want, f"now={n}: pins={seen[n]:#x}, expected {want:#x}"


@cocotb.test()
async def test_group_8_pins_shift_in_and_drive(dut):
    word = {0: 0x34, 1: 0x12}
    port = Port(dut, width=3, level_fn=lambda now: word.get((now - 40) // 5, 0) if 40 <= now < 50 else 0)
    await port.start()
    await port.wait_until(20)
    await port.arm(t=42, data=0, mode=SHIFT_IN, count=2, period=5)
    await port.arm(t=80, data=0xA5, mode=DRIVE)
    await port.wait_until(90)
    assert int(dut.rx_data.value) == 0x1234, f"rx_data={int(dut.rx_data.value):#06x}"
    assert port.pins() == 0xA5, "DRIVE sets all 8 pins at once"
