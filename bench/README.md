# Segmentillion benchmarks

This directory contains reproducible measurement, comparison, and compression
tools for the paginated engines (`PaginatedDocumentView` and
`PaginatedSegmentView`). The scripts are intended for local evaluation and
regression analysis; their outputs are written under the git-ignored
`bench/baselines/` directory by default.

Reference figures reported in the package READMEs were produced with these
tools. Absolute timings and memory use depend on hardware, operating system,
Python/Qt versions, power management, and background load; run the tools on
your own system before citing local figures.

## Requirements

- Python 3.14+ environment with the project and its libraries installed from
  the repository root:

  ```bash
  pip install -r requirements.txt
  pip install --no-deps -e .
  ```

- Run all commands from the repository root.
- Keep the machine idle while measuring, and avoid interacting with the system
  during a run.
- `codec_anomaly_check.py` additionally requires `brotli` alongside
  `zstandard`.
- On headless Linux, set `QT_QPA_PLATFORM=offscreen` and install the Qt
  platform libraries required by PySide6.

## Tools

| Script | Purpose |
| --- | --- |
| `library_bench.py` | Statistical benchmark for `PaginatedSegmentView`: one fresh process per scenario/size/run, medians and spreads, freeze watchdog, and deterministic identity gates. |
| `limits_bench.py` | Memory/scale ceiling ladder using fresh processes, peak-RSS sampling, a configurable memory cap, projections, and clean stops. Use `--stream` for the streaming build path. |
| `compare_engines.py` | Compares `PaginatedDocumentView` and `PaginatedSegmentView` with deterministic integrity checks; supports `--quick` and `--compare` against a saved baseline text file. |
| `compression_survey.py` | Compares compression codecs and layouts for segment HTML. Accepts a corpus directory; the default is `bench/compression_corpus/`. |
| `codec_anomaly_check.py` | Micro-check of compression-level ordering for zstd and brotli on a single corpus segment. |
| `rival_bench.py` | Windows GUI launch benchmark comparing Segmentillion with an anonymous rival editor on isolated profiles, fresh processes, and generated documents. |

## Typical commands

```bash
# Full segmented-view benchmark (N=5, reference sizes)
python bench/library_bench.py --sizes 100000,300000 --runs 5

# Quick smoke run
python bench/library_bench.py --scenarios typing --runs 1

# Scale ceiling ladder (streaming path)
python bench/limits_bench.py --stream --sizes 300000

# Engine comparison
python bench/compare_engines.py --quick
python bench/compare_engines.py

# Compression survey on a real text corpus
python bench/compression_survey.py path/to/corpus

# Codec level-order micro-check (requires brotli)
python bench/codec_anomaly_check.py

# Desktop comparison against a rival editor (Windows)
python bench/rival_bench.py --rival path/to/rival.exe --runs 5
```

Each script prints its command-line options and writes timestamped reports and
JSON results under `bench/baselines/` (or the directory selected by the script).
Inspect `--help` for the full option set before running long ladders.

## Measurement policy

- Run on an idle machine with stable power/thermal conditions. Laptops should
  be connected to power and not throttling.
- Use a fresh Python process per scenario and multiple repetitions. Reject
  results with noisy spreads and repeat the measurement.
- Only publish numbers that pass the deterministic identity and integrity
  gates: byte-identical round-trips, content hashes, page-count invariants, and
  edit/undo integrity. A failed gate exits non-zero and invalidates the run.
- Structural results (format headers, page-break invariants, round-trip
  identity) are deterministic; timings and peak memory are environment-specific.
- Record the Python, PySide6, zstandard, and operating-system versions alongside
  any published timing or memory figure.
- `bench/baselines/` and `bench/compression_corpus*/` are local scratch/output
  locations and are not committed to version control.

## Rival desktop benchmark

`rival_bench.py` compares Segmentillion with an anonymous distraction-free
desktop editor as native Windows GUI processes. Pass the rival
executable with `--rival` or set `RIVAL_EDITOR_EXE`; the identity is kept out of
the repository. The script copies a non-portable installation to a temporary
folder and adds a writable `Data` directory so the rival runs in portable mode
with a fresh profile for every launch. Segmentillion runs from this checkout's
`.venv`. Its session file is backed up, removed before every Segmentillion
launch, and restored when the benchmark exits so a previously opened document
never leaks into blank startup. `QT_QPA_PLATFORM` is removed from child
environments so both applications use the real Windows Qt platform.

Fixtures are generated deterministically in a temporary directory:

- `plain_50k.txt`: 50,000 plain-text paragraphs (4,788,890 bytes).
- `rich_30k.odt`: 30,000 rich paragraphs with section headings and bold/italic
  spans (97,167 bytes), equivalent to 630,311 words and 4,941,503 bytes of
  generated HTML.
- `rich_30k.segdoc4`: the same rich HTML saved through `SegmentStore` with the
  default 25,000-block segmentation (61,954 bytes, two segments, 911 laid-out
  pages).

Scenarios are blank window startup, opening the plain-text file, opening the
rich ODT, and cold-opening the SEGDOC4 container. The rival does not support
SEGDOC4, so that cell is reported as not applicable.

Each run starts a fresh process and measures ready time from process creation
until a visible main window title matches the loaded document. Peak RSS is
sampled every 15 ms across the process tree, and settled RSS is read one second
after the window becomes ready. The script alternates application order between
runs and records medians, ranges, titles, and fixture metadata in
`bench/baselines/rival_bench_<timestamp>.json`.

Reference run (Windows 11 build 26300, Intel Core i5-14500HX, 13.7 GB RAM,
Python 3.14.6, PySide6 6.11.1, 5 runs):

| Scenario | Rival ready / settled RSS | Segmentillion ready / settled RSS | Segmentillion advantage |
| --- | --- | --- | --- |
| Blank window startup | 972 ms / 117 MB | 1,225 ms / 184 MB | Rival is 1.26x faster and uses 1.58x less memory |
| Open 50,000-paragraph plain text | 4,053 ms / 467 MB | 1,658 ms / 289 MB | 2.44x faster, 1.62x less memory |
| Open 30,000-paragraph rich ODT | 4,470 ms / 334 MB | 1,784 ms / 296 MB | 2.51x faster, 1.13x less memory |
| Cold-open SEGDOC4 container | Not supported | 1,768 ms / 434 MB | Capability difference |

The rival does not implement a page layout model. Its Pages field uses
`max(1, ceil(amount / quota))` with a configurable quota algorithm; the default
is 250 words per page, which estimates 2,522 pages for the rich fixture. The
Segmentillion result for the same content is 911 laid-out pages across two
SEGDOC4 segments. The rival starts faster on a blank window and uses less
memory there, while Segmentillion opens both large documents about two and a
half times faster and with lower settled memory. Run the script on your own
hardware before quoting these figures.

The page-scale ceiling is measured separately with `bench/limits_bench.py` and
documented in the
[PaginatedSegmentView README](https://github.com/berkaygediz/PaginatedSegmentView#readme).
The verified maximum is 34,000,000 blocks, 1,030,880 laid-out pages, and 1,360
segments in one document, with a 5.7 GB SEGDOC4 file cold-opening in about
2.1 s at 230 MB and a 6.3 GB peak during the build. That is 1,131x the 911-page
rich fixture and 409x the rival's 2,522-page quota estimate. The rival has no
real page layout at any scale, so the comparison is a capability ceiling, not
a timed rival result.

## Related probes

Focused regression probes for the paginated engines live in the standalone
[PaginatedDocumentView](https://github.com/berkaygediz/PaginatedDocumentView)
and
[PaginatedSegmentView](https://github.com/berkaygediz/PaginatedSegmentView)
repositories under their `tests/` and `probes/` directories. Each package's
`tests/run_all.py` provides the fast, deterministic baseline; the probes and
benchmarks here provide broader diagnostics and scale measurements.
