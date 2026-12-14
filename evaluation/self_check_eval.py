"""Enhancement: measures the self-check (pipeline.check) on the answers of an evaluation. No API calls.

    python evaluation/self_check_eval.py                  final answers
    python evaluation/self_check_eval.py --label development

Before an answer is shown, the self-check flags numbers that no function result or cited passage supports, and
citations of passages that do not exist or were not retrieved. Two measurements:
1. Real answers: which answers of the tool versions it flagged, next to their scores (scores.csv).
2. Planted errors: one error is put into a copy of each answer, the kinds of error a language model makes. The share
   that gets flagged is the catch rate. Answers that were already flagged are left out.
Writes evaluation/results/<label>/self_check.csv.
"""
import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import pipeline  # noqa: E402
import retrieval  # noqa: E402
import run_eval  # noqa: E402


def issues(record, text, parents):
    """The self-check's findings for a text, with the calls and the conversation of the recorded answer."""
    calls = [c if c["name"] != "search_documents" else
             {**c, "result": {**c["result"], "passages": [retrieval.passage(p["id"]) for p in c["result"].get("passages", [])]}}
             for c in record["tool_calls"]]
    return pipeline.check(record["mode"], text, record["question"], parents, calls)["verification"]["issues"]


def planted(record):
    """[(kind of error, the answer with that error)]"""
    text, out = record["answer"], []
    ids = list(dict.fromkeys(pipeline.CITATION.findall(text)))
    plain = pipeline.CITATION.sub(lambda m: " " * len(m[0]), text)  # positions stay the same, ids are not numbers
    for m in pipeline.NUMBER.finditer(plain):
        raw = m[0]
        if raw in record["question"]:
            continue  # the question's own numbers (a year, 10,000 people) are not claims
        places = len(raw.split(".")[1]) if "." in raw else 0
        wrong = f"{float(raw.replace(',', '')) + 10 ** -places:,.{places}f}"
        out.append(("number changed by one in its last digit", text[:m.start()] + wrong + text[m.end():]))
    if ids:
        seen = {p["id"] for c in record["tool_calls"] if c["name"] == "search_documents" for p in c["result"].get("passages", [])}
        other = next(p["id"] for p in retrieval.all_passages() if p["id"] not in seen)
        out.append(("cites a passage that was not retrieved", re.sub(rf"\b{re.escape(ids[0])}\b", other, text)))
        out.append(("cites a passage that does not exist", re.sub(rf"\b{re.escape(ids[0])}\b", "T1-A99", text)))
        if all(c["name"] == "search_documents" for c in record["tool_calls"]) and not record["refused"]:
            out.append(("citations left out", re.sub(r"\s*\[[^\]]*\]", "", text)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--label", default="final")
    label = ap.parse_args().label
    folder = run_eval.RESULTS / label
    scores = {}
    if (folder / "scores.csv").exists():
        with open(folder / "scores.csv", encoding="utf-8-sig", newline="") as f:
            scores = {(r["run"], r["question_id"]): r for r in csv.DictReader(f)}
    follows = {r["id"]: r["follow_up_of"] for r in run_eval.load_test_set()}
    rows, real, shown = [], [], 0
    tally = defaultdict(lambda: [0, 0])
    for version in pipeline.VERSIONS:
        records = run_eval.read_results(folder / f"{version}.jsonl")
        for qid, r in records.items():
            parents = [records[follows[qid]]] if follows[qid] else []
            found = issues(r, r["answer"], parents)
            s = scores.get((version, qid), {})
            real.append((version, qid, found, s))
            shown += bool(r["verification"]["issues"])
            rows.append({"run": version, "question_id": qid, "test": "answer as produced", "flagged": bool(found),
                         "issues": "; ".join(found), "issues_shown_in_the_run": "; ".join(r["verification"]["issues"]), "accuracy": s.get("accuracy", ""), "groundedness": s.get("groundedness", "")})
            for kind, text in planted(r) if not found else []:
                caught = bool(issues(r, text, parents))
                tally[kind][0] += caught
                tally[kind][1] += 1
                rows.append({"run": version, "question_id": qid, "test": kind, "flagged": caught, "issues": "", "issues_shown_in_the_run": "", "accuracy": "", "groundedness": ""})

    flagged = [x for x in real if x[2]]
    print(f"Real answers: {len(flagged)} of {len(real)} flagged by the check as it is now, {shown} during the runs.")
    for version, qid, found, s in flagged:
        print(f"  {version} {qid}: {'; '.join(found)}  [scored {s.get('accuracy', 'not yet')}, {s.get('groundedness', 'not yet')}]")
    if scores:
        bad = [x for x in real if x[3].get("groundedness") == "Ungrounded" or x[3].get("accuracy") in ("Incorrect", "Partially correct")]
        print(f"Answers scored ungrounded or not fully correct: {len(bad)}, of which flagged: {sum(bool(x[2]) for x in bad)}. "
              f"Flags on answers scored correct and grounded: {sum(bool(x[2]) for x in real if x not in bad)}.")
    print("Planted errors:")
    for kind, (caught, total) in tally.items():
        print(f"  {kind:42} {caught:>3} of {total:<3} caught ({caught / total:.0%})")
    path = folder / "self_check.csv"
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("Written:", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
