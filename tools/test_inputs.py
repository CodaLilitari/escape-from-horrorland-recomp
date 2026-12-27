"""Offline guardrail tests. Uses synthetic bytes only."""
from pathlib import Path
import tempfile
import unittest
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_lift
import conformance
import io
import hashlib
from unittest.mock import patch
import stage_disc
import playtest


class Inputs(unittest.TestCase):
    def test_frame_guard(self):
        for bad in (b"", b"not a bitmap", b"BM" + bytes(1076+640*480)):
            with self.assertRaises(ValueError):
                playtest.pixels(bad)

    def test_early_exit(self):
        ok = "[bind] host, 0 unresolved\n[lift] entered WinMain\n[test] end"
        playtest.check_log(ok, "play")
        for bad in (ok.replace("[test] end", ""), ok.replace("0 unresolved", "1 unresolved"),
                    ok.replace("[lift] entered WinMain", ""), ok + "\nICALL: unresolved VA"):
            with self.assertRaises(ValueError):
                playtest.check_log(bad, "play")

    def test_short_and_extra_files(self):
        for data in (b"ab", b"abcz", b"azz"):
            with tempfile.TemporaryDirectory() as folder:
                expected = [3, hashlib.sha256(b"abc").hexdigest()]
                with patch.dict(stage_disc.FILES, {"x": expected}):
                    with self.assertRaises(ValueError):
                        stage_disc.store_file(io.BytesIO(data), "x", Path(folder) / "x")

    def test_cue_cannot_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            cue = Path(folder) / "bad.cue"
            cue.write_text('FILE "../data.bin" BINARY\nTRACK 01 MODE1/2352\nINDEX 01 00:00:00\n')
            with self.assertRaises(SystemExit):
                run_lift.cue_file(cue)

    def test_bin_payload_boundary(self):
        raw = io.BytesIO()
        for byte in b"ac":
            raw.write(bytes(15) + b"\x01" + bytes([byte])*2048 + bytes(288))
        stream = run_lift.RawCD(raw)
        stream.seek(2041)
        self.assertEqual(stream.read(13), b"a"*7 + b"c"*6)
        stream.seek(-3, 2)
        self.assertEqual(stream.read(5), b"ccc")

    def test_inputs_are_bounded(self):
        with self.assertRaises(ValueError):
            playtest.compare({"a": b"x"}, {"b": b"x"})
        with self.assertRaises(ValueError):
            playtest.compare({"a": b"x"}, {"a": b"x"})

    def test_work_outside_checkout(self):
        with self.assertRaises(SystemExit):
            run_lift.external(run_lift.ROOT / 'build')
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            (path / '.git').touch()
            with self.assertRaises(SystemExit):
                run_lift.external(path / 'generated')

    def test_wrong_executable(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            fake = path / run_lift.PROFILE['exe']
            fake.write_bytes(bytes(run_lift.PROFILE['size']))
            with self.assertRaisesRegex(SystemExit, 'unsupported revision'):
                run_lift.get_input(path)

    def test_wrong_toolkit_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            archive = path / 'fake.zip'
            archive.write_bytes(b'fake')
            with self.assertRaisesRegex(SystemExit, 'checksum'):
                run_lift.get_toolkit(path, archive)

    def test_startup(self):
        profile = dict(id='test', entry=1, winmain=3, startup_seeds=[2], video_imports=0)
        info = dict(game='test', dispatch=3, entry=1, winmain=3, calls=3, video_imports=0)
        lift = dict(imports=5, dispatch=3)
        bind = '[bind] 0x00400000: 2 native, 0 guest, 3 shimmed, 0 unresolved'
        args = (profile, lift, info)
        self.assertEqual(conformance.check_boot(*args, bind, [1, 2, 3])['unique'], 3)
        with self.assertRaises(ValueError):
            conformance.check_boot(*args, bind + '\nICALL: unresolved VA', [1, 2, 3])
        for bad in ([1, 4, 3], [1, 2], [1, 3, 2], [1, 3, 3], [4, 2, 3]):
            with self.assertRaises(ValueError):
                conformance.check_boot(*args, bind, bad)


if __name__ == '__main__':
    unittest.main()
