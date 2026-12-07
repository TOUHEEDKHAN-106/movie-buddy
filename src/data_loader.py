"""Phase 1: Load and clean all sheets from movie_buddy_starter_3000.xlsx."""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Any

import openpyxl

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_XLSX_PATH = ROOT_DIR / "data" / "movie_buddy_starter_3000.xlsx"
DEFAULT_PROCESSED_DIR = ROOT_DIR / "data" / "processed"

INT_COLS = {"release_year", "seasons", "episodes", "vote_count"}
FLOAT_COLS = {"runtime_min", "binge_hours", "rating", "popularity"}
BOOL_COLS = {"free_to_watch", "has_plot"}
MULTI_VALUE_COLS = {"genres", "keywords", "mood", "themes", "watch_with", "content_notes"}


def _clean_str(value: Any) -> str | None:
    """Strip whitespace and normalize blank values to None."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    return text if text else None


def _to_bool(value: Any) -> bool:
    """Cast 0/1/string/bool spreadsheet flags into strict Python bool."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(int(value))
    text = str(value).strip().lower()
    return text in {"1", "true", "yes"}


def _to_int(value: Any) -> int | None:
    """Cast numeric spreadsheet cells (e.g. 2008.0) to int, or None if empty."""
    if value is None or str(value).strip() == "":
        return None
    return int(round(float(value)))


def _to_float(value: Any) -> float | None:
    """Cast numeric spreadsheet cells to float, or None if empty."""
    if value is None or str(value).strip() == "":
        return None
    return float(value)


def normalize_certification(value: Any) -> str:
    """Normalize India certification; empty becomes 'Unknown' (never safe/unsafe)."""
    text = _clean_str(value)
    if text is None:
        return "Unknown"
    if text == "U/A":
        return "UA"
    return text


def _split_csv(value: str | None) -> list[str]:
    """Split comma-separated metadata strings into clean non-empty items."""
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def _read_sheet_rows(ws: openpyxl.worksheet.worksheet.Worksheet) -> list[dict[str, Any]]:
    """Read a worksheet into a list of dicts, skipping trailing/completely empty rows."""
    row_iter = ws.iter_rows(values_only=True)
    header_raw = next(row_iter, None)
    if header_raw is None:
        return []

    headers = [str(col).strip() if col is not None else "" for col in header_raw]
    active_width = max((i for i, h in enumerate(headers) if h), default=-1) + 1
    headers = headers[:active_width]

    records: list[dict[str, Any]] = []
    for row in row_iter:
        sliced = row[:active_width]
        if not any(cell is not None and str(cell).strip() != "" for cell in sliced):
            continue
        record = {
            headers[i]: (sliced[i] if i < len(sliced) else None)
            for i in range(active_width)
            if headers[i]
        }
        records.append(record)
    return records


def clean_title_row(raw: dict[str, Any]) -> dict[str, Any]:
    """Clean one row from the Titles sheet according to the Data dictionary."""
    cleaned: dict[str, Any] = {}
    for key, val in raw.items():
        if key in BOOL_COLS:
            cleaned[key] = _to_bool(val)
        elif key in INT_COLS:
            cleaned[key] = _to_int(val)
        elif key in FLOAT_COLS:
            cleaned[key] = _to_float(val)
        elif key == "certification_in":
            cleaned[key] = normalize_certification(val)
        else:
            cleaned[key] = _clean_str(val)

    for col in MULTI_VALUE_COLS:
        cleaned[f"{col}_list"] = _split_csv(cleaned.get(col))

    return cleaned


def clean_watch_row(raw: dict[str, Any]) -> dict[str, Any]:
    """Clean one row from the Where to watch sheet."""
    return {
        "title_id": _clean_str(raw.get("title_id")),
        "title": _clean_str(raw.get("title")),
        "platform": _clean_str(raw.get("platform")),
        "platform_group": _clean_str(raw.get("platform_group")) or _clean_str(raw.get("platform")),
        "access_type": _clean_str(raw.get("access_type")),
        "region": (_clean_str(raw.get("region")) or "IN").upper(),
        "as_of": _clean_str(raw.get("as_of")),
    }


def clean_simple_table(rows: list[dict[str, Any]]) -> list[dict[str, str | None]]:
    """Strip whitespace across reference sheets (Data dictionary, Sources and credits)."""
    return [{k: _clean_str(v) for k, v in row.items()} for row in rows]


def load_and_clean_workbook(
    xlsx_path: Path = DEFAULT_XLSX_PATH,
    output_dir: Path = DEFAULT_PROCESSED_DIR,
) -> dict[str, Any]:
    """Load all 4 sheets, clean per Data dictionary, join on title_id, and save JSON outputs."""
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        raw_titles = _read_sheet_rows(wb["Titles"])
        raw_watch = _read_sheet_rows(wb["Where to watch"])
        raw_dict = _read_sheet_rows(wb["Data dictionary"])
        raw_credits = _read_sheet_rows(wb["Sources and credits"])
    finally:
        wb.close()

    titles_clean = [clean_title_row(r) for r in raw_titles]
    watch_clean = [clean_watch_row(r) for r in raw_watch]
    data_dictionary = clean_simple_table(raw_dict)
    sources_and_credits = clean_simple_table(raw_credits)

    watch_by_title: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in watch_clean:
        tid = row["title_id"]
        if tid:
            watch_by_title[tid].append(
                {
                    "platform": row["platform"],
                    "platform_group": row["platform_group"],
                    "access_type": row["access_type"],
                    "region": row["region"],
                    "as_of": row["as_of"],
                }
            )

    catalog: dict[str, dict[str, Any]] = {}
    for title_rec in titles_clean:
        tid = title_rec["title_id"]
        options = watch_by_title.get(tid, [])
        platform_groups = sorted(
            {opt["platform_group"] for opt in options if opt.get("platform_group")}
        )
        access_types = sorted(
            {opt["access_type"] for opt in options if opt.get("access_type")}
        )
        merged = dict(title_rec)
        merged["watch_options"] = options
        merged["platform_groups"] = platform_groups
        merged["access_types"] = access_types
        catalog[tid] = merged

    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = {
        "titles_clean.json": titles_clean,
        "where_to_watch_clean.json": watch_clean,
        "data_dictionary.json": data_dictionary,
        "sources_and_credits.json": sources_and_credits,
        "catalog.json": catalog,
    }
    for filename, payload in outputs.items():
        (output_dir / filename).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "counts": {
            "Titles": len(titles_clean),
            "Where to watch": len(watch_clean),
            "Data dictionary": len(data_dictionary),
            "Sources and credits": len(sources_and_credits),
            "Catalog (joined)": len(catalog),
        },
        "titles_clean": titles_clean,
        "where_to_watch_clean": watch_clean,
        "data_dictionary": data_dictionary,
        "sources_and_credits": sources_and_credits,
        "catalog": catalog,
    }


if __name__ == "__main__":
    result = load_and_clean_workbook()
    print("Row counts:", json.dumps(result["counts"], indent=2))
