"""Produce a version-locked PCRecomp build from a local Windows game disc."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import urllib.request
import zipfile

import pefile
import pycdlib

ROOT = Path(__file__).resolve().parent
PROFILE = json.loads((ROOT / 'profile.json').read_text(encoding='utf-8'))
PIN = 'a21419f672449b719a658c2edcc6c2bac198eaab'
ARCHIVE = '6e5dd443c589c2decff9e7ad4af66bdfbf7ba33141d1779d86fddfe236ae7d61'
URL = 'https://codeload.github.com/sp00nznet/pcrecomp/zip/' + PIN


def fail(message):
    raise SystemExit(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def external(path):
    path = path.expanduser().resolve()
    if path.is_relative_to(ROOT) or any((p / '.git').exists() for p in (path, *path.parents)):
        fail('Choose a private work directory outside all Git checkouts.')
    return path


def get_toolkit(work, archive):
    # Unpack only this exact public toolkit. Never retrieve a game.
    if archive:
        data = archive.read_bytes()
    else:
        print('Fetching sp00nznet/pcrecomp ' + PIN, flush=True)
        with urllib.request.urlopen(URL, timeout=45) as response:
            data = response.read(32 * 1024 * 1024)
    if digest(data) != ARCHIVE:
        fail('Unexpected PCRecomp archive checksum. Check the pinned commit and ZIP.')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(work)
    return work / ('pcrecomp-' + PIN)


class RawCD(io.RawIOBase):
    """A seekable ISO view of a single data track. Never unpack a whole image."""
    mode = 'rb'

    def __init__(self, stream):
        super().__init__()
        self.source = stream
        self.pos = 0
        size = stream.seek(0, 2)
        stream.seek(0)
        if not size or size % 2352 or size > 900 * 1024 ** 2 or stream.read(16)[15:] != b'\x01':
            fail('Expected a MODE1/2352 data track.')
        self.length = (size // 2352) * 2048

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        if whence not in (0, 1, 2):
            raise ValueError('Unknown seek mode')
        dest = (0, self.pos, self.length)[whence] + offset
        if dest < 0:
            raise ValueError('Negative CD offset')
        self.pos = dest
        return dest

    def readinto(self, target):
        left = min(len(target), self.length - self.pos)
        offset = 0
        while left > 0:
            sector, skip = divmod(self.pos, 2048)
            self.source.seek(sector * 2352 + 16 + skip)
            n = min(2048 - skip, left)
            data = self.source.read(n)
            if len(data) != n:
                raise EOFError('Incomplete MODE1 track')
            target[offset:offset+n] = data
            self.pos += n
            offset += n
            left -= n
        return offset


def cue_file(source):
    if source.stat().st_size > 65536:
        fail('Oversized CUE. Supply the data track directly.')
    cue = source.read_text(encoding='utf-8-sig')
    names = re.findall(r'^\s*FILE\s+"([^"\\/:]+)"\s+BINARY\s*$', cue, re.I | re.M)
    if (len(names) != 1 or not names[0].lower().endswith('.bin') or
            len(re.findall(r'^\s*TRACK\b', cue, re.I | re.M)) != 1 or
            not re.search(r'^\s*TRACK\s+0?1\s+MODE1/2352\s*$', cue, re.I | re.M) or
            not re.search(r'^\s*INDEX\s+0?1\s+00:00:00\s*$', cue, re.I | re.M)):
        fail('Expected a single MODE1/2352 BIN next to the CUE.')
    data = source.with_name(names[0]).resolve(strict=True)
    if data.parent != source.parent or not data.is_file():
        fail('Choose the matching BIN next to the CUE.')
    return data


def read_disc(stream, raw=False):
    disc = io.BufferedReader(RawCD(stream)) if raw else stream
    iso = pycdlib.PyCdlib()
    iso.open_fp(disc)
    try:
        name = '/SETUP/' + PROFILE['exe'].upper() + ';1'
        if iso.get_record(iso_path=name).data_length != PROFILE['size']:
            fail('Disc contains a different executable size.')
        out = io.BytesIO()
        iso.get_file_from_iso_fp(out, iso_path=name)
        return out.getvalue()
    finally:
        iso.close()


def get_input(source):
    if source.is_dir():
        files = [source / folder / name for folder in ('setup', 'SETUP', '')
                 for name in (PROFILE['exe'], PROFILE['exe'].upper())]
        source = next((p for p in files if p.is_file()), source)
    if source.suffix.lower() == '.cue':
        source = cue_file(source)
    ext = source.suffix.lower()
    if ext == '.zip':
        with zipfile.ZipFile(source) as z:
            images = [i for i in z.infolist() if i.filename.lower().endswith(('.bin', '.iso'))]
            if len(images) != 1 or images[0].file_size > 900 * 1024**2:
                fail('Supply one CD image or a ZIP containing one CD image.')
            # The ZipExtFile is seekable. Embedded paths are never extracted.
            with z.open(images[0]) as f:
                data = read_disc(f, images[0].filename.lower().endswith('.bin'))
    elif ext in ('.iso', '.bin'):
        with source.open('rb') as f:
            data = read_disc(f, ext == '.bin')
    elif ext == '.exe':
        with source.open('rb') as f:
            data = f.read(PROFILE['size'] + 1)
    else:
        fail('Supply the game EXE, disc folder, ISO, single-track BIN/CUE or zipped CD image.')
    if len(data) != PROFILE['size'] or digest(data) != PROFILE['sha256']:
        fail('Wrong game or unsupported revision. Expected ' + PROFILE['sha256'])
    return data


def generate(gen, entries, pe):
    def write(name, data):
        (gen / name).write_text(data, encoding='ascii', newline='\n')
    write('recomp_funcs.h', '#pragma once\n#include <stdint.h>\n' +
          ''.join(f'void sub_{va:08X}(void);\n' for va in entries))
    write('recomp_dispatch.c',
          '#include "recomp_types.h"\n#include "recomp_funcs.h"\n'
          'const recomp_dispatch_entry_t recomp_dispatch_table[] = {\n' +
          ''.join(f'    {{0x{va:08X}u, sub_{va:08X}}},\n' for va in entries) +
          '};\nconst uint32_t recomp_dispatch_count = %du;\n' % len(entries))
    p = PROFILE
    smk = [i.name.decode('ascii') for dll in pe.DIRECTORY_ENTRY_IMPORT
           if dll.dll.lower() == b'smackw32.dll' for i in dll.imports]
    if not all(s.startswith('_Smack') and s.replace('@','').replace('_','').isalnum()
                          for s in smk):
        fail('Unexpected video imports.')
    header = ['#pragma once', '#define GAME_ID "%s"' % p['id'],
              '#define GAME_FILE "input\\\\%s"' % p['exe'],
              '#define GAME_SHA "%s"' % p['sha256'],
              '#define GAME_SIZE %du' % p['size'],
              '#define IMAGE_BASE 0x%08Xu' % pe.OPTIONAL_HEADER.ImageBase,
              '#define NUM_ENTRIES %du' % len(entries)]
    for key in ('entry', 'winmain'):
        header.append(f'#define GAME_{key.upper()} 0x{p[key]:X}u')
    if smk:
        header.append('static native32_shim_t video_imports[] = {')
        header += ['    {"%s", video_unavailable, 0},' % s for s in smk]
        header.append('};')
    else:
        header.append('#define video_imports NULL')
    header.append(f'#define VIDEO_COUNT {len(smk)}u')
    write('profile.h', '\n'.join(header + ['']))


def translate(kit, exe, catalog, dest, roots):
    """Observe the pinned lifter without changing its output.

    Flag incomplete extents and unimplemented instructions conservatively
    at function granularity, including any aliases into an affected body.
    """
    sys.path[:0] = [str(kit / 'tools' / d) for d in ('lift', 'pe')]
    import drive32
    extent = drive32.true_extent
    emit = drive32.lift_function_linear
    uncertain, unsupported = set(), set()

    def watch_extent(md, code, start, address, *args, **kwargs):
        result = extent(md, code, start, address, *args, **kwargs)
        if not result[1]:
            uncertain.add(address)
        return result

    def watch_body(lifter, name, insns, leaders, address, **kwargs):
        body = emit(lifter, name, insns, leaders, address, **kwargs)
        aliases = kwargs.get('alias_entries') or ()
        if 'UNIMPLEMENTED:' in body:
            unsupported.update([address, *aliases])
        if address in uncertain:
            uncertain.update(aliases)
        return body

    drive32.true_extent, drive32.lift_function_linear = watch_extent, watch_body
    try:
        stats, entries = drive32.lift_image(str(exe), str(catalog), str(dest), seeds=roots, split=180)
    finally:
        drive32.true_extent, drive32.lift_function_linear = extent, emit
    dump(dest.parent / 'coverage.json',
         dict(unsupported=sorted(unsupported), uncertain=sorted(uncertain.intersection(entries))))
    return stats, entries


def lift(work, kit, exe):
    from capstone import __version__ as cap_version
    pe = pefile.PE(str(exe))
    opt = pe.OPTIONAL_HEADER
    if pe.FILE_HEADER.Machine != 0x14c or opt.ImageBase + opt.AddressOfEntryPoint != PROFILE['entry']:
        fail('Unexpected architecture or entry point.')
    catalog = work / 'catalog.json'
    subprocess.run([sys.executable, '-B', kit / 'tools/disasm/disasm32.py', exe, '-o', catalog],
                   check=True, cwd=work, timeout=360)
    gen = work / 'gen'
    gen.mkdir()
    # The CRT registers a small cleanup function indirectly via atexit.
    roots = [PROFILE['entry'], PROFILE['winmain'], *PROFILE['startup_seeds'], *PROFILE['runtime_seeds']]
    dest = gen / 'chunks'
    if dest.exists() or dest.is_symlink():
        fail('Expected a fresh output path.')
    stats, entries = translate(kit, exe, catalog, dest, roots)
    info = json.loads(catalog.read_text(encoding='utf-8'))
    result = dict(game=PROFILE['id'], sha256=PROFILE['sha256'], pcrecomp=PIN,
                  capstone=cap_version, pefile=pefile.__version__,
                  imports=info['iat_count'], catalog=info['stats'],
                  dispatch=len(entries), lift=stats)
    dump(work / 'lift.json', result)
    if (stats['errors'] or entries != sorted(set(entries)) or
            not set(roots + PROFILE['probes']).issubset(entries)):
        fail('Incomplete lift. Inspect the private lift.json.')
    if result != json.loads((ROOT / 'baseline.json').read_text(encoding='utf-8')):
        fail('Unexpected generation metrics. Compare lift.json with baseline.json.')
    boundary = 'RECOMP_ENTER(0x%08Xu);' % PROFILE['winmain']
    if not any(boundary in f.read_text(encoding='utf-8') for f in dest.glob('recomp_*.c')):
        fail('Missing WinMain entry instrumentation. Refusing to build.')
    generate(gen, entries, pe)
    print(json.dumps(result), flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('source', type=Path)
    ap.add_argument('--work', required=True, type=Path, help='new external directory')
    ap.add_argument('--toolkit-zip', type=Path, help='offline copy of the pinned GitHub ZIP')
    ap.add_argument('--lift-only', action='store_true', help='skip MSVC build and conformance')
    args = ap.parse_args()
    work = external(args.work)
    if work.exists():
        fail('Work path already exists. Choose a new directory.')
    work.mkdir(parents=True)
    data = get_input(args.source.resolve(strict=True))
    exe = work / 'input' / PROFILE['exe']
    exe.parent.mkdir()
    exe.write_bytes(data)
    kit = get_toolkit(work, args.toolkit_zip)
    lift(work, kit, exe)
    if not args.lift_only:
        subprocess.run([str(ROOT / 'build.cmd'), str(kit), str(work / 'gen'),
                        str(work / 'build'), PROFILE['id']], cwd=work, check=True, timeout=900)
        subprocess.run([sys.executable, ROOT / 'tools' / 'conformance.py', work],
                       check=True, cwd=work, timeout=90)


if __name__ == '__main__':
    main()
