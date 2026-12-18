#!/usr/bin/env python3
"""After a weekly refresh, mark the crack spread page as updated in Prismic.

Run by scripts/weekly.sh only after a new, complete week was pushed. It changes
three things on the page and nothing else:

  updated_date              today
  schema dateModified       now, on every node that carries it
  schema temporalCoverage   ends at the newest week in the CSV (Dataset node)

and sends the page to Prismic's Migration API, which puts it in the Migration
Release as a draft. Publishing stays a manual step in Prismic.

Which version it starts from: the Migration API cannot be read back, so the
script keeps a copy of what it last sent (.prismic-last-push.json, not in git).
If the published page is older than that copy, a draft is still waiting in the
Migration Release, and the script builds on the copy so it does not overwrite
the waiting draft. Otherwise it builds on the published page. Edits made by
hand to a draft in Prismic, after the last push and before publishing, are not
visible to this script and would be overwritten.

Keys come from ~/.claude/d4tp-process/.env: PRISMIC_TOKEN (write),
PRISMIC_REPO, PRISMIC_ACCESS_TOKEN (Content API read).

  .venv/bin/python scripts/update_prismic.py         # update the draft
  .venv/bin/python scripts/update_prismic.py -n      # show what would change, send nothing
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.expanduser("~/.claude/d4tp-process"))
import d4tp_env  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
UID = "crack-spread-chart"
DOC_ID = "ah8GKRIAACsA57hp"
LAST_PUSH = ROOT / "posts" / UID / ".prismic-last-push.json"
CSV = ROOT / "output" / "crack_spread_data.csv"
MIGRATION_API = "https://migration.prismic.io/documents"
SLICE_KEYS = ("slice_type", "slice_label", "variation", "version", "items", "primary")


def http(url, *, method="GET", headers=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode())


def read_published():
    """The published page, from the Content API master ref."""
    repo, token = os.environ["PRISMIC_REPO"], os.environ["PRISMIC_ACCESS_TOKEN"]
    base = f"https://{repo}.cdn.prismic.io/api/v2"
    api = http(f"{base}?" + urllib.parse.urlencode({"access_token": token}))
    master = next(r["ref"] for r in api["refs"] if r.get("isMasterRef"))
    q = urllib.parse.urlencode({"access_token": token, "ref": master,
                                "q": f'[[at(my.blog_post.uid,"{UID}")]]'})
    hits = http(f"{base}/documents/search?{q}")["results"]
    if not hits or hits[0]["id"] != DOC_ID:
        sys.exit(f"published page {UID} ({DOC_ID}) not found")
    return hits[0]


def to_migration(v):
    """Content API shapes to Migration API shapes: images and document links by id."""
    if isinstance(v, list):
        return [to_migration(x) for x in v]
    if not isinstance(v, dict):
        return v
    if v.get("link_type") == "Document" and v.get("id"):
        return {"link_type": "Document", "id": v["id"]}
    if "dimensions" in v and "id" in v and "url" in v:
        return {k: v.get(k) for k in ("id", "alt", "copyright", "dimensions", "edit")}
    return {k: to_migration(x) for k, x in v.items()}


def published_payload(doc):
    data = {k: v for k, v in doc["data"].items() if v is not None}
    data["slices"] = [{k: s[k] for k in SLICE_KEYS if k in s} for s in data.get("slices", [])]
    return {"uid": doc["uid"], "data": to_migration(data)}


def newest_complete_week():
    rows = list(csv.DictReader(CSV.open()))
    full = [r for r in rows if all(r[c] for c in ("crack_NY", "crack_GC", "WTI"))]
    return full[-1]["date"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-n", "--dry-run", action="store_true")
    args = ap.parse_args()
    d4tp_env.load_env()
    for k in ("PRISMIC_TOKEN", "PRISMIC_REPO", "PRISMIC_ACCESS_TOKEN"):
        if not os.environ.get(k):
            sys.exit(f"{k} is not set in ~/.claude/d4tp-process/.env")

    doc = read_published()
    published_at = datetime.strptime(doc["last_publication_date"], "%Y-%m-%dT%H:%M:%S%z")
    last = json.loads(LAST_PUSH.read_text()) if LAST_PUSH.exists() else None
    if last and datetime.fromisoformat(last["pushed_at"]) > published_at:
        payload, base = last["payload"], f"last push {last['pushed_at']} (a draft is waiting)"
    else:
        payload, base = published_payload(doc), f"published page {doc['last_publication_date']}"

    now = datetime.now().astimezone().replace(microsecond=0)
    stamp, week = now.isoformat(), newest_complete_week()
    data = payload["data"]
    schema = json.loads(data["schema"])
    nodes = schema.get("@graph", [schema])
    dataset = next((n for n in nodes if n.get("@type") == "Dataset"), None)
    if dataset is None:
        sys.exit("schema has no Dataset node; not sending (rebuild the schema first)")

    before = (data.get("updated_date"), dataset.get("dateModified"), dataset.get("temporalCoverage"))
    for n in nodes:
        if "dateModified" in n:
            n["dateModified"] = stamp
    start = str(dataset.get("temporalCoverage", "1986-06-06/")).split("/")[0]
    dataset["temporalCoverage"] = f"{start}/{week}"
    data["schema"] = json.dumps(schema, indent=2, ensure_ascii=False)
    data["updated_date"] = now.date().isoformat()
    after = (data["updated_date"], stamp, dataset["temporalCoverage"])

    print(f"base: {base}")
    for name, b, a in zip(("updated_date", "dateModified", "temporalCoverage"), before, after):
        print(f"  {name}: {b} -> {a}")
    if args.dry_run:
        print("dry run: nothing sent")
        return 0

    headers = {"Authorization": f"Bearer {os.environ['PRISMIC_TOKEN']}",
               "repository": os.environ["PRISMIC_REPO"], "Content-Type": "application/json"}
    body = {k: payload[k] for k in ("uid", "data")}
    try:
        http(f"{MIGRATION_API}/{DOC_ID}", method="PUT", headers=headers, body=body)
    except urllib.error.HTTPError as e:
        sys.exit(f"Prismic update failed ({e.code}): {e.read().decode()[:300]}")
    time.sleep(1.1)
    LAST_PUSH.write_text(json.dumps({"pushed_at": datetime.now(timezone.utc).isoformat(),
                                     "payload": body}, indent=2))
    print(f"Prismic draft updated in the Migration Release (data through {week})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
