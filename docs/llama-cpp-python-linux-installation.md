# Building `llama-cpp-python` on Linux

The optional local AI runtime for Segmentillion is
[`llama-cpp-python`](https://github.com/abetlen/llama-cpp-python). Installing
it enables local Docimo inference without sending prompts to a remote provider.
This guide describes source builds with an explicit compute backend.

## Requirements

- Python **3.14+** matching the environment that runs Segmentillion.
- A C/C++ compiler and build tools:
  - Debian/Ubuntu: `sudo apt install build-essential`
  - Fedora/RHEL: `sudo dnf groupinstall "Development Tools"`
- CMake and Ninja (recent releases):
  - Debian/Ubuntu: `sudo apt install cmake ninja-build`
  - Fedora/RHEL: `sudo dnf install cmake ninja-build`
- `pip` updated in the active environment:
  `python -m pip install --upgrade pip`.
- For CPU/OpenBLAS builds:
  - Debian/Ubuntu: `sudo apt install libopenblas-dev`
  - Fedora/RHEL: `sudo dnf install openblas-devel`
- For CUDA builds: a compatible NVIDIA driver, CUDA Toolkit 12.x or 13.x, and
  `nvcc` available on `PATH`.
- For Vulkan builds:
  - Debian/Ubuntu: `sudo apt install libvulkan-dev`
  - Fedora/RHEL: `sudo dnf install vulkan-loader-devel`
  plus a Vulkan-capable driver/ICD.

Run the commands in bash from the Segmentillion virtual environment. If you use
`uv`, replace `pip install` with
`uv pip install --python .venv/bin/python`.

## CPU build with OpenBLAS

```bash
CMAKE_ARGS="-DGGML_BLAS=ON -DGGML_BLAS_VENDOR=OpenBLAS" \
FORCE_CMAKE=1 \
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

## CUDA build

```bash
CMAKE_ARGS="-DGGML_CUDA=on" \
FORCE_CMAKE=1 \
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

Check that `nvcc --version` reports a toolkit supported by your driver. If CMake
cannot find the CUDA compiler, add its directory to `PATH` or pass
`-DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc`.

## Vulkan build

```bash
CMAKE_ARGS="-DGGML_VULKAN=on" \
FORCE_CMAKE=1 \
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

Ensure the Vulkan loader and your GPU's ICD are installed before building.

## Verify the installation

```bash
python -c "import llama_cpp; print(llama_cpp.__version__)"
```

Start Segmentillion, open the Docimo panel with `Ctrl+Shift+D`, and select a
local GGUF model in the assistant settings. Model files are not bundled with
Segmentillion.

## Troubleshooting

- **Missing headers or linker errors:** install the C++ build tools and the
  OpenBLAS/Vulkan/CUDA development packages listed above for your distribution.
- **CMake cannot find OpenBLAS:** pass an explicit prefix such as
  `-DCMAKE_PREFIX_PATH=/usr/lib/x86_64-linux-gnu` or set `OpenBLAS_HOME`.
- **Wayland or headless Qt session:** install the Qt xcb/Wayland runtime
  libraries required by PySide6, or test with `QT_QPA_PLATFORM=offscreen` for
  headless checks.
- **CUDA toolkit mismatch:** install a toolkit version compatible with the
  driver, or use a Vulkan/CPU build instead.

The pure-Python fallback and all non-AI features of Segmentillion work without
`llama-cpp-python`; the package is optional.
