#!/usr/bin/env python3
"""Write latest.json for the Data 4 The People tracker card (D4-346).

Reads tracker.json (next to the repo root) and the CSV it names, and writes latest.json in the repo
root. GitHub Pages then serves it, and the website's tracker card reads it.

  headline value = the newest row where every `complete_columns` column has a number
  change        = that value minus the same column in the row before it
  release_date, next_release = null (nothing here knows the release schedule; never guessed)

Writes nothing, and exits 1, if the CSV is missing or the result fails the checks below, so the last
good latest.json stays in place. Standard library only. Vendored from redesign_content_builder
(post_redesign_content/trackers/template/write_latest.py); change it there, not here.

Run from anywhere:  python3 scripts/write_latest.py
"""
import csv
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ("name", "value", "unit", "change", "data_date", "release_date", "next_release", "post_url")


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def build(cfg: dict, csv_text: str) -> dict:
    rows = list(csv.DictReader(csv_text.splitlines()))
    date_col, value_col = cfg.get("date_column", "date"), cfg["value_column"]
    needed = cfg.get("complete_columns") or [value_col]
    full = [r for r in rows if all(num(r.get(c)) is not None for c in needed)]
    if len(full) < 2:
        raise ValueError(f"need at least two complete rows for {needed}, found {len(full)}")
    cur, prev = full[-1], full[-2]
    value, before = num(cur[value_col]), num(prev[value_col])
    return {
        "name": cfg["name"],
        "value": value,
        "unit": cfg["unit"],
        "change": round(value - before, cfg.get("change_decimals", 2)),
        "data_date": cur[date_col],
        "release_date": None,
        "next_release": None,
        "post_url": cfg["post_url"],
    }


def problems(feed: dict) -> list[str]:
    out = [f"missing {k}" for k in REQUIRED if k not in feed]
    if isinstance(feed.get("value"), bool) or not isinstance(feed.get("value"), (int, float)):
        out.append("value is not a number")
    if not isinstance(feed.get("data_date"), str) or not DATE.match(feed["data_date"]):
        out.append("data_date is not YYYY-MM-DD")
    for k in ("release_date", "next_release"):
        v = feed.get(k)
        if v is not None and not (isinstance(v, str) and DATE.match(v)):
            out.append(f"{k} is not YYYY-MM-DD or null")
    if not str(feed.get("post_url", "")).startswith("https://"):
        out.append("post_url is not an https address")
    return out


def main() -> int:
    cfg = json.loads((ROOT / "tracker.json").read_text())
    try:
        feed = build(cfg, (ROOT / cfg["source_file"]).read_text())
    except (OSError, ValueError, KeyError) as e:
        print(f"latest.json not written: {e}", file=sys.stderr)
        return 1
    bad = problems(feed)
    if bad:
        print("latest.json not written: " + "; ".join(bad), file=sys.stderr)
        return 1
    text = json.dumps(feed, indent=2) + "\n"
    target = ROOT / "latest.json"
    if target.exists() and target.read_text() == text:
        print("latest.json unchanged")
        return 0
    fd, tmp = tempfile.mkstemp(dir=ROOT, prefix=".latest.", suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, target)  # all or nothing
    print(f"latest.json: {feed['value']} {feed['unit']} through {feed['data_date']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
