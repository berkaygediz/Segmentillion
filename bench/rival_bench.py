"""Desktop benchmark: Segmentillion against an anonymous rival editor.

Both applications run as real Windows GUI processes with fresh state.
Each scenario launches a fresh process; the load time is measured from
process creation until the main window title identifies the loaded document
(or the blank window for the startup scenario).

The rival is supplied at run time through ``--rival`` or the
``RIVAL_EDITOR_EXE`` environment variable so its identity stays out of the
repository. It is assumed to be a single-instance application that keeps its
cache in a portable ``Data`` directory next to the executable; a non-portable
installation folder is copied to a temporary directory first.

Segmentillion stores its session under the Qt AppDataLocation. The session
file is backed up, removed before every Segmentillion launch, and restored
when the benchmark exits so blank startup never reopens a previous document.

Usage:
    python bench/rival_bench.py --rival path/to/rival.exe --runs 5
    python bench/rival_bench.py --runs 3
"""

from __future__ import annotations

import argparse
import atexit
import ctypes
import ctypes.wintypes as wt
import datetime
import html
import json
import math
import os
import platform
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
PROJECT_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
DEFAULT_OUTPUT_DIR = ROOT / "bench" / "baselines"

PLAIN_PARAGRAPHS = 50_000
RICH_PARAGRAPHS = 30_000
HEADING_EVERY = 500
POLL_SECONDS = 0.015
SETTLE_SECONDS = 1.0

user32 = ctypes.windll.user32
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)


# --- fixtures ------------------------------------------------------------


def _odt_document(
    rich_paragraphs: int,
) -> tuple[bytes, bytes, str, str, str, str]:
    """Build a minimal valid ODT and its equivalent HTML."""
    content_ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"'
    )
    styles_ns = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
        'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"'
    )

    content_parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<office:document-content {content_ns} office:version="1.3">',
        "<office:automatic-styles>",
        (
            '<style:style style:name="Strong" style:family="text">'
            '<style:text-properties fo:font-weight="bold"/></style:style>'
        ),
        (
            '<style:style style:name="Emphasis" style:family="text">'
            '<style:text-properties fo:font-style="italic"/></style:style>'
        ),
        (
            '<style:style style:name="Body" style:family="paragraph" '
            'style:parent-style-name="Standard"/>'
        ),
        "</office:automatic-styles>",
        "<office:body><office:text>",
    ]
    html_parts = [
        "<h1>Segmentillion benchmark report</h1>",
        "<p>Generated rich text fixture for the desktop comparison.</p>",
    ]

    section = 0
    for index in range(rich_paragraphs):
        if index % HEADING_EVERY == 0:
            section += 1
            title = f"Section {section}: Structured rich text"
            content_parts.append(
                f'<text:h text:outline-level="1">{title}</text:h>'
            )
            html_parts.append(f"<h1>{title}</h1>")
        content_parts.append(
            f'<text:p text:style-name="Body">Paragraph {index}: '
            "editable <text:span text:style-name=\"Strong\">bold</text:span> "
            "and <text:span text:style-name=\"Emphasis\">italic</text:span> "
            "text with enough words to exercise line wrapping and page "
            "breaks in a paginated document.</text:p>"
        )
        html_parts.append(
            f"<p>Paragraph {index}: editable "
            "<strong>bold</strong> and <em>italic</em> text with enough "
            "words to exercise line wrapping and page breaks in a paginated "
            "document.</p>"
        )
    content_parts.append("</office:text></office:body></office:document-content>")

    styles = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<office:document-styles {styles_ns} office:version="1.3">'
        "<office:styles>"
        '<style:style style:name="Standard" style:family="paragraph" '
        'style:class="text"/>'
        "</office:styles>"
        "<office:automatic-styles/>"
        "<office:master-styles/>"
        "</office:document-styles>"
    )
    meta = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-meta '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'office:version="1.3"><office:meta/></office:document-meta>'
    )
    settings = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<office:document-settings '
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'office:version="1.3"><office:settings/></office:document-settings>'
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<manifest:manifest '
        'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" '
        'manifest:version="1.3">'
        '<manifest:file-entry manifest:full-path="/" manifest:version="1.3" '
        'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" '
        'manifest:media-type="text/xml"/>'
        '<manifest:file-entry manifest:full-path="styles.xml" '
        'manifest:media-type="text/xml"/>'
        '<manifest:file-entry manifest:full-path="meta.xml" '
        'manifest:media-type="text/xml"/>'
        '<manifest:file-entry manifest:full-path="settings.xml" '
        'manifest:media-type="text/xml"/>'
        "</manifest:manifest>"
    )
    return (
        "".join(content_parts).encode("utf-8"),
        styles.encode("utf-8"),
        "\n".join(html_parts),
        meta,
        settings,
        manifest,
    )


def _ensure_qt_application():
    """Create the offscreen QApplication needed to build SEGDOC4 fixtures."""
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication([])
    return app


def build_fixtures(root: Path) -> tuple[dict[str, Path], dict]:
    """Create deterministic documents and report fixture metadata."""
    _ensure_qt_application()
    root.mkdir(parents=True, exist_ok=True)
    fixtures: dict[str, Path] = {}

    plain = root / "plain_50k.txt"
    with plain.open("w", encoding="utf-8", newline="\n") as handle:
        for index in range(PLAIN_PARAGRAPHS):
            handle.write(
                f"Paragraph {index}: plain text benchmark line with several "
                "words for a consistent document layout.\n"
            )
    fixtures["plain"] = plain

    rich_odt = root / "rich_30k.odt"
    content, styles, rich_html, meta, settings, manifest = _odt_document(
        RICH_PARAGRAPHS
    )
    with zipfile.ZipFile(rich_odt, "w", zipfile.ZIP_DEFLATED) as archive:
        stored = zipfile.ZipInfo("mimetype")
        stored.compress_type = zipfile.ZIP_STORED
        archive.writestr(stored, "application/vnd.oasis.opendocument.text")
        archive.writestr("content.xml", content)
        archive.writestr("styles.xml", styles)
        archive.writestr("meta.xml", meta)
        archive.writestr("settings.xml", settings)
        archive.writestr("META-INF/manifest.xml", manifest)
    fixtures["rich_odt"] = rich_odt

    segdoc4 = root / "rich_30k.segdoc4"
    from paginated_segment_view import SegmentStore

    store = SegmentStore(rich_html)
    store.save(str(segdoc4))
    fixtures["segdoc4"] = segdoc4

    text = html.unescape(re.sub(r"<[^>]+>", " ", rich_html))
    words = len(text.split())
    cold = SegmentStore.load(str(segdoc4), early_cool=True)
    metadata = {
        "rich_paragraphs": RICH_PARAGRAPHS,
        "rich_words": words,
        "rich_characters": len(text),
        "rich_html_bytes": len(rich_html.encode("utf-8")),
        "rich_odt_bytes": rich_odt.stat().st_size,
        "segdoc4_segments": len(cold.segments),
        "segdoc4_pages": cold.total_pages(),
        "rival_default_words_per_page": 250,
        "rival_page_estimate": math.ceil(words / 250),
    }
    del cold, store
    return fixtures, metadata


# --- process measurement -------------------------------------------------


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        root = psutil.Process(proc.pid)
        processes = root.children(recursive=True) + [root]
    except psutil.Error:
        processes = []
    for process in processes:
        try:
            process.kill()
        except psutil.Error:
            pass
    if processes:
        psutil.wait_procs(processes, timeout=3)
    try:
        proc.wait(timeout=2)
    except subprocess.TimeoutExpired:
        pass


def _tree_pids(proc: subprocess.Popen) -> set[int]:
    try:
        root = psutil.Process(proc.pid)
    except psutil.Error:
        return {proc.pid}
    pids = {root.pid}
    try:
        for child in root.children(recursive=True):
            pids.add(child.pid)
    except psutil.Error:
        pass
    return pids


def _tree_rss_mb(pids: set[int]) -> float:
    total = 0
    for pid in pids:
        try:
            total += psutil.Process(pid).memory_info().rss
        except psutil.Error:
            pass
    return total / (1024 * 1024)


def _windows_for(pids: set[int]) -> list[tuple[int, str, int, int]]:
    result: list[tuple[int, str, int, int]] = []

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value not in pids:
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        rect = wt.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width >= 300 and height >= 200:
            result.append((hwnd, buffer.value, width, height))
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return result


def measure_launch(
    command: list[str],
    cwd: Path,
    env: dict[str, str],
    marker: str,
    timeout: float,
) -> dict:
    """Launch one GUI app and measure until its window title matches marker."""
    proc = subprocess.Popen(
        command,
        cwd=str(cwd) if cwd else None,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    started = time.perf_counter()
    ready_ms = None
    window_title = None
    window_size = None
    peak_rss = 0.0
    try:
        while time.perf_counter() - started < timeout:
            pids = _tree_pids(proc)
            peak_rss = max(peak_rss, _tree_rss_mb(pids))
            visible = _windows_for(pids)
            matches = [item for item in visible if marker in item[1].lower()]
            if matches:
                _, window_title, width, height = max(
                    matches, key=lambda item: item[2] * item[3]
                )
                window_size = [width, height]
                ready_ms = (time.perf_counter() - started) * 1000
                break
            if proc.poll() is not None:
                break
            time.sleep(POLL_SECONDS)
        settle_start = time.perf_counter()
        while time.perf_counter() - settle_start < SETTLE_SECONDS:
            pids = _tree_pids(proc)
            peak_rss = max(peak_rss, _tree_rss_mb(pids))
            time.sleep(POLL_SECONDS)
        settled_rss = _tree_rss_mb(_tree_pids(proc))
        if ready_ms is None:
            visible = [title for _, title, _, _ in _windows_for(_tree_pids(proc))]
            return {
                "ready_ms": None,
                "peak_rss_mb": round(peak_rss, 1),
                "settled_rss_mb": round(settled_rss, 1),
                "title": window_title,
                "size": window_size,
                "visible_titles": visible,
            }
        return {
            "ready_ms": round(ready_ms, 1),
            "peak_rss_mb": round(peak_rss, 1),
            "settled_rss_mb": round(settled_rss, 1),
            "title": window_title,
            "size": window_size,
        }
    finally:
        _kill_tree(proc)


def find_rival(explicit: str | None) -> Path:
    value = explicit or os.environ.get("RIVAL_EDITOR_EXE")
    if not value:
        raise SystemExit(
            "Pass --rival path/to/rival.exe or set RIVAL_EDITOR_EXE to the "
            "rival editor executable."
        )
    path = Path(value)
    if path.is_dir():
        executables = sorted(path.glob("*.exe"))
        if not executables:
            raise SystemExit(f"No executable found in rival folder: {value}")
        path = executables[0]
    if not path.is_file():
        raise SystemExit(f"Rival executable not found: {value}")
    return path.resolve()


def prepare_portable_rival(exe: Path, work_root: Path) -> tuple[Path, Path]:
    """Return an exe inside a writable folder with a Data directory."""
    if (exe.parent / "Data").is_dir():
        return exe, exe.parent / "Data"
    target = work_root / "rival-portable"
    if not target.exists():
        shutil.copytree(exe.parent, target)
    portable_exe = target / exe.name
    data_dir = target / "Data"
    data_dir.mkdir(exist_ok=True)
    return portable_exe, data_dir


def reset_profile_data(data_dir: Path) -> None:
    for _ in range(10):
        shutil.rmtree(data_dir, ignore_errors=True)
        try:
            data_dir.mkdir(parents=True)
            return
        except OSError:
            time.sleep(0.1)
    raise RuntimeError(f"Could not reset rival Data directory: {data_dir}")


def existing_rival_processes(executable_name: str) -> list[int]:
    pids = []
    for process in psutil.process_iter(["name"]):
        try:
            name = (process.info.get("name") or "").lower()
            if name == executable_name:
                pids.append(process.pid)
        except psutil.Error:
            pass
    return pids


def segmentillion_session_file() -> Path | None:
    """Return Segmentillion's Windows session file under Roaming AppData."""
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Segmentillion" / "Segmentillion" / "session.json"


def isolate_segmentillion_session() -> tuple[Path | None, object]:
    """Back up the session file and return a reset callable for each launch."""
    session_path = segmentillion_session_file()
    if session_path is None:
        return None, lambda: None
    backup = session_path.read_bytes() if session_path.exists() else None

    def reset() -> None:
        try:
            session_path.unlink()
        except FileNotFoundError:
            pass

    def restore() -> None:
        if backup is None:
            try:
                session_path.unlink()
            except FileNotFoundError:
                pass
            return
        session_path.parent.mkdir(parents=True, exist_ok=True)
        session_path.write_bytes(backup)

    atexit.register(restore)
    return session_path, reset


# --- scenarios -----------------------------------------------------------


def scenario_matrix(fixtures: dict[str, Path]) -> list[dict]:
    return [
        {
            "key": "blank",
            "label": "Cold start, blank window",
            "file": None,
            "rival": True,
        },
        {
            "key": "plain_50k",
            "label": "Open 50,000-paragraph plain text",
            "file": fixtures["plain"],
            "rival": True,
        },
        {
            "key": "rich_odt_30k",
            "label": "Open 30,000-paragraph rich ODT",
            "file": fixtures["rich_odt"],
            "rival": True,
        },
        {
            "key": "segdoc4_30k",
            "label": "Cold-open 30,000-paragraph SEGDOC4 container",
            "file": fixtures["segdoc4"],
            "rival": False,
        },
    ]


def make_env(profile_dir: Path) -> dict[str, str]:
    profile_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["APPDATA"] = str(profile_dir)
    env["LOCALAPPDATA"] = str(profile_dir)
    env.pop("QT_QPA_PLATFORM", None)
    return env


def resolve_python() -> Path:
    if PROJECT_PYTHON.is_file():
        return PROJECT_PYTHON
    return Path(sys.executable)


def summarize(values: list[float]) -> dict:
    return {
        "median": round(statistics.median(values), 1),
        "min": round(min(values), 1),
        "max": round(max(values), 1),
    }


def main() -> int:
    if os.name != "nt":
        raise SystemExit("rival_bench.py measures native Windows GUI launches")

    parser = argparse.ArgumentParser(
        description="Benchmark Segmentillion against an anonymous rival editor on Windows."
    )
    parser.add_argument(
        "--rival",
        default=None,
        help="Path to the rival editor executable or portable folder",
    )
    parser.add_argument("--runs", type=int, default=3, help="Runs per scenario")
    parser.add_argument(
        "--timeout",
        type=float,
        default=90.0,
        help="Seconds allowed for a document to finish loading",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="JSON result path (default: bench/baselines/rival_bench_<time>.json)",
    )
    args = parser.parse_args()
    if args.runs < 1:
        raise SystemExit("--runs must be at least 1")

    rival_source = find_rival(args.rival)
    rival_process_name = rival_source.name.lower()
    if existing_rival_processes(rival_process_name):
        raise SystemExit(
            "The rival editor is already running. Close it first: its "
            "single-instance mode would forward the benchmark file to the "
            "existing window."
        )

    python_exe = resolve_python()
    session_path, reset_segmentillion_session = isolate_segmentillion_session()
    print(f"Segmentillion Python: {python_exe}")
    print(f"Rival executable:     {rival_source}")
    print(f"Session reset:        {session_path}")

    with tempfile.TemporaryDirectory(prefix="segmentillion-rival-bench-") as tmp:
        work_root = Path(tmp)
        rival_exe, rival_data = prepare_portable_rival(rival_source, work_root)
        fixtures, fixture_metadata = build_fixtures(work_root / "fixtures")
        print(
            "Fixtures: "
            + ", ".join(
                f"{name}={path.stat().st_size / (1024 * 1024):.2f} MB"
                for name, path in fixtures.items()
            )
        )
        print(
            "Rich fixture: "
            f"{fixture_metadata['rich_words']:,} words, "
            f"{fixture_metadata['segdoc4_pages']:,} laid-out pages "
            f"across {fixture_metadata['segdoc4_segments']} SEGDOC4 segments; "
            "Rival default quota estimate "
            f"{fixture_metadata['rival_page_estimate']:,} pages"
        )
        matrix = scenario_matrix(fixtures)

        raw: dict[str, dict[str, list[dict]]] = {}
        for scenario in matrix:
            raw[scenario["key"]] = {
                "segmentillion": [],
                "rival": [],
            }

        for run_index in range(args.runs):
            print(f"\nRun {run_index + 1}/{args.runs}")
            for scenario in matrix:
                apps = ["rival", "segmentillion"]
                if not scenario["rival"]:
                    apps = ["segmentillion"]
                if run_index % 2 == 1:
                    apps.reverse()
                for app in apps:
                    profile = work_root / "profiles" / f"{app}-{run_index}"
                    env = make_env(profile)
                    if app == "rival":
                        reset_profile_data(rival_data)
                        command = [str(rival_exe)]
                        cwd = work_root
                        marker = Path(rival_exe).stem.lower()
                    else:
                        reset_segmentillion_session()
                        command = [
                            str(python_exe),
                            "-m",
                            "segmentillion.main",
                        ]
                        cwd = ROOT
                        marker = "segmentillion"
                    if scenario["file"] is not None:
                        command.append(str(scenario["file"]))
                        marker = scenario["file"].name.lower()
                    result = measure_launch(
                        command,
                        cwd,
                        env,
                        marker,
                        timeout=args.timeout,
                    )
                    result["run"] = run_index + 1
                    raw[scenario["key"]][app].append(result)
                    ready = result["ready_ms"]
                    status = f"{ready:.1f} ms" if ready is not None else "TIMEOUT"
                    print(
                        f"  {scenario['key']:14s} {app:14s} {status:>10s} "
                        f"peak={result['peak_rss_mb']:6.1f} MB "
                        f"settled={result['settled_rss_mb']:6.1f} MB"
                    )

        summary = {}
        for scenario in matrix:
            summary[scenario["key"]] = {}
            for app in ("rival", "segmentillion"):
                runs = raw[scenario["key"]][app]
                if not runs:
                    summary[scenario["key"]][app] = None
                    continue
                ready = [run["ready_ms"] for run in runs if run["ready_ms"] is not None]
                summary[scenario["key"]][app] = {
                    "ready_ms": summarize(ready) if ready else None,
                    "peak_rss_mb": summarize(
                        [run["peak_rss_mb"] for run in runs]
                    ),
                    "settled_rss_mb": summarize(
                        [run["settled_rss_mb"] for run in runs]
                    ),
                    "timeouts": len(runs) - len(ready),
                    "titles": sorted({run["title"] for run in runs if run["title"]}),
                }

        timestamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        output_path = (
            Path(args.output)
            if args.output
            else DEFAULT_OUTPUT_DIR / f"rival_bench_{timestamp}.json"
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        report = {
            "timestamp": timestamp,
            "platform": platform.platform(),
            "python": sys.version,
            "segmentillion_python": str(python_exe),
            "rival_source": str(rival_source),
            "rival_portable": str(rival_exe),
            "runs": args.runs,
            "timeout_seconds": args.timeout,
            "fixtures": {
                name: {
                    "path": path.name,
                    "bytes": path.stat().st_size,
                }
                for name, path in fixtures.items()
            },
            "fixture_metadata": fixture_metadata,
            "scenarios": {
                scenario["key"]: scenario["label"] for scenario in matrix
            },
            "summary": summary,
            "raw": raw,
        }
        output_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"\nSaved: {output_path}")

        print("\nMedian results")
        print(
            f"{'Scenario':34s} {'Rival':>24s} {'Segmentillion':>24s}"
        )
        for scenario in matrix:
            cells = []
            for app in ("rival", "segmentillion"):
                entry = summary[scenario["key"]][app]
                if entry is None:
                    cells.append("not supported")
                elif entry["ready_ms"] is None:
                    cells.append("timeout")
                else:
                    cells.append(
                        f"{entry['ready_ms']['median']:.0f} ms / "
                        f"{entry['settled_rss_mb']['median']:.0f} MB"
                    )
            print(
                f"{scenario['label']:34s} {cells[0]:>24s} {cells[1]:>24s}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
