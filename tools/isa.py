# Every instruction as a Python function that returns its 16 bits (tables in docs/isa.md).

ADD, SUB, AND, OR, XOR, MOV, SHL, SHR = range(8)
Z, NZ, C, NC, N, NN = range(6)
TIME, HIGH, LOW, TX_DATA, RX_ROOM, FLAG_SET, FLAG_CLEAR, RX_DATA = range(8)
DATA, PERIOD, COUNT, CONTROL = range(4)
STATUS, CAPTURED, RECEIVED = range(3)
NOP, HALT = 0x0000, 0x0001


def ALU(fn, rd, rs=0, sh=0, nw=0): return 0x1000 | rd << 10 | rs << 8 | fn << 5 | nw << 4 | sh
def LDI(rd, num): return 0x2000 | rd << 10 | num
def LUI(rd, num): return 0x3000 | rd << 10 | num
def ADDI(rd, num): return 0x4000 | rd << 10 | num & 0x3FF
def JMP(addr): return 0x5000 | addr
def BR(cond, addr): return 0x6000 | cond << 9 | addr
def DJNZ(rd, addr): return 0x7000 | rd << 10 | addr
def NOW(rd, scale=0): return 0x8000 | rd << 10 | scale << 4
def WAIT(kind, arg=0): return 0x9000 | kind << 9 | arg << 4
def PULL(rd, other=0): return 0xA000 | rd << 10 | other << 9
def PUSH(rs, to=None): return 0xB000 | rs << 10 | (0 if to is None else 1 << 9 | to << 7)
def PSET(p, field, rs): return 0xC000 | p << 9 | field << 7 | rs << 5
def PARM(p, rs): return 0xD000 | p << 9 | rs << 7
def PGET(rd, p, field): return 0xE000 | p << 9 | field << 7 | rd << 5
def FLAG(op, f): return 0xF000 | op << 10 | f << 8


def CONST(rd, num): return [LDI(rd, num & 0xFF), LUI(rd, num >> 8)]
