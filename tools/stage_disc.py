# SPDX-License-Identifier: MIT
"""Stage a version-locked comparison player without installing anything."""
from __future__ import annotations

import argparse
from contextlib import contextmanager, ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
FILES = json.loads((ROOT / "media.json").read_text(encoding="ascii"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checked_path(path, kind):
    p = Path(os.path.abspath(path))
    require(not p.is_symlink() and p.resolve(strict=True) == p and
            (p.is_file() if kind == "file" else p.is_dir()), f"Missing or linked {kind} {p.name}")
    return p


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def local(name):
    if name.startswith("SETUP/"):
        return SETUP[name]
    return name


def verify(work, full=True, reuse=None):
    for name, (size, expected) in FILES.items():
        path = reuse / name if reuse is not None and reusable(name) else work / local(name)
        p = checked_path(path, "file")
        require(p.stat().st_size == size, f"Wrong size for {name}")
        if full or name.startswith("SETUP/"):
            require(digest(p) == expected, f"Damaged or unsupported file {name}")


@contextmanager
def image(source):
    import pycdlib
    from run_lift import RawCD, cue_file

    with ExitStack() as stack:
        if source.suffix.lower() == ".cue":
            source = cue_file(source)
        ext = source.suffix.lower()
        if ext == ".zip":
            archive = stack.enter_context(zipfile.ZipFile(source))
            items = [e for e in archive.infolist() if e.filename.lower().endswith((".bin", ".iso"))]
            require(len(items) == 1 and items[0].file_size <= 900*1024**2,
                    "Select a ZIP containing one Windows CD image.")
            stream = stack.enter_context(archive.open(items[0]))
            ext = Path(items[0].filename).suffix.lower()
        else:
            require(ext in (".iso", ".bin"), "Select a disc folder, an image or a zipped image.")
            stream = stack.enter_context(source.open("rb"))
        if ext == ".bin":
            stream = stack.enter_context(io.BufferedReader(RawCD(stream), 128*1024))
        iso = pycdlib.PyCdlib()
        iso.open_fp(stream)
        stack.callback(iso.close)
        yield iso


def store_file(stream, name, target):
    size, expected = FILES[name]
    target.parent.mkdir(exist_ok=True, parents=True)
    sha = hashlib.sha256()
    with target.open("xb") as out:
        left = size
        while left:
            block = stream.read(min(1024*1024, left))
            require(block, f"Truncated file {name}")
            sha.update(block)
            out.write(block)
            left -= len(block)
        require(not stream.read(1) and sha.hexdigest() == expected, f"Unsupported media for {name}")


def read_files(source, wanted, stage):
    if source.is_dir():
        for name in wanted:
            p = checked_path(source / name, "file")
            require(p.stat().st_size == FILES[name][0], f"Wrong size for {name}")
            with p.open("rb") as f:
                store_file(f, name, stage / local(name))
        return
    with image(source) as iso:
        jobs = []
        for name in wanted:
            key = "/" + name + ";1"
            try:
                record = iso.get_record(iso_path=key)
            except Exception as e:
                raise ValueError(f"Missing {name} in {source.name}. Check your disc order.") from e
            require(record.data_length == FILES[name][0], f"Unexpected size for {name}")
            jobs.append((record.extent_location(), key, name))
        # Ascending sector order avoids repeatedly decompressing a zipped BIN.
        for _, key, name in sorted(jobs):
            with iso.open_file_from_iso(iso_path=key) as f:
                store_file(f, name, stage / local(name))

SETUP = {"SETUP/IR32_32.DLL": "input/ir32_32.dll"}
NEW = ()


def reusable(name):
    return name.endswith(".CFS")


def import_discs(args, source, wanted, stage):
    other = {"DATA/DISKID.2", "DATA/DISK2.CFS"}
    if args.disc2 is None:
        require(source.is_dir() and (source / "DATA/DISKID.2").is_file(),
                "Choose the second disc with --disc2, or use a complete combined folder.")
        disc2 = source
    else:
        disc2 = checked_path(args.disc2, "dir" if args.disc2.is_dir() else "file")
    read_files(source, [name for name in wanted if name not in other], stage)
    read_files(disc2, [name for name in wanted if name in other], stage)


def stage(args):
    source = checked_path(args.source, "dir" if args.source.is_dir() else "file")
    work = checked_path(args.work, "dir")
    require(not work.is_relative_to(ROOT) and
            not any((p / ".git").exists() for p in (work, *work.parents)),
            "Choose a private work directory outside Git.")
    require(str(work).isascii() and len(str(work)) < 180, "Use a shorter ASCII work path.")
    profile = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    exe = checked_path(work / "input" / profile["exe"], "file")
    require(exe.stat().st_size == profile["size"] and digest(exe) == profile["sha256"],
            "Run the lift first. This build does not match the disc.")
    reuse = checked_path(args.reuse_media, "dir") if args.reuse_media else None
    if reuse is not None:
        require(str(reuse).isascii() and len(str(reuse)) < 180, "Use a shorter ASCII media path.")
    wanted = [n for n in FILES if reuse is None or not reusable(n)]
    targets = [work / local(n) for n in wanted]
    targets += [work / name for name in NEW]
    for p in targets:
        require(p.resolve() == p and not p.exists() and not p.is_symlink(), f"Keep existing {p.name}. Choose a fresh work folder.")
    require(shutil.disk_usage(work).free > sum(FILES[n][0] for n in wanted) + 16*1024**2,
            "Insufficient free space to prepare game files.")
    with tempfile.TemporaryDirectory(dir=work) as d:
        tmp = Path(d)
        import_discs(args, source, wanted, tmp)
        if reuse is not None:
            for name in set(FILES) - set(wanted):
                p = checked_path(reuse / name, "file")
                size, expected = FILES[name]
                require(p.stat().st_size == size and digest(p) == expected, f"Unsupported local {name}")
        for dest in targets:
            dest.parent.mkdir(exist_ok=True, parents=True)
            (tmp / dest.relative_to(work)).rename(dest)
    print(f"Verified {len(FILES)} original resources.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--reuse-media", type=Path, help="Read the large files from a verified existing install.")
    parser.add_argument("--disc2", type=Path, help="Second CD image or the second disc folder.")
    stage(parser.parse_args())


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, EOFError, zipfile.BadZipFile) as e:
        sys.exit("Disc check failed. " + str(e))
