"""Development only: does the tool refuse although the sources have the answer, and does it still refuse when they do not?

    python evaluation/refusal_eval.py                              the recorded answers, no API calls
    python evaluation/refusal_eval.py --ask v3 v4 --repeats 2      ask again (about 100 requests per version)

The questions (development_questions.json) were written on 14 December 2026, after the final runs of v1 to v3. None is in the
test set. An answer is right when it does not start with the refusal phrase and holds everything listed under "right".
Answers are in evaluation/results/development/refusal_<name>.jsonl. Besides v3 and v4 there are the two alternatives we tried
and did not take: low_thinking (v3 with thinking_level low) and second_search (v4 with the second search forced by the code).
While we were choosing, v4 was called "rule" in these records: same code, same instructions.
"""
import argparse
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import pipeline  # noqa: E402
import run_eval  # noqa: E402

OUT = run_eval.RESULTS / "development"
QUESTIONS = {q["question"]: q for q in json.loads((ROOT / "evaluation" / "development_questions.json").read_text(encoding="utf-8"))["questions"]}


def right(record):
    q, text = QUESTIONS[record["question"]], record["answer"]
    if "right" not in q:
        return record["refused"]
    return not record["refused"] and all(re.search(p, text) for p in q["right"]) and not any(re.search(p, text) for p in q.get("wrong", []))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ask", nargs="+", default=[], choices=pipeline.VERSIONS)
    ap.add_argument("--repeats", type=int, default=2)
    args = ap.parse_args()
    for mode in args.ask:
        for _ in range(args.repeats):
            for question in QUESTIONS:
                r = run_eval.without_passage_text(pipeline.answer(question, [], mode, "refusal", run="refusal"))
                with open(OUT / f"refusal_{mode}.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"{mode} {'right' if right(r) else 'WRONG'}: {question}", flush=True)
    print(f"{'':16}{'answer is in the sources':>26}{'answer is not':>18}{'requests':>10}{'cost per 1,000':>16}")
    for path in sorted(OUT.glob("refusal_*.jsonl")):
        rows = [json.loads(line) for line in open(path, encoding="utf-8")]
        known = [r for r in rows if "right" in QUESTIONS[r["question"]]]
        missing = [r for r in rows if r not in known]
        print(f"{path.stem.removeprefix('refusal_'):16}{f'{sum(map(right, known))} of {len(known)} right':>26}"
              f"{f'{sum(map(right, missing))} of {len(missing)} refused' if missing else '-':>18}"
              f"{statistics.mean(r['requests'] for r in known):>10.2f}{f'${1000 * statistics.mean(r['cost_usd'] for r in known):.2f}':>16}")
        wrong = sorted({r["question"] for r in rows if not right(r)})
        print("".join(f"{'':18}{sum(r['question'] == q and not right(r) for r in rows)} wrong: {q}\n" for q in wrong), end="")


if __name__ == "__main__":
    main()
