# Segmentillion documentation

This directory contains technical and setup documentation for Segmentillion
and its bundled library.

## Guides

| Document | Purpose |
| --- | --- |
| [Architecture](ARCHITECTURE.md) | Application structure, module responsibilities, data flows, and testing strategy |
| [Document format](FORMAT.md) | Native `.segdoc4` files and the SEGDOC4 segmented container |
| [Branding](BRANDING.md) | Visual identity, palette, asset inventory, and regeneration workflow |
| [Releasing](RELEASING.md) | Package build order, uv commands, trusted publishing, and version updates |
| [llama-cpp-python on Windows](llama-cpp-python-windows-installation.md) | Optional local AI runtime source build with CPU/OpenBLAS, CUDA, or Vulkan |
| [llama-cpp-python on Linux](llama-cpp-python-linux-installation.md) | Optional local AI runtime source build with CPU/OpenBLAS, CUDA, or Vulkan |

## Related documents

- [Project README](../README.md) - overview, installation, usage, and library table
- [Benchmarks](../bench/README.md) - methodology, tools, and measurement policy
- [Contributing](../CONTRIBUTING.md) - development workflow and tests
- [Security policy](../SECURITY.md) - vulnerability reporting and security model
- [Code of Conduct](../CODE_OF_CONDUCT.md) - community standards

## Library documentation

Each library has its own README and independent distribution metadata:

- [dynaodt](https://github.com/berkaygediz/dynaODT)
- [dynartf](https://github.com/berkaygediz/dynaRTF)
- [imgomni-pil](../packages/imgomni-pil/README.md) (bundled in this repository)
- [paginated-document-view](https://github.com/berkaygediz/PaginatedDocumentView)
- [paginated-segment-view](https://github.com/berkaygediz/PaginatedSegmentView)
