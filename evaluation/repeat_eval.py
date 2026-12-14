"""Development only: asks ten document questions several times, to see whether v3 finds the right article more reliably than v2.

    python evaluation/repeat_eval.py --summary                     the recorded answers, no API calls
    python evaluation/repeat_eval.py --modes v2 v3 --repeats 3     ask again (about 150 requests)

The model words its searches differently each time (temperature 1.0), so one answer per question says little about the
search. The questions are the ones marked repeat_test in development_searches.json. None of them is a held-out question.
Answers go to evaluation/results/development/repeat_<version>.jsonl.
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import pipeline  # noqa: E402
import run_eval  # noqa: E402

OUT = run_eval.RESULTS / "development"


def questions():
    data = json.loads((ROOT / "evaluation" / "development_searches.json").read_text(encoding="utf-8"))["questions"]
    return {q["question"]: set(q["right_passages"]) for q in data if q.get("repeat_test")}


def summary(modes):
    print(f"{'':4} {'answers':>8} {'right passage found':>20} {'and cited':>10} {'began with a refusal':>21} {'requests':>9} "
          f"{'input tokens':>13} {'median seconds':>15}")
    right = questions()
    unanswerable = {r["question"] for r in run_eval.load_test_set() if r["type"] == "unanswerable"}
    for mode in modes:
        rows = [json.loads(line) for line in open(OUT / f"repeat_{mode}.jsonl", encoding="utf-8")]
        found = [{p["id"] for c in r["tool_calls"] if c["name"] == "search_documents" for p in c["result"].get("passages", [])}
                 & right[r["question"]] for r in rows]
        cited = [{c["id"] for c in r["citations"]} & right[r["question"]] for r in rows]
        answerable = [r for r in rows if r["question"] not in unanswerable]
        print(f"{mode:4} {len(rows):>8} {sum(map(bool, found)):>20} {sum(map(bool, cited)):>10} "
              f"{sum(r['refused'] for r in answerable):>12} of {len(answerable):<5} {statistics.mean(r['requests'] for r in rows):>9.2f} "
              f"{statistics.mean(r['tokens']['prompt'] for r in rows):>13,.0f} {statistics.median(r['latency_s'] for r in rows):>15.1f}")
    print("'Began with a refusal' counts the answerable questions only.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--modes", nargs="+", default=["v2", "v3"], choices=pipeline.VERSIONS)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--summary", action="store_true", help="only summarise the recorded answers")
    args = ap.parse_args()
    if not args.summary:
        for n in range(args.repeats):
            for question in questions():
                for mode in args.modes:
                    r = pipeline.answer(question, [], mode, "repeat", run="repeat")
                    with open(OUT / f"repeat_{mode}.jsonl", "a", encoding="utf-8") as f:
                        f.write(json.dumps(run_eval.without_passage_text(r), ensure_ascii=False) + "\n")
                    print(f"{n + 1}/{args.repeats} {mode} {question[:60]}: {r['error'] or 'answered'}", flush=True)
    summary(args.modes)


if __name__ == "__main__":
    main()
