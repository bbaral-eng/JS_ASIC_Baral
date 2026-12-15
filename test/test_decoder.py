# Unit tests for src/cpu/decoder.v alone (no clock). Tries all 65536 possible instructions.
# Run from test/:  make -B TOPLEVEL=decoder COCOTB_TEST_MODULES=test_decoder

import cocotb
from cocotb.triggers import Timer


ADD, SUB, AND, OR, XOR, MOV, SHL, SHR = range(8)
B_RS, B_IMM, B_LUI, B_NOW, B_PULL, B_PGET = range(6)

# Layout from docs/isa.md, one letter per bit, [11:0]. 0 = unused, must be 0.
LAYOUT = {
    "SYS":  "00000000000h",
    "ALU":  "ddssfffnhhhh",
    "LDI":  "dd00iiiiiiii",
    "LUI":  "dd00iiiiiiii",
    "ADDI": "ddiiiiiiiiii",
    "JMP":  "000ttttttttt",
    "BR":   "kkkttttttttt",
    "DJNZ": "dd0ttttttttt",
    "NOW":  "dd000iii0000",
    "WAIT": "kkkppppp0000",
    "PULL": "ddo000000000",
    "PUSH": "ssocc0000000",
    "PSET": "pppkkss00000",
    "PARM": "pppss0000000",
    "PGET": "pppkkdd00000",
    "FLAG": "kkff00000000",
}
NAMES = list(LAYOUT)


def cut(word, name, letter):
    bits = [b for b, l in zip(f"{word & 0xFFF:012b}", LAYOUT[name]) if l == letter]
    return int("".join(bits), 2) if bits else 0


def expected(word):
    name = NAMES[word >> 12]
    get = lambda letter: cut(word, name, letter)
    e = dict(we=0, set_zn=0, set_c=0, bad=int(get("0") != 0))
    kind = get("k")

    if name == "ALU":
        fn = get("f")
        e.update(rd=get("d"), fn=fn, we=1 - get("n"), set_zn=1, set_c=1)
        if fn in (SHL, SHR):
            e.update(sh=get("h"))
            e["bad"] |= get("s") != 0
        else:
            e.update(rs=get("s"), b_sel=B_RS)
            e["bad"] |= get("h") != 0
    elif name == "LDI":
        e.update(rd=get("d"), fn=MOV, b_sel=B_IMM, imm=get("i"), we=1)
    elif name == "LUI":
        e.update(rd=get("d"), fn=MOV, b_sel=B_LUI, imm=get("i"), we=1)
    elif name == "ADDI":
        n = get("i")
        e.update(rd=get("d"), fn=ADD, b_sel=B_IMM, imm=(n - 1024 if n >= 512 else n) % 65536,
                 we=1, set_zn=1, set_c=1)
    elif name == "BR":
        e["bad"] |= kind > 5
    elif name == "DJNZ":
        e.update(rd=get("d"), fn=SUB, b_sel=B_IMM, imm=1, we=1)
    elif name == "NOW":
        e.update(rd=get("d"), fn=MOV, b_sel=B_NOW, we=1)
    elif name == "WAIT":
        arg = get("p")
        if kind == 0:
            e.update(rs=arg >> 3)
        if kind in (5, 6):
            e["bad"] |= arg & 7 != 0
        elif kind in (1, 2):
            e["bad"] |= arg > 18
        elif kind in (3, 4, 7):
            e["bad"] |= arg != 0
    elif name == "PULL":
        e.update(rd=get("d"), fn=MOV, b_sel=B_PULL, we=1)
    elif name == "PUSH":
        e.update(rs=get("s"))
        e["bad"] |= get("o") == 0 and get("c") != 0
    elif name == "PSET":
        e.update(rs=get("s"))
    elif name == "PARM":
        e.update(rs=get("s"))
    elif name == "PGET":
        e.update(rd=get("d"), fn=MOV, b_sel=B_PGET, we=1, set_zn=1)
        e["bad"] |= kind == 3
    elif name == "FLAG":
        e["bad"] |= kind > 1
    return name, {k: int(v) for k, v in e.items()}


async def decode(dut, word):
    dut.instr.value = word
    await Timer(1, "ns")


async def check(dut, word):
    await decode(dut, word)
    name, want = expected(word)
    got = {k: int(getattr(dut, k).value) for k in want}
    if want["bad"]:
        want, got = {"bad": 1}, {"bad": got["bad"]}
    assert got == want, f"{name} {word:#06x}: got {got}, expected {want}"
    return want["bad"]


def sweep(opcode):
    async def run(dut):
        valid = 0
        for low in range(4096):
            valid += not await check(dut, opcode << 12 | low)
        dut._log.info(f"{NAMES[opcode]}: {valid} valid of 4096")
        assert valid > 0
    run.__name__ = run.__qualname__ = f"type_{opcode:02d}_{NAMES[opcode]}"
    return cocotb.test()(run)


for _op in range(16):
    globals()[f"type_{_op:02d}"] = sweep(_op)


@cocotb.test()
async def hand_written_examples(dut):
    examples = {
        0x0000: dict(we=0, set_zn=0, set_c=0, bad=0),                                    # NOP
        0x0001: dict(we=0, set_zn=0, set_c=0, bad=0),                                    # HALT
        0x1300: dict(rd=0, rs=3, fn=ADD, b_sel=B_RS, we=1, set_zn=1, set_c=1, bad=0),    # ADD r0, r3
        0x1830: dict(rd=2, rs=0, fn=SUB, b_sel=B_RS, we=0, set_zn=1, set_c=1, bad=0),    # CMP r2, r0
        0x14C1: dict(rd=1, fn=SHL, sh=1, we=1, bad=0),                                   # SHL r1, 1
        0x24B2: dict(rd=1, fn=MOV, b_sel=B_IMM, imm=0x00B2, we=1, set_zn=0, bad=0),      # LDI r1, 0xB2
        0x3401: dict(rd=1, fn=MOV, b_sel=B_LUI, imm=0x0001, we=1, set_zn=0, bad=0),      # LUI r1, 0x01
        0x41B2: dict(rd=0, fn=ADD, b_sel=B_IMM, imm=434, we=1, set_zn=1, bad=0),         # ADDI r0, 434
        0x4600: dict(rd=1, fn=ADD, b_sel=B_IMM, imm=0xFE00, we=1, bad=0),                # ADDI r1, -512
        0x7805: dict(rd=2, fn=SUB, b_sel=B_IMM, imm=1, we=1, set_zn=0, set_c=0, bad=0),  # DJNZ r2, 5
        0x9100: dict(rs=2, we=0, bad=0),                                                 # WAIT time, r2
        0x9170: dict(rs=2, we=0, bad=0),                                                 # WAIT time, r2, scale 7
        0x9E00: dict(we=0, bad=0),                                                       # WAIT RX FIFO has data
        0x8470: dict(rd=1, fn=MOV, b_sel=B_NOW, we=1, bad=0),                            # NOW r1, scale 7
        0xA600: dict(rd=1, fn=MOV, b_sel=B_PULL, we=1, bad=0),                           # PULL r1, from another program
        0xC1A0: dict(rs=1, we=0, bad=0),                                                 # PSET p0, control, r1
        0x9520: dict(we=0, bad=0),                                                       # WAIT low, pin 18
        0x9530: dict(bad=1),                                                             # WAIT low, pin 19
        0xC0A0: dict(rs=1, we=0, bad=0),                                                 # PSET p0, period, r1
        0xDB80: dict(rs=3, we=0, bad=0),                                                 # PARM p5, r3
        0xE320: dict(rd=1, fn=MOV, b_sel=B_PGET, we=1, set_zn=1, set_c=0, bad=0),        # PGET r1, p1, data
        0xF700: dict(we=0, bad=0),                                                       # FLAG set, 3
    }
    for word, want in examples.items():
        await decode(dut, word)
        got = {k: int(getattr(dut, k).value) for k in want}
        assert got == want, f"{word:#06x}: got {got}, expected {want}"
