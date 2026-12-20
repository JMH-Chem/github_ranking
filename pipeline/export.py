"""Export data/ as a small, versioned JSON API for client-side pages.

    python -m pipeline.export --out site/public/api

Writes

    index.json            weeks, rising weeks, categories, latest week
    latest.json           the latest week's ranking and rising picks together
    weeks/<week>.json     one week's ranking, each entry with its repo info
    rising/<week>.json    one week's rising picks, each with its repo info
    repos.json            every repo that was ranked or recommended (search index)

The shapes are pinned by SCHEMAS below (JSON Schema) and documented in
docs/DATA_FORMAT.md. Bump SCHEMA_VERSION when a change would break readers.
Standard library only, so the site build can run it without extra installs.
"""

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import config, store

SCHEMA_VERSION = 1

KO_KEYS = ("one_liner", "summary", "features", "use_cases", "category", "generated_at")


def ko_of(doc: dict) -> dict | None:
    ko = doc.get("ko")
    return {k: ko[k] for k in KO_KEYS if k in ko} if ko else None


def repo_fields(name: str, repos: dict) -> dict:
    doc = repos.get(name, {})
    return {
        "url": doc.get("url") or f"https://github.com/{name}",
        "description": doc.get("description"),
        "ko": ko_of(doc),
    }


def build(out: Path) -> dict:
    repos = {}
    for path in sorted((config.DATA_DIR / "repos").glob("*.json")):
        doc = store.read_json(path)
        repos[doc["repo"]] = doc
    weeks = [store.load_week(w) for w in store.list_weeks()]
    risings = [store.read_json(store.rising_path(w)) for w in store.list_rising()]
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    if out.exists():
        shutil.rmtree(out)
    week_docs, rising_docs = {}, {}

    for w in weeks:
        doc = {
            "schema": SCHEMA_VERSION,
            "week": w["week"], "start": w["start"], "end": w["end"],
            "captured_at": w.get("captured_at"), "source": w.get("source"),
            "entries": [
                {**{k: e.get(k) for k in ("rank", "repo", "language", "stars_week", "stars_total",
                                          "forks", "prev_rank", "is_new", "weeks_on_chart", "streak")},
                 "language": e.get("language") or repos.get(e["repo"], {}).get("language"),
                 **repo_fields(e["repo"], repos)}
                for e in w["entries"]
            ],
        }
        week_docs[w["week"]] = doc
        store.write_json(out / "weeks" / f"{w['week']}.json", doc)

    for r in risings:
        doc = {
            "schema": SCHEMA_VERSION,
            "week": r["week"], "generated_at": r.get("generated_at"),
            "categories": [
                {"key": c["key"], "name": c["name"], "repos": [
                    {**{k: p.get(k) for k in ("repo", "reason", "stars", "stars_week",
                                              "stars_week_estimated", "age_days")},
                     "language": repos.get(p["repo"], {}).get("language"),
                     **repo_fields(p["repo"], repos)}
                    for p in c["repos"]]}
                for c in r["categories"]
            ],
        }
        rising_docs[r["week"]] = doc
        store.write_json(out / "rising" / f"{r['week']}.json", doc)

    # Search index: every repo that was shown somewhere.
    shown: dict[str, dict] = {}
    for w in weeks:
        for e in w["entries"]:
            shown.setdefault(e["repo"], {"weeks": [], "rising_weeks": []})["weeks"].append(
                {"week": w["week"], "rank": e["rank"]})
    for r in risings:
        for c in r["categories"]:
            for p in c["repos"]:
                shown.setdefault(p["repo"], {"weeks": [], "rising_weeks": []})["rising_weeks"].append(r["week"])
    index_rows = []
    for name in sorted(shown, key=str.lower):
        doc = repos.get(name, {})
        ko = doc.get("ko") or {}
        index_rows.append({
            "repo": name,
            "url": doc.get("url") or f"https://github.com/{name}",
            "language": doc.get("language"),
            "stars": doc.get("stars"),
            "category": ko.get("category"),
            "one_liner": ko.get("one_liner"),
            "description": doc.get("description"),
            "weeks": shown[name]["weeks"],
            "rising_weeks": shown[name]["rising_weeks"],
        })
    store.write_json(out / "repos.json", {"schema": SCHEMA_VERSION, "generated_at": now,
                                          "repos": index_rows})

    latest = weeks[-1]["week"] if weeks else None
    index = {
        "schema": SCHEMA_VERSION,
        "generated_at": now,
        "latest_week": latest,
        "categories": [{k: c[k] for k in ("key", "name", "hint")} for c in config.CATEGORIES],
        "weeks": [
            {"week": w["week"], "start": w["start"], "end": w["end"],
             "captured_at": w.get("captured_at"), "count": len(w["entries"]),
             "new_count": sum(1 for e in w["entries"] if e.get("is_new")),
             "top": [e["repo"] for e in w["entries"][:3]]}
            for w in reversed(weeks)
        ],
        "rising_weeks": [r["week"] for r in reversed(risings)],
        "repo_count": len(index_rows),
    }
    store.write_json(out / "index.json", index)
    store.write_json(out / "latest.json", {
        "schema": SCHEMA_VERSION, "generated_at": now, "week": latest,
        "ranking": week_docs.get(latest), "rising": rising_docs.get(latest),
    })
    return index


# --- format ----------------------------------------------------------------

_KO = {
    "type": ["object", "null"],
    "required": ["one_liner", "summary", "features", "use_cases", "category"],
    "properties": {
        "one_liner": {"type": "string"}, "summary": {"type": "string"},
        "features": {"type": "array", "items": {"type": "string"}},
        "use_cases": {"type": "string"}, "category": {"type": "string"},
        "generated_at": {"type": "string"},
    },
}
_REPO_FIELDS = {
    "repo": {"type": "string", "pattern": "^[^/]+/[^/]+$"},
    "url": {"type": "string"},
    "language": {"type": ["string", "null"]},
    "description": {"type": ["string", "null"]},
    "ko": _KO,
}
_INT_OR_NULL = {"type": ["integer", "null"]}
_WEEK = {"type": "string", "pattern": r"^\d{4}-W\d{2}$"}

WEEK_SCHEMA = {
    "type": "object",
    "required": ["schema", "week", "start", "end", "entries"],
    "properties": {
        "schema": {"const": SCHEMA_VERSION}, "week": _WEEK,
        "start": {"type": "string"}, "end": {"type": "string"},
        "entries": {"type": "array", "items": {
            "type": "object",
            "required": ["rank", "repo", "url", "stars_week", "stars_total", "is_new", "ko"],
            "properties": {**_REPO_FIELDS, "rank": {"type": "integer"},
                           "stars_week": _INT_OR_NULL, "stars_total": _INT_OR_NULL,
                           "forks": _INT_OR_NULL, "prev_rank": _INT_OR_NULL,
                           "is_new": {"type": "boolean"}, "weeks_on_chart": {"type": "integer"},
                           "streak": {"type": "integer"}},
        }},
    },
}
RISING_SCHEMA = {
    "type": "object",
    "required": ["schema", "week", "categories"],
    "properties": {
        "schema": {"const": SCHEMA_VERSION}, "week": _WEEK,
        "categories": {"type": "array", "items": {
            "type": "object", "required": ["key", "name", "repos"],
            "properties": {"key": {"type": "string"}, "name": {"type": "string"},
                           "repos": {"type": "array", "items": {
                               "type": "object", "required": ["repo", "url", "reason", "ko"],
                               "properties": {**_REPO_FIELDS, "reason": {"type": "string"},
                                              "stars": _INT_OR_NULL, "stars_week": _INT_OR_NULL,
                                              "stars_week_estimated": {"type": "boolean"},
                                              "age_days": _INT_OR_NULL}}}},
        }},
    },
}
INDEX_SCHEMA = {
    "type": "object",
    "required": ["schema", "generated_at", "latest_week", "categories", "weeks", "rising_weeks"],
    "properties": {
        "schema": {"const": SCHEMA_VERSION},
        "latest_week": {"anyOf": [_WEEK, {"type": "null"}]},
        "categories": {"type": "array", "items": {"type": "object", "required": ["key", "name"]}},
        "weeks": {"type": "array", "items": {
            "type": "object", "required": ["week", "start", "end", "count", "top"],
            "properties": {"week": _WEEK, "count": {"type": "integer"},
                           "top": {"type": "array", "items": {"type": "string"}}}}},
        "rising_weeks": {"type": "array", "items": _WEEK},
    },
}
REPOS_SCHEMA = {
    "type": "object",
    "required": ["schema", "repos"],
    "properties": {
        "schema": {"const": SCHEMA_VERSION},
        "repos": {"type": "array", "items": {
            "type": "object", "required": ["repo", "url", "weeks", "rising_weeks"],
            "properties": {"repo": _REPO_FIELDS["repo"], "category": {"type": ["string", "null"]},
                           "one_liner": {"type": ["string", "null"]},
                           "weeks": {"type": "array", "items": {
                               "type": "object", "required": ["week", "rank"]}},
                           "rising_weeks": {"type": "array", "items": _WEEK}}}},
    },
}
LATEST_SCHEMA = {
    "type": "object",
    "required": ["schema", "week", "ranking", "rising"],
    "properties": {"schema": {"const": SCHEMA_VERSION},
                   "ranking": {"anyOf": [WEEK_SCHEMA, {"type": "null"}]},
                   "rising": {"anyOf": [RISING_SCHEMA, {"type": "null"}]}},
}

SCHEMAS = {
    "index.json": INDEX_SCHEMA,
    "latest.json": LATEST_SCHEMA,
    "repos.json": REPOS_SCHEMA,
    "weeks/*.json": WEEK_SCHEMA,
    "rising/*.json": RISING_SCHEMA,
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    index = build(args.out)
    print(f"exported {len(index['weeks'])} weeks, {len(index['rising_weeks'])} rising weeks, "
          f"{index['repo_count']} repos to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
