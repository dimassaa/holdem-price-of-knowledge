"""Documentation contract: no placeholders, figures exist, numbers trace.

The traceability authority is the table in docs/results.md; this test guards
the two failure modes a reader would never forgive: a leftover placeholder and
a figure path that points at a file the repository does not contain. The
number check is deliberately numeric rather than string-based, because the
documents round to three decimals while the summaries carry ten significant
digits.
"""

import bisect
import csv
import gzip
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SUMMARIES = ROOT / "artifacts" / "summaries"
DOCS = ("README.md", "ARTICLE.md", "docs/results.md")

PLACEHOLDERS = ("{{", "Phase A skeleton", "Placeholder", "placeholder", "TODO", "TBD")
FIGURE_RE = re.compile(r"(?:artifacts/)?figures/(fig\d{2}_[a-z0-9_]+\.png)")
NUMBER_RE = re.compile(r"([+-]?\d[\d,]*(?:\.\d+)?)\s*bb\b")


RAW = {"deals.csv", "decisions.csv", "deals.csv.gz", "decisions.csv.gz"}

# A committed artifact must not name a machine's home directory. The pattern
# covers the POSIX home roots and the Windows drive-users form; the raw deal
# tables are skipped by size below because no path belongs there.
HOME_PATH_RE = re.compile(
    r"(?:^|[\s\"'=(:,])(?:/(?:home|Users)/|[A-Za-z]:\\Users\\)"
)
ARTIFACT_TEXT_SUFFIXES = {".json", ".csv", ".html", ".md", ".txt", ".yaml", ".yml"}
MAX_SCAN_BYTES = 2_000_000
MANIFESTS = ("artifacts/manifest.json",)


def _summary_numbers():
    """Numeric cells in the derived summaries plus the manifest.

    The raw deal and decision tables are skipped: they are large, and no
    document value should need them when the derived summary already carries
    the headline. The result is sorted so the rounding check can bisect.
    """
    values = []
    for path in SUMMARIES.glob("*.csv"):
        if path.name in RAW:
            continue
        with open(path, encoding="utf-8", newline="") as handle:
            for row in csv.reader(handle):
                for cell in row:
                    try:
                        values.append(float(cell))
                    except ValueError:
                        # Some summary fields embed numbers in a detail string
                        # (for example R6's "with=-0.122222 without=...").
                        values.extend(float(token) for token in
                                      re.findall(r"[-+]?\d+(?:\.\d+)?", cell))
    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            values.append(float(node))
    walk(json.loads((ROOT / "artifacts" / "manifest.json").read_text(encoding="utf-8")))
    return sorted(values)


def test_documents_have_no_placeholders():
    for name in DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for marker in PLACEHOLDERS:
            assert marker not in text, f"{name} still contains {marker!r}"


def test_referenced_figures_exist():
    referenced = set()
    for name in DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for match in FIGURE_RE.finditer(text):
            figure = match.group(1)
            referenced.add(figure)
            assert (ROOT / "artifacts" / "figures" / figure).is_file(), (
                f"{name} references missing artifacts/figures/{figure}"
            )
    assert len(referenced) == 7, sorted(referenced)
    article = (ROOT / "ARTICLE.md").read_text(encoding="utf-8")
    for index in range(1, 6):
        assert f"fig0{index}_" in article, f"ARTICLE.md does not show figure {index}"


def test_every_headline_number_in_docs_traces_to_summary():
    """A bb figure in README/ARTICLE must be a rounded committed value.

    Catches: a headline typed by hand, a stale number after a rerun, or a
    summary column that no longer produces the value the article quotes.
    """
    corpus = _summary_numbers()
    for name in ("README.md", "ARTICLE.md"):
        text = (ROOT / name).read_text(encoding="utf-8").replace("\u2212", "-")
        for match in NUMBER_RE.finditer(text):
            raw = match.group(1).replace(",", "")
            value = float(raw)
            decimals = len(raw.split(".")[1]) if "." in raw else 0
            half = 0.5 * 10 ** (-decimals)
            lo = bisect.bisect_left(corpus, value - half)
            hi = bisect.bisect_right(corpus, value + half)
            assert any(round(corpus[i], decimals) == value for i in range(lo, hi)), (
                f"{name}: {match.group(0)!r} is not a rounding of any committed summary value"
            )


def test_references_have_doi_and_date():
    text = (ROOT / "docs" / "references.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| ") and "2026-11-29" in line]
    assert len(rows) >= 9
    for row in rows:
        assert ("DOI " in row or "arXiv:" in row or "https://" in row), row


def test_preregistration_is_frozen_before_campaign():
    text = (ROOT / "docs" / "preregistration.md").read_text(encoding="utf-8")
    for needle in ("frozen before the final campaign", "20261129", "H1a_s", "H4", "TOST",
                   "0.06", "2,700", "0.0925", "0.98159", "No interim look"):
        assert needle in text, needle


def test_article_word_count():
    """Gate: the mini-paper is 2,500-3,500 words, placeholders gone.

    Unmarked so CI enforces the cap; the committed article keeps ~25 words of
    headroom.
    """
    text = (ROOT / "ARTICLE.md").read_text(encoding="utf-8")
    assert "{{" not in text, "article is still a Phase A skeleton"
    words = len(re.findall(r"\b[\w'’-]+\b", text))
    assert 2500 <= words <= 3500, words


def test_ci_runs_tests_and_a_small_verification_only():
    text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "make full" not in text
    assert "pytest" in text
    assert "pokervoi.verify" in text
    assert "--blocks 5" in text


def test_docs_set_is_present():
    for name in ("method.md", "references.md", "results.md", "preregistration.md"):
        assert (ROOT / "docs" / name).is_file(), name
    method = (ROOT / "docs" / "method.md").read_text(encoding="utf-8")
    assert "Cost if wrong" in method
    improvements = (ROOT / "IMPROVEMENTS.md").read_text(encoding="utf-8")
    assert "not_run" in improvements or "deferred" in improvements


def test_committed_artifacts_have_no_absolute_home_paths():
    """Committed manifests and artifacts must not embed a home directory.

    A machine-specific prefix makes the manifest differ across checkouts even
    when every result does not. The scan deliberately covers the generated
    reports too, and skips only files too large to be text metadata.
    """
    offenders = []
    for root in (ROOT / "artifacts", ROOT / "reports"):
        for path in sorted(root.rglob("*")):
            if (not path.is_file()
                    or path.suffix.lower() not in ARTIFACT_TEXT_SUFFIXES
                    or path.stat().st_size > MAX_SCAN_BYTES):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            match = HOME_PATH_RE.search(text)
            if match:
                offenders.append(f"{path.relative_to(ROOT)}: {match.group(0)!r}")
    assert not offenders, "absolute home paths in committed artifacts:\n" + "\n".join(offenders)


def test_manifest_commands_are_repository_relative():
    for rel in MANIFESTS:
        payload = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        assert payload["commands"], rel
        for command in payload["commands"]:
            for token in command.split():
                assert not token.startswith("/"), f"{rel}: absolute path token {token!r}"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def test_manifest_pins_decompressed_summary_checksums():
    """The compressed tables must be traceable through their decompressed hash.

    Catches: a missing checksum after compression, a stale plain table left
    beside the compressed one, and a manifest that pins the gzip container
    instead of the payload a reader sees.
    """
    manifest = json.loads((ROOT / "artifacts" / "manifest.json").read_text(encoding="utf-8"))
    entries = manifest.get("summary_sha256", {})
    assert set(entries) == {"deals.csv.gz", "decisions.csv.gz"}
    for name, meta in entries.items():
        path = SUMMARIES / name
        assert path.is_file(), name
        assert not (SUMMARIES / name[:-3]).exists(), f"stale plain {name[:-3]}"
        payload = gzip.decompress(path.read_bytes())
        assert hashlib.sha256(payload).hexdigest() == meta["sha256"]
        assert len(payload) == meta["uncompressed_bytes"]


def test_manifest_prereg_records_commit_and_blob():
    """`prereg_commit` must be the frozen file's commit, not its blob."""
    if shutil.which("git") is None:
        pytest.skip("git is not available")
    manifest = json.loads((ROOT / "artifacts" / "manifest.json").read_text(encoding="utf-8"))
    commit = manifest["prereg_commit"]
    assert _git("rev-parse", "--verify", f"{commit}^{{commit}}") == commit
    assert _git("log", "-1", "--format=%H", "--", "docs/preregistration.md") == commit
    assert _git("rev-parse", "HEAD:docs/preregistration.md") == manifest["prereg_blob"]
