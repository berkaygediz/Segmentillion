# Segmentillion architecture

Segmentillion is a PySide6 desktop application with internal modules, four
reusable libraries installed from PyPI, and the bundled `imgomni-pil` library
under `packages/imgomni-pil/`. The application and libraries share no hidden
global state beyond Qt's standard application objects, and each library can be
installed independently.

## High-level components

```text
User
  |
  v
Segmentillion application (src/segmentillion/)
  |-- main.py: startup window, workspace, menus/actions, file dialogs, print
  |-- themes.py: six theme palettes
  |-- modules/
  |     |-- paginatedtextbrowser.py: classic PaginatedDocumentView integration
  |     |-- llm.py / llm_ui.py / llm_providers.py / llm_common.py: Docimo AI
  |     |-- appstate.py: session.json persistence
  |     \-- globals.py: defaults, filters, 14-language translations
  |
  |-- Bundled library (packages/imgomni-pil/)
  |     \-- imgomni-pil: inline Base64 image operations
  |
  \-- Libraries from PyPI
        |-- dynaodt: ODT -> HTML
        |-- dynartf: RTF/MSG -> HTML
        |-- paginated-document-view: classic paginated QTextBrowser
        \-- paginated-segment-view: segmented engine + SEGDOC4 container
```

## Application startup and windows

`segmentillion.main.main()` creates the `QApplication`, sets the organization
and application names to `Segmentillion`, sets the application version from
`src/segmentillion/__init__.py`, and shows `ControlInfoWindow`. After its
short timer elapses, `ControlInfoWindow.showWS()` constructs and shows the
`WorkspaceWindow`. Keeping the startup window separate allows the splash-like
startup panel to close before the main workspace is displayed.

`WorkspaceWindow` owns menus, toolbars, file actions, themes, language
selection, the classic `PaginatedDocumentView` editor (`DocumentArea`), and
the optional segmented workspace. It mixes in `LLMDocimoMixin` for the Docimo
assistant panel. `AboutWindow` reports the version, branding version, license,
and the bundled library. `HelpWindow` displays the localized shortcut reference.

### Classic and segmented views

The application has two document presentations:

- **Classic view** uses `PaginatedDocumentView` through
  `modules/paginatedtextbrowser.py`. It is used for ordinary documents and
  saves `.segdoc4` as readable HTML.
- **Segmented view** uses `SegmentStore`, `SegmentedCanvas`, and
  `SegmentedWindow` from `paginated-segment-view`. It is selected when imported
  HTML reaches the `segmentedRouteMB` threshold (default 1 MB) or when opening
  a `.segdoc4` file whose header begins with `SEGDOC4`. It saves `.segdoc4` as
  the SEGDOC4 container.

Both views share editing actions through the `_editor` property, which returns
the active segment editor in segmented mode and `DocumentArea` otherwise.

## File flows

### Open

1. QFileDialog applies `globals.py`'s read filter.
2. Encoding is detected with `chardet` for text paths.
3. Dispatch by extension/content:
   - `.segdoc4`: if the first 8 bytes match `SEGDOC4\0`, load with
     `SegmentStore.load`; otherwise read UTF-8 HTML into the classic view.
   - `.docx`: convert with `mammoth`.
   - `.rtf` / `.msg`: convert with `dynartf`.
   - `.odt`: convert with `dynaodt`.
   - `.md`: load Markdown through the editor.
   - Other text: load as plain text.
4. Converted documents whose HTML length reaches `segmented_threshold` are
   passed to the segmented route; otherwise they load into the classic view.
5. Pagination and title/status bar state refresh after loading.

### Save

- Segmented view: requires a `.segdoc4` file name and calls
  `SegmentStore.save`, writing SEGDOC4 atomically.
- Classic view:
  - `.segdoc4` writes UTF-8 HTML from the editor.
  - `.md` writes Markdown.
  - Other extensions write plain text.
- Source formats that are import-only (`.docx`, `.odt`, `.rtf`, `.msg`) route
  Save through Save As so the user chooses a writable target format.

## Document libraries

### `paginated-document-view`

This library owns pagination mechanics: page-break scanning, table-aware break
rules, virtual 8-page windowing, draft typing mode, edit gates near the Qt
`2^23` px layout wall, selection hit testing, and painting. It has no knowledge
of Segmentillion's file formats.

### `paginated-segment-view`

This library composes `PaginatedDocumentView` segments behind a single scroll
surface. `SegmentStore` splits HTML at block boundaries and manages warm/cold
state, streaming builds, find/replace, and SEGDOC4 file I/O. `SegmentedWindow`
handles activation, scrolling, selection, undo flow, and search UI bindings.
The format is documented in [FORMAT.md](FORMAT.md).

### Converters and image processing

- `dynaodt` uses only the standard library and emits self-contained HTML with
  inline CSS and Base64 images.
- `dynartf` routes encapsulated RTF through `rtfparse`, native RTF through its
  own state machine, and `.msg` bodies through `extract_msg` +
  `compressed_rtf`.
- `imgomni-pil` operates on Base64 image elements under the editor cursor and
  writes edits back as data URLs.

## State and persistence

`modules/appstate.py` implements `SessionStore`, a JSON-backed compatibility
layer that replaces QSettings-style access. It stores `session.json` under the
Qt `AppDataLocation` for the `Segmentillion` organization. The `content` key is
explicitly ignored so document bodies are never persisted; settings such as
window scale, default directory, file name, scroll position, theme, language,
zoom, and adaptive response timing are stored. Writes go to a temporary file
and use `os.replace` for atomic replacement. Corrupt or unreadable files are
ignored and the store starts empty.

## Docimo AI assistant

The Docimo panel is split into:

- `llm.py`: panel lifecycle, chat orchestration, local model handling
  (`llama_cpp` imported lazily/optionally), streaming, and UI integration.
- `llm_ui.py`: chat widgets, animations, styled controls, and message bubbles.
- `llm_providers.py`: provider registry (`openrouter`, `gemini`, `groq`,
  `mistral`, `sambanova`, `nvidia`, and custom OpenAI-compatible endpoints),
  keyring-backed key storage, model fetching, and threaded streaming worker.
- `llm_common.py`: translation helper, active theme lookup, and thinking-tag
  parsing/stripping.

Remote calls use `requests` in a worker `QThread`; API keys are read from the
OS keyring and never written to `session.json`. Local inference is optional
and documented in the platform guides under `docs/`.

## Themes and localization

`themes.py` defines a `ThemePalette` data class and six palettes: `light`,
`dark`, `frutiger_aero`, `win98`, `luna`, and `aqua`. `get_theme()` and
`normalize_theme_code()` provide safe fallback. `modules/globals.py` holds
defaults, file filters, and translation dictionaries for 14 languages
(English, German, Spanish, Turkish, Azerbaijani, Chinese, Korean, Japanese,
Arabic, Russian, French, Greek, Hebrew, and Kinyarwanda). Missing keys fall
back to English through `tr()`/`trl()`.

## Document storage

`.segdoc4` files are stored as plain UTF-8 HTML or as a compressed SEGDOC4
container without password-based encryption. Protect sensitive documents with
operating-system account permissions and disk encryption. See
[FORMAT.md](FORMAT.md) and [SECURITY.md](../SECURITY.md).

## Testing and quality gates

- `tests/run_all.py`: application/core tests including versions, session
  persistence, thinking-tag parsing, SEGDOC4 container checks, and an
offscreen smoke check of the workspace and About/Help dialogs.
- `packages/imgomni-pil/tests/run_all.py` covers the bundled library's public
  API and invariants, and `packages/imgomni-pil/examples/basic.py` runs in CI
  and release validation.
- The four PyPI libraries have their own `tests/run_all.py`, self-contained
  `examples/basic.py`, and diagnostic probes or demos in their standalone
  repositories.
- `bench/` contains reproducible performance and compression tools with
  deterministic identity gates.
- `.github/workflows/ci.yml` runs Ruff, the project tests, and the bundled
  `imgomni-pil` tests and example on Linux with Qt's offscreen platform.
- `scripts/generate_brand_assets.py` regenerates the flat visual assets and
  `scripts/capture_banner.py` captures the full-screen project banner from the
  running application. See [BRANDING.md](BRANDING.md).

## Packaging

The root distribution uses Hatchling with a `src` layout, exposes the
`segmentillion` console script, and declares optional extras `local-ai` for
`llama-cpp-python` and `build` for PyInstaller and Nuitka. Four libraries
(`dynaodt`, `dynartf`, `paginated-document-view`, and `paginated-segment-view`)
are standalone Hatchling packages maintained and published from their own
repositories. `imgomni-pil` remains bundled in `packages/imgomni-pil/` with its
own pyproject, tests, example, and release workflow, and is wired into the
root uv workspace and editable installs until its PyPI publication is
available. See [RELEASING.md](RELEASING.md) for build and publishing steps.
`Segmentillion.spec` and `SegmentillionPortable.spec`
build PyInstaller onedir and single-file applications with the application
icon, keyring metadata, version resource, and optional `llama_cpp` data.
`installer/Segmentillion.iss` builds x64 or arm64 Inno Setup installers, and
`scripts/build_windows.ps1` drives PyInstaller, Nuitka, portable archives,
installers, and checksums on native Windows hosts. `scripts/build_linux.sh`
builds Linux portable archives and Debian packages on native Linux hosts using
`installer/linux/segmentillion.desktop` and `installer/linux/segmentillion.xml`.
`.github/workflows/release.yml` runs tests and builds Windows x64 and Linux x64
and arm64 packages on version tags, then attaches all artifacts to the GitHub
release. Standalone package repositories include their own test and release
workflows for wheel, source distribution, and PyPI publication.
