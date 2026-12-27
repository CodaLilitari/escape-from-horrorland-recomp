"""Differential checks for a small set of game functions, entirely local."""
import hashlib
import struct
import subprocess

import pefile
from unicorn import UC_ARCH_X86, UC_MODE_32, UC_PROT_EXEC, UC_PROT_READ, UC_PROT_WRITE, Uc
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDI,
    UC_X86_REG_EDX, UC_X86_REG_EFLAGS, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP,
)

STACK = 0x02000000
SP = STACK + 0x3800
STOP = 0x03000000
ARG = STACK + 0x3C00
REGS = (UC_X86_REG_EAX, UC_X86_REG_EDX, UC_X86_REG_EBX, UC_X86_REG_ECX)


def cases():
    # The game reads a C string from the stack. Include long names that roll
    # over, mixed-case hex literals, non-ASCII bytes and nested suffixes.
    empty = (0, 0, 0, 0)
    samples = [b'', b'0', b'_', b'a_b_c', b'a__b', b'___', b'foo_', b'0xabc', b'0X10',
               b'0x80000000', b'0xFFFFFFFF', b'0x12a', b'\x80', b'\xff\x81',
               b'Purse', b'purse', b'abc_0xDEAD', b'map_door_42']
    samples.extend(b'A' * i for i in range(1, 65))
    samples.extend(f'item_{i}_left'.encode() for i in range(24))
    for name in samples:
        yield 0x41B2D0, b'h ' + name, empty, name
    for value in [b'', b'0', b'abadde', b'000010', b'Ff', b'9', b'ffB0', b'1234de',
                  b'015', b'123456789abcdef', b'FFFFFFFF', b'80000000']:
        yield 0x41B270, b'x ' + value, empty, value


def original(image, base, vectors):
    cpu = Uc(UC_ARCH_X86, UC_MODE_32)
    cpu.mem_map(base, (len(image) + 4095) & ~4095, UC_PROT_READ | UC_PROT_EXEC)
    cpu.mem_write(base, image)
    cpu.mem_map(STACK, 0x4000, UC_PROT_READ | UC_PROT_WRITE)
    cpu.mem_map(STOP, 4096, UC_PROT_READ | UC_PROT_EXEC)
    for address, wire, args, data in vectors:
        cpu.mem_write(STACK, bytes(0x4000))
        cpu.mem_write(SP, struct.pack('<II', STOP, ARG))
        cpu.mem_write(ARG, data + b'\0')
        for reg in (UC_X86_REG_EBP, UC_X86_REG_ESI, UC_X86_REG_EDI):
            cpu.reg_write(reg, 0)
        for reg, value in zip(REGS, args, strict=True):
            cpu.reg_write(reg, value & 0xffffffff)
        cpu.reg_write(UC_X86_REG_ESP, SP)
        cpu.reg_write(UC_X86_REG_EFLAGS, 2)
        cpu.emu_start(address, STOP, count=10000, timeout=250000)
        if cpu.reg_read(UC_X86_REG_EIP) != STOP:
            raise RuntimeError(f'Original function at {address:#x} did not return for {wire!r}')
        yield address, cpu.reg_read(UC_X86_REG_EAX), cpu.reg_read(UC_X86_REG_ESP) - SP


def check(work, profile, host, trace=None):
    exe = (work / 'input' / profile['exe']).read_bytes()
    if len(exe) != profile['size'] or hashlib.sha256(exe).hexdigest() != profile['sha256']:
        raise ValueError('Recheck the original executable in input/')
    vectors = list(cases())
    with pefile.PE(data=exe) as pe:
        expected = list(original(pe.get_memory_mapped_image(), pe.OPTIONAL_HEADER.ImageBase, vectors))
    lines = b''.join(wire + b'\n' for _, wire, _, _ in vectors)
    cmd = [host, '--probe']
    if trace:
        cmd += ['--trace', trace]
    result = subprocess.run(cmd, input=lines, cwd=work,
                            capture_output=True, timeout=30, check=True)
    if result.stderr:
        raise RuntimeError(result.stderr.decode('ascii', 'replace')[-600:])
    rows = result.stdout.splitlines()
    if not rows or len(rows) != len(expected):
        raise RuntimeError(f'Expected {len(expected)} results, saw {len(rows)}')
    for i, (line, reference) in enumerate(zip(rows, expected, strict=True)):
        fn, eax, stack = line.split()
        actual = int(fn, 16), int(eax, 16), int(stack)
        if actual != reference or actual[2] != 4:
            raise AssertionError(f'Case {i} differed. C produced {actual}, x86 produced {reference}')
    return dict(cases=len(rows), sha256=hashlib.sha256(b'\n'.join(rows)).hexdigest())
