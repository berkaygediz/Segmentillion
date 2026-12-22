# Release guide

This document covers builds for the Segmentillion application and its
libraries. All build commands use uv.

## Prerequisites

- Python 3.14
- uv on PATH
- For Windows packages: native x64 or arm64 Windows host, Inno Setup 6.4 or
  newer, and the build extras (Nuitka also needs MSVC Build Tools or
  MinGW-w64).
- For Linux packages: native x64 or arm64 Debian/Ubuntu host, `dpkg-deb`, and
  the build extras:

```bash
uv sync --locked --extra build
# or with an existing environment:
uv pip install --python .venv/Scripts/python.exe -r requirements-build.txt
```

PyInstaller and Nuitka cannot cross-compile. Build x64 packages on x64 and
arm64 packages on arm64. The application wheels are pure Python
(`py3-none-any`) and install on every supported architecture.

## Library status and release order

| Package | Version | Current state | Dependencies |
| --- | --- | --- | --- |
| `dynaodt` | 1.0.0 | Published on PyPI; standalone `dynaODT` repository | Standard library only |
| `dynartf` | 1.0.0 | Published on PyPI; standalone `dynaRTF` repository | `compressed-rtf`, `extract-msg`, `rtfparse` |
| `paginated-document-view` | 1.0.0 | Published on PyPI; standalone `PaginatedDocumentView` repository | `pyside6` |
| `paginated-segment-view` | 1.0.0 | Published on PyPI; standalone `PaginatedSegmentView` repository | `paginated-document-view>=1.0.0`, `pyside6`, `zstandard` |
| `imgomni-pil` | 1.0.0 | Bundled in `packages/imgomni-pil/`; standalone `ImgOmni-PIL` repository; PyPI publication pending | `pillow`, `pyside6` |

Publish `paginated-document-view` before `paginated-segment-view`. Both were
published at 1.0.0 for this release. `imgomni-pil` stays bundled inside
Segmentillion until its first PyPI publication succeeds.

The four standalone library repositories each contain their own `src/`,
`pyproject.toml`, `tests/run_all.py`, `examples/basic.py`, `README.md`,
`LICENSE`, `SECURITY.md`, `.gitignore`, `.github/workflows/release.yml`, and
any demo, probe, bench, or documentation folders. The bundled
`packages/imgomni-pil/` folder mirrors that layout inside Segmentillion.

## Library checks and builds

From the repository root:

```bash
python tests/run_all.py
python packages/imgomni-pil/tests/run_all.py
python packages/imgomni-pil/examples/basic.py
ruff check packages/imgomni-pil src bench tests scripts
```

The four published libraries are tested and built in their standalone
repositories.

Build the application distribution and bundled library:

```bash
python scripts/build_packages.py
```

Or build the bundled library alone:

```bash
uv build packages/imgomni-pil --out-dir packages/imgomni-pil/dist
```

Artifacts:

- `dist/segmentillion-1.0.0.0-py3-none-any.whl` and `.tar.gz`
- `packages/imgomni-pil/dist/imgomni_pil-1.0.0-py3-none-any.whl` and `.tar.gz`

Check wheel metadata:

```bash
python -c "import zipfile; z=zipfile.ZipFile('packages/imgomni-pil/dist/imgomni_pil-1.0.0-py3-none-any.whl'); print(z.read('imgomni_pil-1.0.0.dist-info/METADATA').decode().splitlines()[:8])"
```

Expected metadata: `Name`, `Version`, `License-Expression: Apache-2.0`,
`License-File: LICENSE`, and the package `Requires-Dist` entries. The source
distributions contain `src/`, `tests/`, `examples/`, `README.md`, `LICENSE`,
and `SECURITY.md`.

## Publishing libraries to PyPI

Each standalone library repository includes a `release.yml` workflow that
tests the package on Ubuntu and Windows, runs Ruff, runs the tests and example,
builds the wheel and source distribution with `uv build`, and attaches the
distributions to a GitHub release. The workflow does not upload to PyPI.

Publish to PyPI manually from a clean checkout. Never store a PyPI token in the
repository; keep it only in the current shell environment.

Manual publish from the library repository:

```bash
uv build --clear
uv publish --trusted-publishing never
```

Set `UV_PUBLISH_TOKEN` to a PyPI API token first. Use an account-scoped token
for a package's first upload; project-scoped tokens work only after the project
exists. Verify the result before moving on:

```bash
curl https://pypi.org/pypi/<distribution-name>/json
```

Publish order and current state:

1. `paginated-document-view` 1.0.0 - published.
2. `paginated-segment-view` 1.0.0 - published; depends on
   `paginated-document-view>=1.0.0`.
3. `dynaodt` 1.0.0 - published.
4. `dynartf` 1.0.0 - published.
5. `imgomni-pil` 1.0.0 - upload returned HTTP 429 (new-project creation rate
   limit); retry in `ImgOmni-PIL`, then switch Segmentillion from the bundled
   editable install to the PyPI dependency in a follow-up change.

For a new version, update `__version__` in the package's
`src/<module>/__init__.py`, update the version check in `tests/run_all.py`,
run the tests, lint, example, and build, then publish the release.

## Windows application packages

Build Windows packages on a native Windows host from the repository root:

```powershell
# Tests, PyInstaller onedir and onefile portable builds, and Inno Setup installer
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Arch x64 -Tool pyinstaller -RequireInstaller

# Nuitka standalone portable build and installer
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Arch x64 -Tool nuitka -RequireInstaller

# Both tools
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Arch x64 -Tool all -RequireInstaller
```

Use `-Arch arm64` on an arm64 host. Use `-SkipTests` to skip the test suites
inside the build script.

Outputs in `dist/`:

- `Segmentillion-1.0.0.0-<arch>-portable.zip`: PyInstaller onedir portable
  folder archive.
- `Segmentillion-1.0.0.0-<arch>-portable.exe`: PyInstaller single-file
  portable executable.
- `Segmentillion-1.0.0.0-<arch>-Setup.exe`: Inno Setup installer with Start
  menu entry, optional desktop shortcut, and optional `.segdoc4`
  file associations.
- `Segmentillion-1.0.0.0-<arch>-nuitka-portable.zip` and
  `Segmentillion-1.0.0.0-<arch>-nuitka-Setup.exe` when building with Nuitka.
- `SHA256SUMS-1.0.0.0-<arch>-windows.txt`: SHA-256 checksums for the built
  artifacts.

Build files:

| File | Purpose |
| --- | --- |
| `Segmentillion.spec` | PyInstaller onedir build with keyring metadata, icon, version resource, and optional `llama_cpp` data. |
| `SegmentillionPortable.spec` | PyInstaller single-file portable build. |
| `installer/Segmentillion.iss` | Inno Setup installer with architecture selection and file associations. |
| `installer/version_info.txt` | Windows executable version resource. |
| `scripts/build_windows.ps1` | Native-architecture build driver for PyInstaller, Nuitka, Inno Setup, portable archives, and checksums. |

Inno Setup uses `SEGMENTILLION_VERSION`, `SEGMENTILLION_ARCH`,
`SEGMENTILLION_SOURCE`, `SEGMENTILLION_OUTPUT`, and `SEGMENTILLION_BASENAME`
from the build script. It installs per-user under
`%LOCALAPPDATA%\Programs\Segmentillion` and does not require administrator
rights.

## Linux application packages

Build Linux packages on a native Linux host from the repository root:

```bash
# Tests, PyInstaller portable archive, and Debian package
bash scripts/build_linux.sh --arch x64

# Skip tests inside the build script
bash scripts/build_linux.sh --arch x64 --skip-tests
```

Use `--arch arm64` on an arm64 host. The script verifies the host
architecture, builds the PyInstaller onedir application from
`Segmentillion.spec`, checks the executable version, creates a portable
tarball, and assembles a Debian package with `dpkg-deb`.

Outputs in `dist/`:

- `Segmentillion-1.0.0.0-<arch>-linux-portable.tar.gz`: portable onedir
  archive.
- `segmentillion_1.0.0.0_<deb_arch>.deb`: Debian/Ubuntu package for `amd64` or
  `arm64`. It installs `/opt/segmentillion`, `/usr/bin/segmentillion`,
  `/usr/share/applications/segmentillion.desktop`,
  `/usr/share/mime/packages/segmentillion.xml`, the 512 px icon, and the
  license, and refreshes MIME and desktop databases in `postinst`/`postrm`.
- `SHA256SUMS-1.0.0.0-<arch>-linux.txt`: SHA-256 checksums for the built
  artifacts.

Build files:

| File | Purpose |
| --- | --- |
| `scripts/build_linux.sh` | Native-architecture PyInstaller and Debian package driver. |
| `installer/linux/segmentillion.desktop` | Desktop entry with `.segdoc4` file association. |
| `installer/linux/segmentillion.xml` | Shared MIME info for `.segdoc4` documents. |

The Debian package depends on the system Qt/X libraries listed in its control
file (`libegl1`, `libgl1`, `libxkbcommon0`, `libxkbcommon-x11-0`, `libdbus-1-3`,
`libfontconfig1`, and the XCB libraries used by Qt). The portable tarball
extracts to a `Segmentillion/` folder with the `Segmentillion` executable.

## Application release workflow

`.github/workflows/release.yml` runs when a `v*` tag is pushed and on manual
dispatch. It has four stages:

1. **Test:** runs Ruff, project tests, and bundled `imgomni-pil` tests and
   example on Ubuntu and Windows.
2. **Windows build:** builds x64 (`windows-latest`) packages with PyInstaller
   and Inno Setup on a native runner. Manual runs accept `tool` values
   `pyinstaller`, `nuitka`, or `all`; tags use PyInstaller. Windows arm64
   packages can still be built locally with `-Arch arm64` on a native arm64
   Windows host; CI publishes Windows x64 because current Python 3.14 wheels
   for all dependencies are not available for Windows arm64.
3. **Linux build:** builds x64 (`ubuntu-latest`) and arm64
   (`ubuntu-24.04-arm`) portable tarballs and Debian packages on native
   runners.
4. **Release:** downloads all artifacts, combines the Windows and Linux
   checksum files into `SHA256SUMS-<tag>.txt`, and creates or updates the
   GitHub release with every package attached.

The root wheel and source distribution are built with `uv build`; the Windows
and Linux executables require the native build commands above. The application
accepts an optional file path argument for file-association launches and
supports `--version` and `--help`.

Windows x64 packaging was verified with PyInstaller 6.22.3 and Inno Setup
6.7.3: onedir and onefile builds start successfully, and the installer
completes silent install, application launch, and uninstall. Linux packages
are built by the release workflow on native Ubuntu runners.
