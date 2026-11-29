"""Documentation contract: references shape, frozen prereg, no invented numbers."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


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


def test_every_headline_number_in_docs_traces_to_summary():
    """A number with a bb unit in README/ARTICLE must already exist in summaries.

    Phase A ships skeletons, so any bb figure is a violation: the documents must
    contain {{PLACEHOLDER}} markers, not invented results. Phase C substitutes
    the numbers from artifacts/summaries and removes the placeholders; this test
    then checks each substituted value against the committed CSVs.
    """
    summary_dir = ROOT / "artifacts" / "summaries"
    corpus = ""
    for path in summary_dir.glob("*.csv"):
        corpus += path.read_text(encoding="utf-8")
    for name in ("README.md", "ARTICLE.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for match in re.finditer(r"([+-]?\d+\.\d+)\s*bb", text):
            number = match.group(1)
            assert number in corpus, f"{name}: {number} bb is not in any committed summary"
        if "{{" in text:
            assert "Phase A skeleton" in text or "Phase C" in text


@pytest.mark.slow
def test_article_word_count():
    """Phase C gate: the mini-paper is 2,500-3,500 words, placeholders gone."""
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
