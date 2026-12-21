# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | Yes |
| < 1.0 | No |

Security fixes are issued for the current 1.0.x line. Please include the exact
Segmentillion version (`1.0.0.0` for the first stable release) and operating
system in every report.

## Reporting a vulnerability

Do not report security vulnerabilities in public issues, discussions, or pull
requests. Report them privately to the project maintainers through the
repository host's private security advisory channel or the private maintainer
contact listed by the repository host.

Please include as much of the following as possible:

- Affected version, component, and operating system.
- A clear description of the issue and its potential impact.
- Minimal reproduction steps or a proof of concept.
- Any known mitigations.
- Whether the issue is in the application, a bundled library, packaging, or the
  document format.

### What to expect

- We aim to acknowledge reports within 48 hours.
- We will investigate and confirm the scope of the issue, then prepare a fix
  for the supported 1.0.x line.
- We will keep reporters informed of progress and coordinate disclosure after
  a fix is available.
- Reports that are declined will receive an explanation of the reasoning.

Please act in good faith and avoid accessing, modifying, or disclosing data
that does not belong to you while testing.

## Security model and notes

### Local documents

`.segdoc4` files are stored without password-based encryption. Classic files
are UTF-8 HTML and large segmented files are compressed SEGDOC4 containers;
both are readable by any process with access to the file. Protect sensitive
documents with operating-system account permissions and full-disk encryption.
The layout is documented in [`docs/FORMAT.md`](docs/FORMAT.md).

### AI assistant and credentials

The optional Docimo assistant sends requests only to the local runtime or to
the provider configured by the user. Remote API keys are stored through the
operating system keyring using the `keyring` package and are not written to the
session store. Data sent to a remote provider is subject to that provider's
terms and privacy policy; use local `llama-cpp-python` models when content
must remain on the machine.

### Session data

`SessionStore` writes `session.json` under the Qt `AppDataLocation` directory
for the `Segmentillion` organization. Document content is explicitly excluded
from persistence. User-chosen directories and file names can be recorded for
session restore, so handle that file with the same care as other desktop
application settings.

### Third-party dependencies

Segmentillion and its libraries depend on third-party Python and Qt packages
(PySide6, mammoth, Pillow, keyring, requests, zstandard, and the document
converters). Security reports about a third-party dependency should be
reported to that project upstream as well as to this project if Segmentillion's
usage is affected.
