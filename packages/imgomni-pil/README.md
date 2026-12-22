# imgomni-pil

Qt-based inline image processor for text editors, powered by Pillow.

`ImgOmni` attaches to a `QTextEdit` or `QTextBrowser`-like editor and operates
on the Base64 data-URL image under the cursor. Edited images are written back
as self-contained data URLs, so documents remain portable and require no
external image files.

## Features

- Detect image elements at the cursor or inside a selection and expose
  availability through a Qt signal.
- Read and replace Base64 image data URLs (`get_data_url`,
  `replace_image_data`, `update_display_format`).
- Resize and display-width controls (`calculate_target_width`,
  `reset_image_width`, `upscale_image`) with a maximum pixel dimension of
  2500.
- Geometric operations: rotate 90 degrees, horizontal flip, vertical flip.
- Color adjustments: grayscale, auto color correction, brightness, contrast,
  and saturation up/down.
- Filters: blur and sharpen.
- Clipboard and file output: copy image and save image.
- Choose the output encoding with `save_format` (`ORIGINAL`, `JPEG`, or `PNG`).

## Requirements

- Python **3.14+**
- Runtime dependencies: `pillow>=12.2.0`, `pyside6>=6.11.1`

## Installation

Once published on PyPI:

```bash
pip install imgomni-pil
# or
uv add imgomni-pil
```

From the package directory:

```bash
pip install .
```

Editable development install from the repository root:

```bash
pip install -e packages/imgomni-pil
```

## Usage

```python
from imgomni import ImgOmni

# editor: QTextEdit / QTextBrowser-like widget containing data: image URLs
self.imgomni = ImgOmni(self.editor)
```

Connect to signals to keep toolbar actions and status messages in sync:

```python
imgomni.image_processed.connect(lambda message: ...)
imgomni.image_warning.connect(lambda message: ...)
imgomni.image_availability_changed.connect(lambda available: ...)
```

## Signals

| Signal | Emitted when |
| --- | --- |
| `image_processed(str)` | An image operation completes (message text). |
| `image_warning(str)` | An operation cannot run, for example no image is selected. |
| `image_availability_changed(bool)` | Cursor/selection image state or editor writability changes. |

## API overview

| Method group | Methods |
| --- | --- |
| Detection | `has_image_at_cursor`, `find_image_cursor`, `get_data_url`, `get_display_width` |
| Conversion | `data_url_to_qimage`, `qimage_to_pil`, `pil_to_base64`, `qimage_to_base64`, `calculate_target_width` |
| Replacement | `update_display_format`, `replace_image_data`, `apply_operation` |
| Geometry | `rotate_90_degrees`, `flip_image_horizontal`, `flip_image_vertical`, `upscale_image`, `reset_image_width` |
| Color and filters | `convert_to_grayscale`, `auto_color_correction`, `increase_brightness`, `decrease_brightness`, `increase_contrast`, `decrease_contrast`, `increase_color_saturation`, `decrease_color_saturation`, `apply_blur_filter`, `apply_sharpen_filter` |
| Output | `copy_image`, `save_image` |

## Examples

A self-contained example is included in `examples/basic.py`. Run it from the
package directory:

```bash
python examples/basic.py
```

The example creates an inline data-URL image in a `QTextEdit`, attaches `ImgOmni`, rotates the image, and prints its dimensions and emitted signal message. It defaults to the Qt offscreen platform so it also runs in headless environments.

## Building and releasing with uv

The package is self-contained and can be moved to its own repository without
changes. Build distributions with uv from the package directory:

```bash
uv build
```

This writes the 1.0.0 wheel and source distribution (`dist/*.whl` and
`dist/*.tar.gz`). The source distribution includes `src/`, `tests/`,
`examples/`, `README.md`, `LICENSE`, `SECURITY.md`, and `pyproject.toml`.

Upload to PyPI manually when a release is ready. Use an account-scoped API
token for a package's first upload and a project-scoped token afterwards:

```bash
UV_PUBLISH_TOKEN=... uv publish --trusted-publishing never
```

A tag matching `v*`, or a manual workflow run with a tag, triggers the
included `.github/workflows/release.yml`. The workflow tests the package on
Ubuntu and Windows, runs Ruff, runs the tests and example, builds the
distributions, and attaches the wheel and source distribution to the GitHub
release. It does not upload to PyPI.

## Security

Report security issues privately as described in [SECURITY.md](SECURITY.md).

## Tests

From the package directory:

```bash
python tests/run_all.py
```

The suite runs with the Qt offscreen platform and passes **16/16
checks**: version metadata, cursor detection, availability signals, data URL
decoding and dimensions, rotation and dimension swap, flip, grayscale
equalization, brightness adjustment, invalid payload rejection, read-only
behavior, writable re-enable, no-image state, and warning-free valid
operations.

## Notes and limits

- Only Base64 `data:image/...` image sources are processed; external file paths
  are ignored.
- The default `save_format="ORIGINAL"` preserves the source MIME format; JPEG
  conversions flatten pixels according to the source image alpha where
  applicable.
- The editor must be writable for availability to report `True`.

## License

Apache License 2.0. See [LICENSE](LICENSE).
