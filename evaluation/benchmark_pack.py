"""Makes the files for the benchmark in Claude Projects: the same sources, rules and questions as our own runs.

    python evaluation/benchmark_pack.py      ->  evaluation/benchmark/  (git-ignored: it holds the publishers' documents)

Free accounts need all project files to fit in the model's context window, so the tables are written compactly: every
row is there, but names that share a governorate, area, block and type are on one line, and the governorates are columns.
"""
import csv
import io
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import pipeline  # noqa: E402
import retrieval  # noqa: E402
import run_eval  # noqa: E402
import tools  # noqa: E402

OUT = ROOT / "evaluation" / "benchmark"


def table(header, rows):
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\n").writerows([header, *rows])
    return buf.getvalue()


def businesses():
    groups = defaultdict(list)
    for r in tools.data()["businesses"]:
        groups[r["governorate"], r["town"], r["area"], r["block"], r["category"], r["subtype"]].append(r["name"])
    rows = [[*key, "; ".join(names)] for key, names in sorted(groups.items())]
    assert sum(len(names) for names in groups.values()) == len(tools.data()["businesses"])
    return table(["governorate", "town", "area", "block", "category", "type", "business names (separated by ;)"], rows)


def wide(name, keys, value):
    """One row per period and label, one column per governorate."""
    data = tools.data()[name]
    govs = sorted({r["governorate"] for r in data})
    cells = {(*(r[k] for k in keys), r["governorate"]): r[value] for r in data}
    rows = [[*key, *("" if cells.get((*key, g)) is None else cells[(*key, g)] for g in govs)]
            for key in sorted({tuple(r[k] for k in keys) for r in data})]
    assert sum(v is not None for v in cells.values()) == sum(c != "" for row in rows for c in row[len(keys):])
    return table([*keys, *govs], rows)


def documents():
    return "\n\n".join(f"[{p['id']}] {p['document']}{', page ' + str(p['page']) if p['page'] else ''}, {p['title']}\n{p['text']}"
                       + (f"\nNote: {p['note']}" if p["note"] else "") for p in retrieval.all_passages())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rules = ("You answer questions for advisors at a government business support centre in Bahrain, using only the files in "
             "this project: three data tables (CSV) and documents.txt, which holds the registration and licensing documents as "
             "passages with ids. Do not search the web.\n\n" + pipeline.with_areas(pipeline.RULES, "businesses.csv gives the area and town of each block."))
    files = {
        "upload/businesses.csv": businesses(),
        "upload/population_by_governorate.csv": wide("population", ["period", "nationality", "sex"], "population"),
        "upload/land_use_m2_by_governorate.csv": wide("land_use", ["period", "category"], "area_m2"),
        "upload/documents.txt": documents(),
        "project_instructions.txt": rules,
        "questions.txt": "\n\n".join(f"{r['id']}{' (same chat as ' + r['follow_up_of'] + ')' if r['follow_up_of'] else ''}\n{r['question']}"
                                     for r in run_eval.load_test_set()),
    }
    for name, text in files.items():
        path = OUT / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"{name:40} {len(text.encode()):>8,} bytes")


if __name__ == "__main__":
    main()
