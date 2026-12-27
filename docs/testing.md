# Local comparison guide

## Input identity

This profile accepts a single Windows revision. The PE is checked by length and SHA-256 before translation. The player checks the executable again when it maps the game. [media.json](../media.json) lists the original resource sizes and hashes.

| Item | Expected value |
| --- | --- |
| Executable | `gb.exe` · 308,736 bytes |
| SHA-256 | `673eefce018627206a9b659a7d3e3e491a302427bc32b9bf264bb78b12839ff2` |
| PE entry | `0x004378B0` |
| WinMain | `0x0040A880` |
| Imported symbols | 188 |
| Dispatch entries | 2894 including 856 alias stubs |
| PCRecomp | [a21419f67](https://github.com/sp00nznet/pcrecomp/tree/a21419f672449b719a658c2edcc6c2bac198eaab) |

The catalog's code coverage describes disassembly. It cannot measure how much of the game works. Generation metrics, uncertain boundaries and any unimplemented instructions are recorded in [baseline.json](../baseline.json) and the local coverage report.

## Build with the command line

Run in the checkout from a terminal with 64-bit Python 3.13. The paths below are examples. Pick a **new**, short, plain ASCII work directory outside any repository. The launcher can also do all of this.

```bat
py -3.13 -m venv E:\Lab\tools
E:\Lab\tools\Scripts\activate.bat
python -m pip install -r requirements.txt
python -B -m unittest discover -s tools
python -B run_lift.py "D:\Discs\HorrorLand1.iso" --work E:\Lab\HorrorLand
python -B tools\stage_disc.py "D:\Discs\HorrorLand1.iso" --disc2 "D:\Discs\HorrorLand2.iso" --work E:\Lab\HorrorLand
Play.cmd --adopt E:\Lab\HorrorLand
Play.cmd --verify
```

For an offline build, install the pinned packages in advance and pass `--toolkit-zip PATH` to the launcher or lift command. The archive's SHA-256 must match the pin in the driver. `--lift-only` stops before building. An EXE alone is enough to study the translation, while play requires the disc resources.

Already have an import on disk? Pass `--reuse-media PATH` to both stage and adoption commands. PATH is the game folder containing `DATA`. The installer still reads the original index, disc markers and Indeo driver from the discs. It checks the large files in place and keeps writes in the private build. Supply the same option to the playtest below. A successful adoption records the setting for Play.cmd.

## Compare

```bat
python -B tools\conformance.py E:\Lab\HorrorLand
python -B tools\playtest.py E:\Lab\HorrorLand
```

The first check runs 118 inputs through the original x86 routines in Unicorn and through compiled C. It compares the outputs, checks the result digest and verifies two startup traces up to the first WinMain entry. Startup is a separate check from playing the game. The original and translated full-player runs share the same platform shims.

The two probes at 0x0041B2D0 and 0x0041B270 cover resource-name hashing and hexadecimal input. A separate seed at 0x00435A30 includes the CRT cleanup callback registered indirectly through atexit. The Windows player opens the original Indeo 3 driver via ICOpenFunction in both modes. No codec installation or registry change is needed.

The second check invokes the original and translated players in sequence on private desktops. Close other running copies first. [scene.txt](../tools/scene.txt) contains the timed input. Inspect the two sets of 640 × 480 BMPs, logs and `comparison.json` in the new `frames-*` directory. The comparison uses RGB values after palette expansion. SHA-256 matches identify identical RGB data. Mean absolute error is per colour channel on a 0 to 255 scale. Timing can move a character or a video frame. Treat the report as a measurement of those frames.

The scene skips the opening logo, checks for motion on the street and looks for the green Options panel. The initial street and Options frames matched exactly on the recorded run. During the moving clip the mean per-channel error was 2.35556.

For manual runs use `Play.cmd --play` or `Play.cmd --play --retail`. A custom private run starts from the work directory with `build\baseline.exe --play --script PATH`, or `--retail` for original x86. Set the process environment variable `PCRECOMP_MEDIA` to the verified external import when using shared media. Use a fresh folder for each script. Captures are written beside it. The private test process has a two-minute limit.

| Script command | Effect |
| --- | --- |
| `wait 800` | Wait 800 milliseconds |
| `key 38 500` | Hold virtual key 38 for half a second |
| `move 320 240` | Move the game cursor in 640 × 480 coordinates |
| `click 320 240` or `right 320 240` | Click at the chosen location |
| `shot first` | Write first.bmp without replacing an earlier capture |
| `end` | Stop the private run |

Keep all captures and diagnostic files local. Report the mode, the first differing action and the measured result. Never treat exit code zero alone as evidence of a completed script.
