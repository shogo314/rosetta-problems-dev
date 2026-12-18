"""Register cached ABC problems and list the statements still to fetch."""

import argparse
import json
import re
from bisect import bisect_right
from collections import defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

REPO = Path(__file__).resolve().parents[2]
CACHE = Path.home() / "procon-statements"


def add_rows(rows, added):
    existing_ids = sorted(row["id"] for row in rows)
    insertions = defaultdict(list)
    for row in sorted(added, key=lambda row: row["id"]):
        next_index = bisect_right(existing_ids, row["id"])
        anchor = existing_ids[next_index] if next_index < len(existing_ids) else None
        insertions[anchor].append(row)
    return [row for original in rows for row in (*insertions[original["id"]], original)] + insertions[None]


def abc_pairs(cache):
    snapshot = max((cache / "atcoder/list").glob("*-contest-problem.json"))
    return {
        row["problem_id"]: row
        for row in reversed(json.loads(snapshot.read_text()))
        if re.fullmatch(r"abc\d+", row["contest_id"])
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--missing", type=Path, required=True)
    args = parser.parse_args()
    pairs = abc_pairs(CACHE)
    pages = {p.stem: p for p in (CACHE / "atcoder/problems").rglob("*.html") if p.stem in pairs}
    metadata = REPO / "data/judge/atcoder/problem.json"
    raw = metadata.read_text()
    rows = json.loads(raw)
    existing = {row["id"] for row in rows}
    added = []
    available = set()
    for problem, page in sorted(pages.items()):
        soup = BeautifulSoup(page.read_text(), "html.parser")
        if not soup.select_one("#task-statement section"):
            continue
        available.add(problem)
        if problem in existing:
            continue
        title = soup.select_one('meta[property="og:title"]')["content"]
        url = soup.select_one('meta[property="og:url"]')["content"]
        contest = re.fullmatch(r"https://atcoder\.jp/contests/([^/]+)/tasks/" + re.escape(problem), url)[1]
        title = title.split(" - ", 1)[-1]
        added.append({
            "id": problem, "title": title, "url": url,
            "data": {"contest_id": contest, "problem_index": pairs[problem]["problem_index"]},
        })
    if added:
        rows = add_rows(rows, added)
        metadata.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    args.missing.write_text("".join(
        f"{row['contest_id']}/{problem}\thttps://atcoder.jp/contests/{row['contest_id']}/tasks/{problem}\n"
        for problem, row in sorted(pairs.items(), reverse=True) if problem not in available
    ))
    print(f"ABC {len(available)}/{len(pairs)}問の本文あり、{len(added)}問を登録")


if __name__ == "__main__":
    main()
