# Public Technical Preview 0.1: release provenance record (DEL-PTP-05)

One place for the identifiers a reader needs to check a release against what was built. A blank cell means **not yet known**, never "same as above". Values for 2.4.4 were read on 2026-11-20
from the GitHub release page and the PyPI JSON of that version; nothing here is a claim of safety.

| Field | 2.4.4 (published 2026-11-12) | 2.4.5 (released 2026-11-22; not recorded here) | 2.4.6 (published 2026-12-12) |
|---|---|---| --- |
| Git tag / commit | `v2.4.4` on `6cfff4b671342e6ab69c628daa6735e98ca07cb3` | | `v2.4.6` on `84dc945827be6de2b4f96ee6867a2c0728b9f353` (tag object `969d5bcc`), pushed by the owner |
| Release workflow run | 43154541084 (success) | | 48946485701 (success; it also built, silently installed, checked and uninstalled the installer on a clean GitHub Windows runner before attaching it) |
| Wheel (`delentia_os-<v>-py3-none-any.whl`) SHA-256 | `e6d456ebc24cb1bc4de12181ae741af4407875ce29b89ea4aebdc2b79cd5652e` (the same value on PyPI and on the release page) | | `51cf198f45737b970ff5ab3d88f5c2958fca0ece88b1b2b023900e56ad8689e5` (equal on PyPI and on the release page) |
| Source archive SHA-256 | `979b6679e7e1a3a35a2720110e2e1c89f667edb4c14fa74969930b5a37952e53` | | `0e682e773a43baf2cf18484872ca6575e78ea86c9448e117e607f27779246a77` |
| Windows installer SHA-256 (`Delentia-Setup-<v>.exe`, also published as `Delentia-Setup.exe`) | `1ea32000f42f297253f8cbd6e7356f4dc4a7d40c4f2d65e8a11bf7e8e7fb9d17` (15,239,522 bytes) | | `1416a58c28c70aa873cc1cf58c0b03453609e651d1a1f3ece85d23e8cce07fc6` (15,395,834 bytes; equal to its line in `SHA256SUMS.txt`, recomputed from the download) |
| `SHA256SUMS.txt` SHA-256 | `9bcf8523d415c31ca7b6f579a22da9068335d1ca2886ec7df1944c71d9db6e3c` | | `f07617ce200ca0e1e9ae63ae40e48182e3e6c9dbe5f7b4e26b1c5c2eb1915a52` |
| Installer clean-runner workflow | not read (the two runs found on 2026-11-20 are for other commits; to be read from the tag) | | inside release run 48946485701 (success) |
| CI run on the tagged commit | | | 48928048612 (success; Python 3.12: 10,686 passed, 62 skipped, 0 failed, 92.30%); CodeQL 48928048441 success; Docs 48928048544 success |
| Installed-package receipts (`scripts/release_receipts.py`) | 11 of 11 pass, recorded on issue #274 | | 11 of 11 pass (INSTALL, WHEEL-SHA, DEMO-01..06, GITHUB-ASSETS, GITHUB-TAG, SOURCE-EVIDENCE-KIT), read 2026-12-12 from PyPI in an empty venv |
| Installer run on another person's computer | not done | | not done |
| Real Windows Hello check | not done | | not done |
| Code signing | none (SmartScreen will warn) | | none (SmartScreen will warn) |
| Result of the `check_versions.py` rules at release | pass | | pass (`--tag v2.4.6 --registry` on `84dc9458` before the tag) |

How to fill the 2.4.5 column: read each value from the release page, the PyPI JSON and the Actions run of the tag; recompute the wheel and installer hashes from the downloaded files and compare them with the
published ones and with `SHA256SUMS.txt`; write the run ids. If a value cannot be read, leave the cell empty and say why in the epic.
