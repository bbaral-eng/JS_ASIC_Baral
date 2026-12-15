#!/usr/bin/env python3
"""Assembler for the 4-program CPU: text in, 16-bit words out. Instructions: docs/isa.md. Syntax: tools/README.md.

    python tools/asm.py firmware/uart_tx.asm                  show the listing
    python tools/asm.py firmware/uart_tx.asm --at 128 -o x.hex
    python tools/asm.py --dis x.hex                           words back to text
"""

import argparse
import ast
import operator
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import isa

SLOTS = 512
MATH = ["ADD", "SUB", "AND", "OR", "XOR", "MOV", "SHL", "SHR"]
CONDITIONS = ["Z", "!Z", "C", "!C", "N", "!N"]
WAITS = ["time", "high", "low", "tx_data", "rx_room", "set", "clear", "rx_data"]
PSET_FIELDS = ["data", "period", "count", "control"]
PGET_FIELDS = ["status", "time", "data"]
MODES = ["drive", "shift_out", "shift_in", "capture"]
EDGES = ["time", "rise", "fall", "any"]

USAGE = {
    "NOP": "NOP", "HALT": "HALT",
    "LDI": "LDI rd, 0..255", "LUI": "LUI rd, 0..255", "SET": "SET rd, 0..65535", "ADDI": "ADDI rd, -512..511",
    "JMP": "JMP label", "BR": "BR Z|!Z|C|!C|N|!N, label", "DJNZ": "DJNZ rd, label",
    "NOW": "NOW rd [, scale]",
    "WAIT": "WAIT time, rs [, scale] | high, pin | low, pin | set, flag | clear, flag | tx_data | rx_data | rx_room",
    "PULL": "PULL rd [, other]", "PUSH": "PUSH rs [, program]",
    "PSET": "PSET port, data|period|count|control, rs", "PARM": "PARM port, rs",
    "PGET": "PGET rd, port, status|time|data", "FLAG": "FLAG set|clear, flag",
    "CMP": "CMP rd, rs", "TST": "TST rd, rs",
    **{name: f"{name} rd, rs" for name in MATH[:6]}, **{name: f"{name} rd, 0..15" for name in MATH[6:]},
}


class AsmError(Exception):
    pass


@dataclass
class Program:
    start: int = 0
    words: list = field(default_factory=list)
    ports: dict = field(default_factory=dict)
    labels: dict = field(default_factory=dict)
    listing: list = field(default_factory=list)

    def hex(self):
        return f"@{self.start:03X}\n" + "".join(f"{word:04X}\n" for word in self.words)


OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.floordiv,
             ast.FloorDiv: operator.floordiv}


def evaluate(text, names):
    def walk(node):
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return node.value
        if isinstance(node, ast.Name):
            if node.id not in names:
                raise AsmError(f"'{node.id}' is not a known name or label")
            if not isinstance(names[node.id], int):
                raise AsmError(f"'{node.id}' is {names[node.id]}, a number is needed here")
            return names[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            left, right = walk(node.left), walk(node.right)
            if right == 0 and isinstance(node.op, (ast.Div, ast.FloorDiv)):
                raise AsmError(f"'{text}' divides by 0")
            return OPERATORS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -walk(node.operand)
        raise AsmError(f"'{text}' is not a number")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError:
        raise AsmError(f"'{text}' is not a number") from None
    return walk(tree.body)


class Operands:
    def __init__(self, name, args, names):
        self.name, self.args, self.names = name, args, names

    def count(self, low, high=None):
        if not low <= len(self.args) <= (high or low):
            raise AsmError(f"wrong number of operands, use: {USAGE[self.name]}")

    def text(self, i):
        value = self.names.get(self.args[i], self.args[i])
        return value if isinstance(value, str) else self.args[i]

    def numbered(self, i, letter, last, what):
        match = re.fullmatch(rf"{letter}(\d+)", self.text(i), re.I)
        if not match or int(match.group(1)) > last:
            raise AsmError(f"'{self.args[i]}' is not a {what} ({letter}0..{letter}{last})")
        return int(match.group(1))

    def reg(self, i): return self.numbered(i, "r", 3, "register")
    def port(self, i): return self.numbered(i, "p", 7, "port")

    def num(self, i, low, high, what="number"):
        value = evaluate(self.text(i), self.names)
        if not low <= value <= high:
            raise AsmError(f"{what} {self.args[i]}{'' if self.args[i] == str(value) else f' = {value}'} does not fit, must be {low}..{high}")
        return value

    def slot(self, i): return self.num(i, 0, SLOTS - 1, "address")

    def pick(self, i, options, what):
        text = self.args[i].replace(" ", "").lower()
        for k, option in enumerate(options):
            if option.lower() == text:
                return k
        raise AsmError(f"'{self.args[i]}' is not a {what} ({', '.join(options)})")


def encode(name, args, names):
    """One instruction -> list of words (SET can take 2)."""
    base, _, suffix = name.partition(".")
    o = Operands(base, args, names)
    if base not in USAGE or (suffix and (suffix != "NW" or base not in MATH)):
        raise AsmError(f"'{name}' is not an instruction")

    if base in MATH:
        o.count(2)
        fn, nw = MATH.index(base), int(bool(suffix))
        if fn >= isa.SHL:
            return [isa.ALU(fn, o.reg(0), sh=o.num(1, 0, 15, "shift"), nw=nw)]
        return [isa.ALU(fn, o.reg(0), o.reg(1), nw=nw)]
    if base in ("CMP", "TST"):
        o.count(2)
        return [isa.ALU(isa.SUB if base == "CMP" else isa.AND, o.reg(0), o.reg(1), nw=1)]
    if base in ("NOP", "HALT"):
        o.count(0)
        return [getattr(isa, base)]
    if base in ("LDI", "LUI"):
        o.count(2)
        return [getattr(isa, base)(o.reg(0), o.num(1, 0, 255))]
    if base == "SET":
        o.count(2)
        rd, value = o.reg(0), o.num(1, 0, 65535)
        return [isa.LDI(rd, value & 255)] + ([isa.LUI(rd, value >> 8)] if value > 255 else [])
    if base == "ADDI":
        o.count(2)
        return [isa.ADDI(o.reg(0), o.num(1, -512, 511))]
    if base == "JMP":
        o.count(1)
        return [isa.JMP(o.slot(0))]
    if base == "BR":
        o.count(2)
        return [isa.BR(o.pick(0, CONDITIONS, "condition"), o.slot(1))]
    if base == "DJNZ":
        o.count(2)
        return [isa.DJNZ(o.reg(0), o.slot(1))]
    if base == "NOW":
        o.count(1, 2)
        return [isa.NOW(o.reg(0), o.num(1, 0, 7, "scale") if len(args) > 1 else 0)]
    if base == "WAIT":
        o.count(1, 3)
        kind = o.pick(0, WAITS, "thing to wait for")
        o.count(*{isa.TIME: (2, 3), isa.TX_DATA: (1, 1), isa.RX_ROOM: (1, 1), isa.RX_DATA: (1, 1)}.get(kind, (2, 2)))
        if kind == isa.TIME:
            return [isa.WAIT(kind, o.reg(1) << 3 | (o.num(2, 0, 7, "scale") if len(args) > 2 else 0))]
        if kind in (isa.HIGH, isa.LOW):
            return [isa.WAIT(kind, o.num(1, 0, 18, "pin"))]
        if kind in (isa.FLAG_SET, isa.FLAG_CLEAR):
            return [isa.WAIT(kind, o.num(1, 0, 3, "flag") << 3)]
        return [isa.WAIT(kind)]
    if base == "PULL":
        o.count(1, 2)
        return [isa.PULL(o.reg(0), int(len(args) > 1 and o.pick(1, ["other"], "source") == 0))]
    if base == "PUSH":
        o.count(1, 2)
        return [isa.PUSH(o.reg(0), o.num(1, 0, 3, "program") if len(args) > 1 else None)]
    if base == "PSET":
        o.count(3)
        return [isa.PSET(o.port(0), o.pick(1, PSET_FIELDS, "port field"), o.reg(2))]
    if base == "PARM":
        o.count(2)
        return [isa.PARM(o.port(0), o.reg(1))]
    if base == "PGET":
        o.count(3)
        return [isa.PGET(o.reg(0), o.port(1), o.pick(2, PGET_FIELDS, "port field"))]
    o.count(2)
    return [isa.FLAG(1 - o.pick(0, ["set", "clear"], "flag action"), o.num(1, 0, 3, "flag"))]


def port_setup(rest, names):
    """.port p0 mode=shift_out out=8 idle=1 -> (0, settings for the host)"""
    parts = rest.split()
    if not parts:
        raise AsmError("use: .port p0 mode=shift_out out=8 idle=1")
    number = Operands(".port", parts[:1], names).port(0)
    setup = dict(mode=0, msb=0, out_start=0, in_start=0, trig_sel=0, width=0, out_en=0, open_drain=0,
                 scale=0, trig_mode=0, idle=0)
    limits = {"out": ("out_start", 13), "in": ("in_start", 12), "clock": ("trig_sel", 12), "msb": ("msb", 1),
              "open_drain": ("open_drain", 1), "scale": ("scale", 7), "idle": ("idle", 255)}
    for part in parts[1:]:
        key, equals, text = part.partition("=")
        o = Operands(".port", [text], names)
        if not equals or not text:
            raise AsmError(f"'{part}' should look like name=value")
        if key == "mode":
            setup["mode"] = o.pick(0, MODES, "mode")
        elif key == "edge":
            setup["trig_mode"] = o.pick(0, EDGES, "edge")
        elif key == "pins":
            if o.num(0, 1, 8, "pins") not in (1, 2, 4, 8):
                raise AsmError("pins must be 1, 2, 4 or 8")
            setup["width"] = (1, 2, 4, 8).index(o.num(0, 1, 8))
        elif key in limits:
            name, high = limits[key]
            setup[name] = o.num(0, 0, high, key)
            if key == "out":
                setup["out_en"] = 1
        else:
            raise AsmError(f"'{key}' is not a port setting (mode, edge, pins, {', '.join(limits)})")
    if setup["open_drain"] and setup["out_start"] + (1 << setup["width"]) > 8:
        raise AsmError("open_drain only works on pins 0..7")
    return number, setup


def assemble(text, at=0, name="input"):
    """Pass 1 finds where every label lands. Pass 2 turns each line into words."""
    program = Program(start=at)
    names, lines, errors = {}, [], []
    here = at

    def fail(number, source, error):
        errors.append(f"{name}:{number}: {error}\n    {source.strip()}")

    def define(key, value):
        if not re.fullmatch(r"[A-Za-z_]\w*", key) or re.fullmatch(r"[rp]\d+", key, re.I):
            raise AsmError(f"'{key}' can't be used as a name")
        if key in names:
            raise AsmError(f"'{key}' is already defined")
        names[key] = value

    for number, source in enumerate(text.splitlines(), 1):
        try:
            code = source.split(";")[0].strip()
            label = re.match(r"(\w+)\s*:\s*", code)
            if label:
                define(label.group(1), here)
                program.labels[label.group(1)] = here
                code = code[label.end():]
            constant = re.match(r"(\w+)\s*=\s*(.+)", code)
            if constant:
                value = constant.group(2).strip()
                define(constant.group(1), value.lower() if re.fullmatch(r"[rp]\d+", value, re.I) else evaluate(value, names))
                code = ""
            if code.lower().startswith(".port"):
                port, setup = port_setup(code[5:], names)
                if port in program.ports:
                    raise AsmError(f"p{port} is already set up")
                program.ports[port] = setup
                code = ""
            mnemonic, _, rest = code.partition(" ")
            args = [a.strip() for a in rest.split(",")] if rest.strip() else []
            size = 0 if not code else 1
            if mnemonic.upper() == "SET":
                size = len(encode("SET", args, names))
            lines.append((number, source, here, mnemonic.upper(), args))
            here += size
        except AsmError as error:
            fail(number, source, error)

    for number, source, slot, mnemonic, args in lines:
        words = []
        try:
            if mnemonic == ".WORD":
                words = [Operands(".word", args, names).num(0, 0, 65535)] if len(args) == 1 else []
                if not words:
                    raise AsmError("use: .word 0x1234")
            elif mnemonic:
                words = encode(mnemonic, args, names)
                port = words[0] >> 9 & 7
                if words[0] >> 12 in (12, 13, 14) and port not in program.ports:
                    raise AsmError(f"p{port} has no .port line, the host would not know its mode or pins")
        except AsmError as error:
            fail(number, source, error)
        program.words += words
        program.listing.append((slot, words, source.rstrip()))
    if here > SLOTS:
        errors.append(f"{name}: ends at slot {here - 1}, the last one is {SLOTS - 1}")
    if not errors and not program.words:
        errors.append(f"{name}: no instructions")
    if errors:
        raise AsmError("\n".join(errors))
    return program


def assemble_file(path, at=0):
    return assemble(Path(path).read_text(), at, str(path))


def show(program):
    out = []
    for slot, words, source in program.listing:
        for i, word in enumerate(words or [None]):
            left = f"{slot + i:3d}  {word:04X}" if word is not None else " " * 9
            out.append(f"{left}  {source if i == 0 else ''}".rstrip())
    return "\n".join(out)


def disassemble(word):
    """One word -> text that assembles back to the same word. Invalid words become .word"""
    op, rd, rs = word >> 12, f"r{word >> 10 & 3}", f"r{word >> 8 & 3}"
    p, fld, low2 = f"p{word >> 9 & 7}", word >> 7 & 3, f"r{word >> 5 & 3}"
    top3, addr, scale = word >> 9 & 7, word & 511, word >> 4 & 7
    comma_scale = f", {scale}" if scale else ""
    signed = (word & 1023) - (1024 if word & 512 else 0)
    fn, nw = word >> 5 & 7, word >> 4 & 1
    alias = {(isa.SUB, 1): "CMP", (isa.AND, 1): "TST"}.get((fn, nw), MATH[fn] + ".NW" * nw)
    text = {
        0: "HALT" if word & 1 else "NOP",
        1: f"{alias} {rd}, {word & 15 if fn >= isa.SHL else rs}",
        2: f"LDI {rd}, {word & 255}",
        3: f"LUI {rd}, {word & 255}",
        4: f"ADDI {rd}, {signed}",
        5: f"JMP {addr}",
        6: f"BR {(CONDITIONS + ['?', '?'])[top3]}, {addr}",
        7: f"DJNZ {rd}, {addr}",
        8: f"NOW {rd}{comma_scale}",
        9: "WAIT " + [f"time, r{fld}{comma_scale}", f"high, {word >> 4 & 31}", f"low, {word >> 4 & 31}", "tx_data",
                      "rx_room", f"set, {fld}", f"clear, {fld}", "rx_data"][top3],
        10: f"PULL {rd}" + ", other" * (word >> 9 & 1),
        11: f"PUSH {rd}" + (f", {fld}" if word >> 9 & 1 else ""),
        12: f"PSET {p}, {PSET_FIELDS[fld]}, {low2}",
        13: f"PARM {p}, r{fld}",
        14: f"PGET {low2}, {p}, {(PGET_FIELDS + ['?'])[fld]}",
        15: f"FLAG {'set' if word >> 10 & 1 else 'clear'}, {word >> 8 & 3}",
    }[op]
    mnemonic, _, rest = text.partition(" ")
    try:
        if encode(mnemonic, rest.split(", ") if rest else [], {}) == [word]:
            return text
    except AsmError:
        pass
    return f".word 0x{word:04X}"


def read_hex(text):
    """.hex text -> {slot: word}"""
    words, slot = {}, 0
    for token in text.split():
        if token.startswith("@"):
            slot = int(token[1:], 16)
        else:
            words[slot] = int(token, 16)
            slot += 1
    return words


def main():
    parser = argparse.ArgumentParser(description="Assembler for the 4-program CPU")
    parser.add_argument("file")
    parser.add_argument("--at", type=lambda s: int(s, 0), default=0, help="first slot (0-511), default 0")
    parser.add_argument("-o", "--output", help="write a .hex file")
    parser.add_argument("--dis", action="store_true", help="the file is a .hex, turn it back into text")
    args = parser.parse_args()
    try:
        if args.dis:
            for slot, word in read_hex(Path(args.file).read_text()).items():
                print(f"{slot:3d}  {word:04X}  {disassemble(word)}")
            return
        program = assemble_file(args.file, args.at)
    except (AsmError, OSError) as error:
        sys.exit(str(error))
    print(show(program))
    print(f"\n{len(program.words)} words, slots {args.at}-{args.at + len(program.words) - 1}")
    if args.output:
        Path(args.output).write_text(program.hex())


if __name__ == "__main__":
    main()
