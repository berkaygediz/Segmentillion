# Contributing to Segmentillion

Thank you for your interest in Segmentillion. Contributions that improve the
application, the libraries, documentation, tests, or benchmarks are welcome.

By participating in this project you agree to follow the
[Code of Conduct](CODE_OF_CONDUCT.md). All contributions are accepted under the
Apache License 2.0.

## Ways to contribute

- Report reproducible bugs and propose focused improvements through the
  repository issue tracker.
- Improve documentation, examples, type annotations, error messages, and tests.
- Fix defects in the application, the bundled `imgomni-pil` package, or the
  standalone libraries.
- Add reproducible benchmark evidence for scale or performance changes.

Please do not include personal data, local absolute paths, API keys, or private
documents in issues, commits, or test fixtures.

## Development environment

Requirements: Python 3.14+ and a working Qt 6 / PySide6 runtime.

```bash
git clone <repository-url>
cd Segmentillion
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install --no-deps -e .
```

`requirements.txt` installs the four published libraries from PyPI and the
bundled `imgomni-pil` package from `packages/imgomni-pil/` in editable mode.

For headless Linux environments, install the usual Qt platform libraries and
run with `QT_QPA_PLATFORM=offscreen`.

Optional local AI support is documented in
[`docs/llama-cpp-python-windows-installation.md`](docs/llama-cpp-python-windows-installation.md)
and
[`docs/llama-cpp-python-linux-installation.md`](docs/llama-cpp-python-linux-installation.md).

## Repository map

| Path | Content |
| --- | --- |
| `src/segmentillion/` | Desktop application, themes, translations, session state, encryption |
| `src/segmentillion/modules/` | Pagination integration, Docimo AI panel/providers, shared helpers |
| `tests/` | Project-level integrity tests |
| `packages/imgomni-pil/` | Bundled inline image library, tests, and example |
| `bench/` | Benchmark, comparison, and compression tools |
| `docs/` | Architecture, format, branding, and platform guides |
| `scripts/` | Reproducible brand asset generator and build drivers |

Four standalone libraries live in their own repositories:
[`dynaODT`](https://github.com/berkaygediz/dynaODT),
[`dynaRTF`](https://github.com/berkaygediz/dynaRTF),
[`PaginatedDocumentView`](https://github.com/berkaygediz/PaginatedDocumentView),
and
[`PaginatedSegmentView`](https://github.com/berkaygediz/PaginatedSegmentView).
`imgomni-pil` is bundled in `packages/imgomni-pil/` in this repository and
mirrored in its own repository.

## Making changes

1. Create a topic branch from `main`:

   ```bash
   git checkout -b feature/short-description
   ```

2. Keep each change focused and consistent with surrounding code style.
   Follow PEP 8, use clear names, and keep comments/docstrings accurate. The
   project is checked with Ruff
   (`ruff check packages/imgomni-pil src bench tests scripts`).
3. Update tests and documentation when behavior, formats, commands, or public
   APIs change. For format changes, update
   [`docs/FORMAT.md`](docs/FORMAT.md) and both the writer and
   reader tests.
4. For Qt code, avoid blocking the GUI thread and keep widget lifetimes safe
   under the offscreen platform. Tests must pass with `QT_QPA_PLATFORM=offscreen`.
5. Do not commit generated build output, virtual environments, local backups,
   or benchmark result dumps.

## Running tests and checks

From the repository root:

```bash
python tests/run_all.py
python packages/imgomni-pil/tests/run_all.py
python packages/imgomni-pil/examples/basic.py
ruff check packages/imgomni-pil src bench tests scripts
```

Each standalone library repository has its own test runner and example.
Diagnostic probes for the paginated engines live in the
[`PaginatedDocumentView`](https://github.com/berkaygediz/PaginatedDocumentView)
and
[`PaginatedSegmentView`](https://github.com/berkaygediz/PaginatedSegmentView)
repositories.

Benchmark reproduction steps are in [`bench/README.md`](bench/README.md).
Privileged timings and memory numbers should only be cited together with the
commands/environment that produced them.

## Library changes

Four libraries (`dynaodt`, `dynartf`, `paginated-document-view`, and
`paginated-segment-view`) are published on PyPI and maintained in their own
repositories. Make changes there, update tests, README, and version, and
publish a new release before updating the dependency version in Segmentillion.
`imgomni-pil` is maintained in `packages/imgomni-pil/` for now and installed
from that folder in editable mode; keep its tests, example, README, and version
in sync with its standalone repository until its first PyPI release.

- Keep the public API and `__version__` consistent with the library tests.
- Do not add a dependency on the Segmentillion application to any library.
- Update `requirements.txt` and `pyproject.toml` in Segmentillion when a
  published library release changes, or update the bundled `imgomni-pil`
  package directly.

## Commit and pull-request workflow

Write concise commit messages describing the change and why it is needed.
Before opening a pull request:

- Rebase or merge the latest `main` locally.
- Run the full test and lint commands above.
- Confirm no personal data, credentials, or generated artifacts are staged.
- Describe the motivation, user-visible behavior, tests run, and any
  compatibility or format impact in the pull request.

Maintainers review pull requests for correctness, test coverage, safety, and
consistency with the documented architecture. Requested changes should be
addressed in the same branch before merge.

## Reporting issues

Use the repository issue tracker for bugs and feature requests. Include the
operating system, Segmentillion version, Python/PySide6 versions, exact steps,
and relevant logs or screenshots. Security vulnerabilities must be reported
privately following [`SECURITY.md`](SECURITY.md), not through public issues.

## License

By contributing, you agree that your contributions will be licensed under the
Apache License 2.0, as described in [`LICENSE`](LICENSE).
