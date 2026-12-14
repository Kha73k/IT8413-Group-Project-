"""Enhancement: compares retrieval configurations on the test set and on searches the tool really made.

    python evaluation/retrieval_eval.py            development questions
    python evaluation/retrieval_eval.py --final    all questions, final evaluation only

Two ways to split the documents (structure, window) and three ways to rank passages: shared words (bm25), meaning
(embeddings), or both together (reciprocal rank fusion, the usual way to combine two rankings).
1. Test set: a question counts if its ground truth has verbatim document quotes. Searching with the question text,
   a quote is found when one of the top k passages contains it. Unanswerable questions have no quotes, so they are
   left out.
2. Development searches: the tool writes its own search text, so this measures the searches it made for development
   questions (development_searches.json). A search succeeds when one of the top k passages is a right one.
The bm25 rows need no API calls. The embeddings rows use one small embedding request per search.
Prints both tables and writes evaluation/results/retrieval_comparison.csv.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import retrieval  # noqa: E402
import run_eval  # noqa: E402

CONFIGS = [("structure", "bm25"), ("window", "bm25"), ("structure", "embeddings"), ("structure", "both")]
KS = (2, 4, 6)
SEARCHES = ROOT / "evaluation" / "development_searches.json"


def squash(text):
    """PDF extraction breaks words at random ("cir cumstances"), so compare without any spaces."""
    return "".join(text.lower().split())


def quotes(row):
    """'[T1] text | [T3] text' -> [('T1', 'text'), ...]"""
    return [(q.split("]", 1)[0].strip(" ["), q.split("]", 1)[1].strip())
            for q in row["verbatim_quotes"].split(" | ") if q.strip()]


@lru_cache(maxsize=None)
def ranked(query, chunking, ranking):
    """All passages, best first."""
    if ranking != "both":
        return retrieval.search(query, 999, chunking, ranking)
    points, passages = defaultdict(float), {}
    for one in ("bm25", "embeddings"):
        for place, p in enumerate(ranked(query, chunking, one), 1):
            points[p["id"]] += 1 / (60 + place)
            passages[p["id"]] = p
    return [passages[i] for i in sorted(points, key=points.get, reverse=True)]


def score(rows, chunking, ranking, k):
    found = total = complete = 0
    questions = [r for r in rows if quotes(r)]
    for row in questions:
        hits = [squash(p["text"]) for p in ranked(row["question"], chunking, ranking)[:k]]
        wanted = [squash(text) for _, text in quotes(row)]
        got = sum(any(q in h for h in hits) for q in wanted)
        found, total, complete = found + got, total + len(wanted), complete + (got == len(wanted))
    line = {"chunking": chunking, "ranking": ranking, "k": k, "questions": len(questions), "quotes": total,
            "quotes_found": found, "quote_recall": round(found / total, 3), "questions_complete": complete,
            "question_recall": round(complete / len(questions), 3), "searches": "", "searches_successful": ""}
    if chunking == "structure":  # the right passages are named by their structure ids
        tries = [(set(q["right_passages"]), s) for q in json.loads(SEARCHES.read_text(encoding="utf-8"))["questions"]
                 for s in q["searches"]]
        line["searches"] = len(tries)
        line["searches_successful"] = sum(any(p["id"] in right for p in ranked(s, chunking, ranking)[:k]) for right, s in tries)
    return line


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--final", action="store_true", help="include the held-out questions (final evaluation only)")
    args = ap.parse_args()

    rows = run_eval.select(run_eval.load_test_set(), args.final)
    results = [score(rows, chunking, ranking, k) for chunking, ranking in CONFIGS for k in KS]
    path = run_eval.RESULTS / ("retrieval_comparison_final.csv" if args.final else "retrieval_comparison.csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    print(f"{'chunking':10} {'ranking':10} {'k':>2} {'quotes found':>13} {'questions complete':>19} {'searches successful':>20}")
    for r in results:
        print(f"{r['chunking']:10} {r['ranking']:10} {r['k']:>2} {r['quotes_found']:>7}/{r['quotes']:<5} "
              f"{r['questions_complete']:>13}/{r['questions']:<5} {r['searches_successful']:>14}/{r['searches']}")
    print("Written:", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
