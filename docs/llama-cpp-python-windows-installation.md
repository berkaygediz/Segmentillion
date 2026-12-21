# Building `llama-cpp-python` on Windows

The optional local AI runtime for Segmentillion is
[`llama-cpp-python`](https://github.com/abetlen/llama-cpp-python). Installing
it enables local Docimo inference without sending prompts to a remote provider.
This guide describes source builds with an explicit compute backend.

## Requirements

- Python **3.14+** matching the environment that runs Segmentillion.
- A C/C++ compiler:
  - Visual Studio 2022 Build Tools with the **Desktop development with C++**
    workload, including the Windows SDK and CMake tools.
- CMake (the latest release, or the copy bundled with Visual Studio).
- `pip` updated in the active environment:
  `python -m pip install --upgrade pip`.
- For CPU/OpenBLAS builds: an OpenBLAS installation and its headers/libraries
  discoverable by CMake (for example via MSYS2 or a prebuilt OpenBLAS tree).
- For CUDA builds: a compatible NVIDIA driver, CUDA Toolkit 12.x or 13.x, and
  `nvcc` available on `PATH`.
- For Vulkan builds: the LunarG Vulkan SDK and a Vulkan-capable driver.

Run the commands in PowerShell from the Segmentillion virtual environment.
If you use `uv`, replace `pip install` with
`uv pip install --python .venv\Scripts\python.exe`.

## CPU build with OpenBLAS

```powershell
$env:CMAKE_ARGS = "-DGGML_BLAS=ON -DGGML_BLAS_VENDOR=OpenBLAS"
$env:FORCE_CMAKE = "1"
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

Make sure CMake can find OpenBLAS (set `CMAKE_PREFIX_PATH` or
`OpenBLAS_HOME` if it is installed in a non-standard location).

## CUDA build

```powershell
$env:CMAKE_ARGS = "-DGGML_CUDA=on"
$env:FORCE_CMAKE = "1"
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

Confirm that `nvcc --version` reports a toolkit supported by your driver and
that the build tools can locate the CUDA compiler. If CMake cannot find CUDA,
open a Developer PowerShell for Visual Studio and retry.

## Vulkan build

```powershell
$env:CMAKE_ARGS = "-DGGML_VULKAN=on"
$env:FORCE_CMAKE = "1"
pip install llama-cpp-python --upgrade --force-reinstall --no-cache-dir --verbose
```

Vulkan builds require the SDK environment to be initialized (the SDK installer
normally adds `VULKAN_SDK` and updates `PATH`).

## Verify the installation

```powershell
python -c "import llama_cpp; print(llama_cpp.__version__)"
```

Start Segmentillion, open the Docimo panel with `Ctrl+Shift+D`, and select a
local GGUF model in the assistant settings. Model files are not bundled with
Segmentillion.

## Troubleshooting

- **Compiler not found:** run the build from "x64 Native Tools Command Prompt
  for VS 2022" or a Developer PowerShell, and confirm `cl.exe` and `cmake` are
  on `PATH`.
- **OpenBLAS not found:** pass its prefix explicitly, for example
  `$env:CMAKE_PREFIX_PATH = "C:\path\to\openblas"`, then delete the build cache
  and reinstall without `--no-cache-dir`.
- **CUDA toolkit mismatch:** install a toolkit version compatible with the
  driver, or use a Vulkan/CPU build instead.
- **Long path or build errors:** run the build from a short path such as
  `C:\build\llama-cpp-python` and keep the virtual environment in a writable
  location.

The pure-Python fallback and all non-AI features of Segmentillion work without
`llama-cpp-python`; the package is optional.
