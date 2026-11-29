"""Repository skeleton contract: license, attribution, packaging, portability."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_repo_has_license_and_notice():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_text.splitlines()[0] == "MIT License"
    assert "Copyright (c) 2026 DimAss" in license_text
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert "dimassaa/texas-holdem-battle" in notice
    assert "67c94d9563169426a4d86cdfc9e1ce5fca4297de" in notice
    assert "ships no LICENSE file" in notice


def test_skeleton_files_exist():
    for name in (
        "README.md",
        "ARTICLE.md",
        "LICENSE",
        "NOTICE",
        "CITATION.cff",
        "pyproject.toml",
        "Makefile",
        ".gitignore",
        ".github/workflows/ci.yml",
        "IMPROVEMENTS.md",
        "src/pokervoi/__init__.py",
    ):
        assert (ROOT / name).is_file(), f"missing {name}"


def test_makefile_has_required_targets():
    text = (ROOT / "Makefile").read_text(encoding="utf-8")
    for target in ("setup:", "test:", "smoke:", "full:", "verify:", "report:"):
        assert target in text, f"missing make target {target}"


def test_no_absolute_home_paths_in_committed_text():
    offenders = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts or ".venv" in path.parts:
            continue
        if path.suffix not in {".md", ".py", ".toml", ".yml", ".yaml", ".cff", ".txt", ""}:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        # Built at run time so this file cannot match its own needles.
        for needle in ("/" + "home" + "/", "C:" + "\\Users\\", "/" + "Users" + "/"):
            if needle in text:
                offenders.append(f"{path.relative_to(ROOT)}: {needle}")
    assert not offenders, offenders
