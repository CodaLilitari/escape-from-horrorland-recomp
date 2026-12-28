# Goosebumps · Escape from HorrorLand

A Windows comparison build for the 1996 CD-ROM. It uses [sp00nznet's PCRecomp](https://github.com/sp00nznet/pcrecomp/tree/a21419f672449b719a658c2edcc6c2bac198eaab) to translate your own executable to C. The launcher lets you switch between **Translated C** and **Original x86** on the same machine. Both use the same window, input, file and DirectDraw adapters.

**Play with [ChaosBumps Engine](https://github.com/CodaLilitari/chaosbumps-engine/tree/combined/four-games).** Build our four-game test branch to restore [maze sound effects](https://github.com/CodaLilitari/chaosbumps-engine/blob/combined/four-games/doc/restoring-sound.md) from your own discs. With the [upstream launcher](https://github.com/cyberpunkgothic/chaosbumps-engine/releases/latest), you can import both discs once, play without swapping CDs, watch videos in full color and use WASD in the mazes.

![The opening street in HorrorLand, with the game cursor beside a streetlamp](docs/street.png)

*The translated build at 640 × 480. Press Space during the introduction to reach this street. Escape opens Options.*

## One-time setup

1. Start with your own **English Windows two-CD set**. Choose Disc 1 first. Setup then asks for Disc 2. Use two disc images, two complete disc folders or one merged folder. Each image can also be a single-image ZIP.
2. Install 64-bit Python 3.13 and Visual Studio C++ Build Tools with the x86 and x64 compilers, Windows SDK, CMake and Ninja. Use a local Windows account with write access to its own app data.
3. Double-click **Play.cmd**. Select your copy, choose a mode and click **Set up & play**. The first run fetches a pinned toolkit and Python packages if needed. It checks the original executable, builds the player, runs comparison tests and verifies the disc files. Later launches reuse the saved build.

![The Escape from HorrorLand setup window with its two execution modes](docs/setup.png)

The launcher stores its files in `%LOCALAPPDATA%\PCRecomp\escape-from-horrorland`. Use **Details** to see setup output. **Setup.cmd** opens the installation page again. A replacement build uses a new directory and keeps the previous installation. Use **Recheck media before play** for a full hash pass at launch. The regular launch checks file sizes and the executable identities.

## What has been tested

- Both modes play the introduction, enter the opening street and respond to Escape. In one paired run the street and the Options panel matched exactly. The moving visitor was sampled at slightly different times.
- 118 original x86 and C comparisons across the game's string and number routines passed. The [test notes](docs/testing.md) describe the checks.
- The player opens the SHA-256-checked Indeo driver from Disc 1 inside its own process. It does not install or register a system codec. Movies retain the game's 256-colour presentation. Sound is silent. The full story, second-disc transitions and save compatibility still need testing.

Treat this as a comparison build. The original mode runs the CD's machine code under the comparison host. Differences shared by both modes may originate in the adapters. Use only a trusted build and your own verified discs.

## Related work

[cyberpunkgothic](https://github.com/cyberpunkgothic/chaosbumps-engine) maintains the upstream ChaosBumps Engine. Other comparison projects cover [Attack of the Mutant](https://github.com/CodaLilitari/attack-of-the-mutant-recomp), [Chaos Island](https://github.com/CodaLilitari/chaos-island-recomp) and [Small Soldiers](https://github.com/CodaLilitari/small-soldiers-recomp).

[Building and testing](docs/testing.md) · [Contributing](CONTRIBUTING.md) · [Credits and rights](NOTICE)

The repository contains the comparison tools and two documentation images. Supply your own discs. Keep game files, generated C, third-party drivers, traces and builds local. Development and testing used OpenAI Codex with human direction.
