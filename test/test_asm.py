# Tests for tools/asm.py, no simulator.   Run from test/:  python -m pytest test_asm.py

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from asm import AsmError, assemble, assemble_file, disassemble, read_hex
from test_decoder import expected

PORTS = "\n".join(f".port p{p}" for p in range(8)) + "\n"


def words(text, at=0):
    return assemble(PORTS + text, at).words


def test_all_65536_words_come_back_the_same():
    for word in range(65536):
        text = disassemble(word)
        assert words(text) == [word], f"{word:#06x} -> {text}"
        assert text.startswith(".word") == bool(expected(word)[1]["bad"]), f"{word:#06x} -> {text}: the decoder disagrees"


@pytest.mark.parametrize("text, word", [
    ("NOP", 0x0000), ("HALT", 0x0001), ("ADD r0, r3", 0x1300), ("CMP r2, r0", 0x1830), ("TST r1, r2", 0x1650),
    ("SHL r1, 1", 0x14C1), ("LDI r1, 0xB2", 0x24B2), ("LUI r1, 0x01", 0x3401), ("ADDI r0, 434", 0x41B2),
    ("ADDI r1, -512", 0x4600), ("JMP 8", 0x5008), ("BR !C, 5", 0x6605), ("BR N, 14", 0x680E), ("DJNZ r2, 5", 0x7805),
    ("NOW r1", 0x8400), ("NOW r1, 7", 0x8470), ("WAIT time, r2", 0x9100), ("WAIT time, r2, 7", 0x9170),
    ("WAIT low, 18", 0x9520), ("WAIT rx_data", 0x9E00), ("PULL r1", 0xA400), ("PULL r1, other", 0xA600),
    ("PUSH r1", 0xB400), ("PUSH r1, 3", 0xB780), ("PSET p0, period, r1", 0xC0A0), ("PSET p0, control, r1", 0xC1A0),
    ("PARM p5, r3", 0xDB80), ("PGET r1, p1, data", 0xE320), ("FLAG set, 3", 0xF700), ("flag clear, 3", 0xF300),
])
def test_worked_out_by_hand(text, word):
    assert words(text) == [word]


def test_labels_forward_back_and_moved():
    text = "a: JMP b\nNOP\nb:\n  DJNZ r0, a ; comment\nc: BR !Z, c"
    assert words(text) == [0x5002, 0x0000, 0x7000, 0x6203]
    assert words(text, at=100) == [0x5066, 0x0000, 0x7064, 0x6267]


def test_set_takes_1_or_2_words_and_labels_still_land_right():
    assert words("SET r1, 255\nSET r1, 256\nx: JMP x") == [0x24FF, 0x2400, 0x3401, 0x5003]


def test_names_and_arithmetic():
    assert words("BIT = 434\nT = r2\nOUT = p3\nSET r3, 10*BIT\nADDI T, -(BIT/2)\nPARM OUT, T")[:2] == words("SET r3, 4340")
    assert words("OUT = p3\nT = r2\nPARM OUT, T") == words("PARM p3, r2")


def test_port_lines():
    ports = assemble("PIN = 4\n.port p2 mode=shift_out out=PIN pins=4 msb=1 idle=255\n"
                     ".port p4 mode=shift_in in=10 clock=9 edge=rise scale=3\nNOP").ports
    off = dict(mode=0, msb=0, out_start=0, in_start=0, trig_sel=0, width=0, out_en=0, open_drain=0, scale=0, trig_mode=0, idle=0)
    assert ports == {2: {**off, "mode": 1, "out_start": 4, "width": 2, "msb": 1, "idle": 255, "out_en": 1},
                     4: {**off, "mode": 2, "in_start": 10, "trig_sel": 9, "trig_mode": 1, "scale": 3}}


@pytest.mark.parametrize("text, message", [
    ("LDI r1, 256", "256 does not fit, must be 0..255"), ("ADDI r1, 512", "must be -512..511"),
    ("LDI r4, 0", "'r4' is not a register"), ("ADD r0", "wrong number of operands, use: ADD rd, rs"),
    ("JMP nowhere", "'nowhere' is not a known name"), ("JMP 512", "must be 0..511"), ("FOO r1", "'FOO' is not an instruction"),
    ("BR X, 0", "'X' is not a condition"), ("WAIT low, 19", "must be 0..18"), ("WAIT tx_data, 1", "wrong number of operands"),
    ("SHL r0, 16", "must be 0..15"), ("a: NOP\na: NOP", "'a' is already defined"), ("r1 = 5", "can't be used as a name"),
    ("LDI r0, 1/0", "divides by 0"), ("LDI r0, 1 +", "is not a number"), ("PSET p0, speed, r0", "is not a port field"),
    ("N = 300\nLDI r0, N", "N = 300 does not fit"), ("CMP.NW r0, r1", "is not an instruction"),
    (".port p1", "p1 is already set up"), ("", "no instructions"), ("\n".join(["NOP"] * 513), "the last one is 511"),
    ("LDI r0, r1", "'r1' is not a known name"), ("X = r1\nLDI r0, X", "'r1' is not a known name"),
])
def test_clear_errors(text, message):
    with pytest.raises(AsmError, match=None) as error:
        words(text)
    assert message in str(error.value)


@pytest.mark.parametrize("line, message", [
    (".port p9", "not a port"), (".port p0 speed=1", "is not a port setting"), (".port p0 mode", "name=value"),
    (".port p0 out=14", "must be 0..13"), (".port p0 pins=3", "1, 2, 4 or 8"), (".port p0 out=8 open_drain=1", "pins 0..7"),
    ("PARM p0, r0", "p0 has no .port line"),
])
def test_clear_port_errors(line, message):
    with pytest.raises(AsmError) as error:
        assemble(line + "\nNOP")
    assert message in str(error.value)


def test_errors_name_every_bad_line():
    with pytest.raises(AsmError) as error:
        assemble("NOP\nFOO\nNOP\nLDI r0, 999", name="x.asm")
    assert "x.asm:2:" in str(error.value) and "x.asm:4:" in str(error.value)


def test_hex_file_round_trip():
    program = assemble_file(ROOT / "firmware/uart_tx.asm", at=300)
    assert read_hex(program.hex()) == {300 + i: w for i, w in enumerate(program.words)}


def test_every_firmware_file_assembles():
    files = sorted((ROOT / "firmware").glob("*.asm"))
    assert len(files) >= 5
    assert sum(len(assemble_file(f).words) for f in files) < 512
