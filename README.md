# Segmentillion

<p align="center">
    <img src="images/banner/segmentillion_banner.png" alt="Segmentillion" width="100%" />
</p>

Segmentillion is a desktop word processor built with PySide6. It pairs a
full-featured rich-text editor with a paginated document canvas, a segmented
engine for very large files, a native document format, offline AI assistance,
and converters for common document formats.

| | |
| --- | --- |
| **Version** | 1.0.0.0 |
| **Runtime** | Python 3.14+, PySide6 6.x |
| **License** | Apache License 2.0 |
| **Platforms** | Windows, Linux, macOS (Python/Qt desktop) |
| **Developer** | Berkay Gediz |

## Highlights

- **Native documents:** `.segdoc4` files store editable documents as readable
  HTML for everyday use or as the compact SEGDOC4 segmented container for
  large documents, selected automatically on open.
- **Interchange formats:** import and edit `.docx` via `mammoth`, `.odt` via
  `dynaodt`, `.rtf` and `.msg` via `dynartf`, plus Markdown, plain text, and
  key/value files.
- **Rich-text editing:** character and paragraph formatting, fonts, colors,
  alignment, lists, tables, hyperlinks, embedded images, inline image editing,
  find and replace, undo/redo, clipboard operations, drag and drop, and
  printing.
- **Pagination:** paper-style pages with margins, shadows, table and
  long-paragraph line-aware page breaks, incremental scanning, and a virtualized
  window verified up to 1,030,880 laid-out pages in one document.
- **Segmented engine:** documents above the configured threshold (default 1 MB
  of generated HTML) open in `PaginatedSegmentView`, which splits content into
  roughly 25,000-block segments, cools inactive segments to keep memory bounded,
  and saves with zstd-compressed frames plus an offset index.
- **Docimo AI:** an assistant panel for optional local inference with
  `llama-cpp-python` or OpenAI-compatible providers configured by the user
  (OpenRouter, Google Gemini, Groq, Mistral, SambaNova, NVIDIA, and a custom
  endpoint).
- **Themes and localization:** Light, Dark, Frutiger Aero, Windows 98, Luna,
  and Aqua themes; 14 interface languages.
- **Desktop integration:** native status bar with live pages, words, characters,
  lines, paragraphs, and reading-time statistics; session restore,
  Windows portable builds, an Inno Setup installer, Linux portable and Debian
  packages, Windows launchers, and a complete icon set for desktop, web,
  Android, iOS, watchOS, and tvOS packaging.

## Requirements

- Python **3.14 or newer**
- Runtime dependencies from [`requirements.txt`](requirements.txt) and
  [`pyproject.toml`](pyproject.toml): PySide6, mammoth, chardet, psutil,
  pycld2, pillow, keyring, requests, zstandard, extract-msg, compressed-rtf,
  rtfparse, and the libraries `dynaodt`, `dynartf`, `imgomni-pil`,
  `paginated-document-view`, and `paginated-segment-view`. The four standalone
  libraries `dynaodt`, `dynartf`, `paginated-document-view`, and
  `paginated-segment-view` are installed from PyPI; `imgomni-pil` is bundled in
  [`packages/imgomni-pil/`](packages/imgomni-pil/) and installed locally.
- See [Libraries](#libraries) for the library repositories and package links.
- Optional local AI runtime: `llama-cpp-python` (see the platform guides in
  [`docs/`](docs/)).
- Optional packaging tools: PyInstaller and Nuitka from
  [`requirements-build.txt`](requirements-build.txt), Inno Setup 6.4+ for
  Windows installers, and `dpkg-deb` for Debian packages on Linux.

## Installation

From the repository root:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install --no-deps -e .
```

`requirements.txt` installs the runtime dependencies, the four published
libraries from PyPI, and the bundled `imgomni-pil` package in editable mode. The
last command installs Segmentillion itself from `src/` without re-resolving the
already installed dependencies.

With uv, the checked-in lockfile installs the same environment from the
repository root:

```bash
uv sync --locked
uv sync --locked --extra build
```

Enable local AI inference (optional):

```bash
pip install llama-cpp-python
```

Platform-specific source-build instructions, including CUDA and Vulkan
options, are in
[`docs/llama-cpp-python-windows-installation.md`](docs/llama-cpp-python-windows-installation.md)
and
[`docs/llama-cpp-python-linux-installation.md`](docs/llama-cpp-python-linux-installation.md).
The project also exposes a `local-ai` extra (`pip install -e ".[local-ai]"`).

## Usage

From the project root on Windows with the project environment:

```powershell
.\.venv\Scripts\python.exe -m segmentillion.main
```

From an activated environment on any platform:

```bash
python -m segmentillion.main
```

After installation, the console script is also available:

```bash
segmentillion
```

On Windows, `argv_win_dev.bat` starts the source checkout from `.venv` and
`argv_win_prod.bat` starts a packaged build from
`dist\Segmentillion\Segmentillion.exe` when present.

### Supported formats

| Format | Read | Write | Notes |
| --- | --- | --- | --- |
| `.segdoc4` | Yes | Yes | Native document; readable HTML or SEGDOC4 container |
| `.docx` | Yes | No | Converted with `mammoth`; Save As uses a supported output format |
| `.odt` | Yes | No | Converted with `dynaodt` |
| `.rtf`, `.msg` | Yes | No | Converted with `dynartf` |
| `.md` | Yes | Yes | Qt Markdown import/export |
| `.txt`, `.ini` | Yes | Yes | Plain-text editing |

The native format is documented in [`docs/FORMAT.md`](docs/FORMAT.md).
`.segdoc4` files are UTF-8 HTML or the SEGDOC4 segmented container; both use
the same extension and are detected automatically on open.

### Local AI assistant

Open the Docimo panel with `Ctrl+Shift+D`. API keys entered in the assistant
settings are stored through the operating system keyring (`keyring` package)
rather than in the session file. Local models run through
`llama-cpp-python`; remote providers are contacted only when selected and
configured by the user.

## Benchmark against a rival desktop editor

[`bench/rival_bench.py`](bench/rival_bench.py) compares Segmentillion with an
anonymous distraction-free desktop editor on Windows. Both
run as native GUI processes with fresh state, a fresh process per scenario,
and five runs per scenario. Values are median time from process creation to
the loaded window / settled RSS one second after the window is ready. Recorded
on Windows 11 build 26300, Intel Core i5-14500HX, 13.7 GB RAM, Python 3.14.6,
and PySide6 6.11.1:

| Scenario | Rival desktop editor | Segmentillion 1.0.0.0 | Segmentillion advantage |
| --- | --- | --- | --- |
| Blank window startup | 0.97 s / 117 MB | 1.23 s / 184 MB | Rival is 1.26x faster and uses 1.58x less memory |
| Open 50,000-paragraph plain text (4.57 MB) | 4.05 s / 467 MB | 1.66 s / 289 MB | 2.44x faster, 1.62x less memory |
| Open 30,000-paragraph rich ODT (630,311 words) | 4.47 s / 334 MB | 1.78 s / 296 MB | 2.51x faster, 1.13x less memory |
| Cold-open 30,000-paragraph SEGDOC4 container | Not supported | 1.77 s / 434 MB | Capability difference |

The rival starts faster on an empty window and uses less memory there.
Segmentillion opens the large plain-text and rich ODT documents about two and
a half times faster, uses less memory for both large documents, and handles
SEGDOC4 cold opens that the rival does not support. The rich ODT is 95 KB on
disk and expands to 4.71 MB of HTML; Segmentillion opens it through the
segmented engine as two segments with 911 laid-out pages.

Pagination is a capability difference rather than a timing difference.
Segmentillion renders real paper pages with margins and line-aware page breaks.
The rival has no page layout model: its Pages field is computed as
`max(1, ceil(amount / quota))` from a configurable quota algorithm, with a
default of 250 words per page, which estimates 2,522 pages for the same rich
fixture.

### Page scale

Segmentillion's segmented engine is verified up to 34,000,000 blocks, which is
1,030,880 laid-out pages in one document across 1,360 segments. That reference
run passed build, navigation, typing, save, and reopen under a 6.3 GB peak RSS,
and the 5.7 GB SEGDOC4 file cold-opens in about 2.1 s at 230 MB. That page
scale is 1,131x the 911-page rich fixture and 409x the rival's 2,522-page quota
estimate for the same fixture. The rival has no paginated layout at any scale:
its single editor surface only reports a words-per-page estimate, so there is
no real laid-out page count to compare at the million-page level.

Reproduce the comparison on Windows by pointing the benchmark at the rival
executable:

```bash
python bench/rival_bench.py --rival path/to/rival.exe --runs 5
```

`RIVAL_EDITOR_EXE` can be set instead of `--rival`. Methodology, fixture sizes,
and recorded ranges are documented in [`bench/README.md`](bench/README.md);
result JSON files are written under the git-ignored `bench/baselines/`
directory.

## Windows and Linux packaging

### Windows

Build on native Windows from the repository root. Install build tools with
`uv sync --locked --extra build` or
`uv pip install --python .venv/Scripts/python.exe -r requirements-build.txt`.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\build_windows.ps1 -Arch x64 -Tool pyinstaller -RequireInstaller
```

Outputs:

- `dist/Segmentillion-1.0.0.0-<arch>-portable.zip`: portable folder archive
- `dist/Segmentillion-1.0.0.0-<arch>-portable.exe`: single-file portable executable
- `dist/Segmentillion-1.0.0.0-<arch>-Setup.exe`: Inno Setup installer
- `dist/SHA256SUMS-1.0.0.0-<arch>-windows.txt`: SHA-256 checksums

Use `-Arch arm64` on an arm64 host. `-Tool nuitka` builds the Nuitka portable
archive and installer; `-Tool all` builds both. PyInstaller and Nuitka require
native builds and cannot cross-compile. The installer includes Start menu and
optional desktop shortcuts plus optional `.segdoc4` file associations.
`argv_win_prod.bat` launches a packaged onedir or single-file portable build
from `dist`.

### Linux

Build on a native Linux host from the repository root. Install build tools
with `uv sync --locked --extra build --python 3.14`; Debian package creation
uses `dpkg-deb` from the system `dpkg` package.

```bash
bash scripts/build_linux.sh --arch x64
```

Use `--arch arm64` on an arm64 host and `--skip-tests` to skip the test suites
inside the build script. Outputs:

- `dist/Segmentillion-1.0.0.0-<arch>-linux-portable.tar.gz`: portable onedir
  archive
- `dist/segmentillion_1.0.0.0_<deb_arch>.deb`: Debian/Ubuntu package
  (`amd64` or `arm64`) with `/opt/segmentillion`, the `segmentillion` command,
  desktop entry, `.segdoc4` MIME association, icons, and documentation
- `dist/SHA256SUMS-1.0.0.0-<arch>-linux.txt`: SHA-256 checksums

### Tagged releases

`.github/workflows/release.yml` runs on `v*` tags and on manual dispatch. It
tests the project on Linux and Windows, builds Windows x64 and arm64 packages on native
Windows runners, builds Linux x64 and arm64 packages on native Ubuntu runners,
and attaches all portable archives, installers, Debian packages, and combined
checksums to the GitHub release. Manual runs can select the Windows packaging
tool with the `tool` input. Release order, metadata checks, PyPI publishing,
and manual commands are documented in [`docs/RELEASING.md`](docs/RELEASING.md).

## Tests and linting

Run the project-level and bundled-library checks from the repository root:

```bash
python tests/run_all.py
python packages/imgomni-pil/tests/run_all.py
python packages/imgomni-pil/examples/basic.py
```

The four published libraries have their own repositories and test suites. Lint
the application repository and bundled library:

```bash
ruff check packages/imgomni-pil src bench tests scripts
```

Suite evidence (1.0.0 line):

| Suite | Result |
| --- | --- |
| `tests/run_all.py` (core, session, SEGDOC4, offscreen UI smoke) | 21/21 checks |
| `imgomni-pil` (bundled in this repository) | 16/16 checks |
| `dynaodt` (standalone repository) | 10/10 checks |
| `dynartf` (standalone repository) | 10/10 checks |
| `paginated-document-view` (standalone repository) | 3/3 suites |
| `paginated-segment-view` (standalone repository) | 14/14 checks |

Benchmark and scale-measurement tools live in [`bench/`](bench/) and are
documented in [`bench/README.md`](bench/README.md). Probe suites for the
paginated engines live in the standalone
[`PaginatedDocumentView`](https://github.com/berkaygediz/PaginatedDocumentView)
and
[`PaginatedSegmentView`](https://github.com/berkaygediz/PaginatedSegmentView)
repositories.

## Project layout

```text
src/segmentillion/        application source
  main.py                 window, menus, workspace, About/Help/startup windows
  themes.py               six application themes and palettes
  modules/
    paginatedtextbrowser.py  classic paginated QTextBrowser integration
    llm*.py               Docimo assistant, providers, UI, shared helpers
    appstate.py           session.json persistence (content never stored)
    globals.py            defaults, file filters, 14-language translations
tests/                    project-level integrity tests
packages/imgomni-pil/     bundled inline image library, tests, and example
bench/                    reproducible benchmark and survey tools
scripts/                  brand generator, banner capture, Windows and Linux build drivers
installer/                Inno Setup script, Windows version resource, Linux desktop/MIME files
packaging specs           Segmentillion.spec and SegmentillionPortable.spec
docs/                     architecture, format, branding, setup, and release guides
images/                   banners and platform icon sets
```

## Libraries

Four libraries are standalone Apache-2.0 Python packages published on PyPI at
version 1.0.0 and maintained in separate repositories. Each contains its own
README, license, security policy, tests, example, release workflow, and
documentation; `paginated-segment-view` also includes the paginated probes and
scaled benchmark tooling. `imgomni-pil` is bundled in
[`packages/imgomni-pil/`](packages/imgomni-pil/) and installed locally until its
first PyPI publication.

| Package | Repository | Description |
| --- | --- | --- |
| [`dynaodt`](https://pypi.org/project/dynaodt/) | [`dynaODT`](https://github.com/berkaygediz/dynaODT) | ODT to HTML converter in pure standard-library Python. |
| [`dynartf`](https://pypi.org/project/dynartf/) | [`dynaRTF`](https://github.com/berkaygediz/dynaRTF) | RTF and MSG to HTML converter with native and encapsulated paths. |
| `imgomni-pil` (bundled) | [`ImgOmni-PIL`](https://github.com/berkaygediz/ImgOmni-PIL) | Inline Base64 image processor for Qt text editors, powered by Pillow. |
| [`paginated-document-view`](https://pypi.org/project/paginated-document-view/) | [`PaginatedDocumentView`](https://github.com/berkaygediz/PaginatedDocumentView) | Page-based rich-text `QTextBrowser` widget for PySide6. |
| [`paginated-segment-view`](https://pypi.org/project/paginated-segment-view/) | [`PaginatedSegmentView`](https://github.com/berkaygediz/PaginatedSegmentView) | Segmented paginated engine and SEGDOC4 container for very large documents. |

Install a published library directly with `pip install <package>`, for example
`pip install paginated-segment-view`. The bundled `imgomni-pil` package is
installed from `packages/imgomni-pil/` by `requirements.txt`. Each repository has
its own test runner, `examples/basic.py`, and release workflow.

## Documentation

- [`docs/README.md`](docs/README.md) - documentation index
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) - application and module architecture
- [`docs/FORMAT.md`](docs/FORMAT.md) - native `.segdoc4` format and SEGDOC4 container
- [`docs/BRANDING.md`](docs/BRANDING.md) - visual identity and asset generation
- [`docs/RELEASING.md`](docs/RELEASING.md) - package build, uv workflow, and PyPI publication
- [`bench/README.md`](bench/README.md) - benchmark methodology and tools
- [`CONTRIBUTING.md`](CONTRIBUTING.md) - development and pull-request workflow
- [`SECURITY.md`](SECURITY.md) - vulnerability reporting and security notes
- [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) - community standards

## Contributing and security

Contributions are welcome; see [`CONTRIBUTING.md`](CONTRIBUTING.md) and the
[`Code of Conduct`](CODE_OF_CONDUCT.md). Report vulnerabilities privately as
described in [`SECURITY.md`](SECURITY.md) instead of opening a public issue.

## License

Segmentillion, the bundled `imgomni-pil` library, and the standalone libraries
are licensed under the Apache License 2.0. See [`LICENSE`](LICENSE).
