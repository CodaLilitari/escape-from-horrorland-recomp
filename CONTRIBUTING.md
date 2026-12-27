# Contributing

Use a supported Windows CD and a new working directory outside Git. Keep game
files, generated C, disassembly, catalogs, traces, saves, builds and extracted
art on your machine. Follow [PCRecomp's publishing guide](https://github.com/sp00nznet/pcrecomp/blob/main/docs/PUBLISHING.md).

Explain the symptom, the test that reproduces it and what changed. Fix the
host or the lift recipe so the change survives regeneration. Give the evidence
for any new callback or function boundary. Distinguish a static check from an
observed result in the original x86 mode and in the translated mode.

Run the [local checks](docs/testing.md). Report results as counts, input and
toolkit versions, and any differences that remain. Use the toolkit's
`python tools/audit_repo.py PATH_TO_THIS_REPO` before publishing. Review every
flagged image by hand. Keep implementation credits and AI assistance explicit.
