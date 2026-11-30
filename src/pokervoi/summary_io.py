"""Read and write committed summaries in plain CSV or deterministic gzip.

The two per-deal tables are large enough that a plain checkout is expensive, so
``deals.csv`` and ``decisions.csv`` are committed as ``.csv.gz``. Every reader
resolves the compressed sibling automatically so a local uncompressed run still
works, and the writer pins the gzip header (mtime = 0, no stored filename) and
the compression level so re-running a campaign on the same rows reproduces the
exact bytes.
"""

from pathlib import Path
import csv
import gzip
import hashlib

COMPRESS_LEVEL = 9

# Fixed header fields keep the compressed bytes independent of wall-clock time
# and of the file's path; the level is fixed so a rerun cannot change the blob.
GZIP_KWARGS = {"compresslevel": COMPRESS_LEVEL, "mtime": 0}


def resolve(path: Path) -> Path:
    """Return the readable form of ``path``, preferring the gzip sibling.

    ``deals.csv`` resolves to ``deals.csv.gz`` when both exist: after a
    migration a stale plain table must never shadow the committed one.
    """
    path = Path(path)
    if path.suffix == ".gz":
        return path
    compressed = path.with_name(path.name + ".gz")
    if compressed.is_file():
        return compressed
    return path


def open_summary(path: Path):
    """Open a summary CSV as UTF-8 text, transparently decompressing ``.gz``."""
    path = resolve(path)
    if path.suffix == ".gz":
        return gzip.open(path, "rt", encoding="utf-8", newline="")
    return open(path, "r", encoding="utf-8", newline="")


def read_csv_rows(path: Path) -> list[dict]:
    """Read a summary CSV (plain or gzip) into dictionaries."""
    path = resolve(path)
    if not path.is_file():
        return []
    with open_summary(path) as handle:
        return list(csv.DictReader(handle))


def write_gzip_bytes(path: Path, data: bytes) -> None:
    """Write deterministic gzip bytes; identical input always yields one blob."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(data, **GZIP_KWARGS))


def decompressed_bytes(path: Path) -> bytes:
    """Return the payload a reader sees, decompressing ``.gz`` when present."""
    path = Path(path)
    raw = path.read_bytes()
    if path.suffix == ".gz":
        return gzip.decompress(raw)
    return raw


def decompressed_sha256(path: Path) -> str:
    """SHA-256 of the decompressed payload, used in the manifest."""
    return hashlib.sha256(decompressed_bytes(path)).hexdigest()
