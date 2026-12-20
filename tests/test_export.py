import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from pipeline import config, export, store

REAL_DATA = Path(__file__).resolve().parent.parent / "data"


def validate_tree(out: Path) -> int:
    """Validate every exported file against export.SCHEMAS; return the file count."""
    checked = 0
    for pattern, schema in export.SCHEMAS.items():
        validator = Draft202012Validator(schema)
        for path in sorted(out.glob(pattern)):
            errors = [f"{path.name}: {e.message}" for e in validator.iter_errors(
                json.loads(path.read_text(encoding="utf-8")))]
            assert not errors, errors[:5]
            checked += 1
    return checked


def seed(data_dir):
    store.save_repo({"repo": "a/one", "url": "https://github.com/a/one", "language": "Go",
                     "stars": 900, "description": "first",
                     "ko": {"one_liner": "첫째", "summary": "요약", "features": ["f"], "use_cases": "u",
                            "category": "devtools", "generated_at": "2026-12-20",
                            "readme_sha": "abc", "readme_truncated": False}})
    store.save_repo({"repo": "b/two", "description": "second", "language": "Rust", "stars": 50})
    store.save_repo({"repo": "c/never-shown", "description": "shortlisted only"})
    store.save_week({"week": "2026-W50", "start": "2026-12-07", "end": "2026-12-13",
                     "captured_at": "x", "source": "s", "entries": [
                         {"rank": 1, "repo": "b/two", "stars_week": 10, "stars_total": 50, "forks": 1,
                          "language": None, "prev_rank": None, "is_new": False,
                          "weeks_on_chart": 1, "streak": 1}]})
    store.save_week({"week": "2026-W51", "start": "2026-12-14", "end": "2026-12-20",
                     "captured_at": "y", "source": "s", "entries": [
                         {"rank": 1, "repo": "a/one", "stars_week": 300, "stars_total": 900, "forks": 9,
                          "language": "Go", "prev_rank": None, "is_new": True,
                          "weeks_on_chart": 1, "streak": 1},
                         {"rank": 2, "repo": "b/two", "stars_week": 20, "stars_total": 60, "forks": 1,
                          "language": "Rust", "prev_rank": 1, "is_new": False,
                          "weeks_on_chart": 2, "streak": 2}]})
    store.write_json(store.rising_path("2026-W51"), {"week": "2026-W51", "generated_at": "z", "categories": [
        {"key": "devtools", "name": "개발 도구", "repos": [
            {"repo": "a/one", "score": 1.0, "stars_week": 300, "stars_week_estimated": False,
             "stars": 900, "age_days": 10, "reason": "이번 주 ★ +300"}]}]})


def test_export_shapes_and_content(data_dir, tmp_path):
    seed(data_dir)
    out = tmp_path / "api"
    index = export.build(out)

    assert validate_tree(out) == 6  # index, latest, repos, 2 weeks, 1 rising
    assert index["latest_week"] == "2026-W51"
    assert [w["week"] for w in index["weeks"]] == ["2026-W51", "2026-W50"]  # newest first
    assert index["weeks"][0]["top"] == ["a/one", "b/two"]
    assert index["weeks"][0]["new_count"] == 1

    week = json.loads((out / "weeks/2026-W51.json").read_text(encoding="utf-8"))
    first = week["entries"][0]
    assert first["ko"]["one_liner"] == "첫째"
    assert "readme_sha" not in first["ko"]          # internal fields stay internal
    assert week["entries"][1]["ko"] is None
    old = json.loads((out / "weeks/2026-W50.json").read_text(encoding="utf-8"))
    assert old["entries"][0]["language"] == "Rust"  # filled from the repo doc

    repos = json.loads((out / "repos.json").read_text(encoding="utf-8"))["repos"]
    assert [r["repo"] for r in repos] == ["a/one", "b/two"]  # never-shown repos left out
    assert repos[1]["weeks"] == [{"week": "2026-W50", "rank": 1}, {"week": "2026-W51", "rank": 2}]
    assert repos[0]["rising_weeks"] == ["2026-W51"]

    latest = json.loads((out / "latest.json").read_text(encoding="utf-8"))
    assert latest["ranking"]["week"] == latest["rising"]["week"] == "2026-W51"


def test_export_empty_data(data_dir, tmp_path):
    index = export.build(tmp_path / "api")
    assert index["latest_week"] is None
    assert validate_tree(tmp_path / "api") == 3


@pytest.mark.skipif(not (REAL_DATA / "weeks").exists(), reason="no collected data")
def test_real_data_exports_cleanly(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", REAL_DATA)
    out = tmp_path / "api"
    index = export.build(out)
    assert validate_tree(out) == 3 + len(index["weeks"]) + len(index["rising_weeks"])
