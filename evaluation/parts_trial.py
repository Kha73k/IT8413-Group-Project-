"""A trial, not part of the tool: is a detail in a long article found more often when the search looks at parts of the article?

    python evaluation/parts_trial.py            the recorded ranks, no API calls
    python evaluation/parts_trial.py --embed    measure again (about 480 embeddings, six minutes on the free tier)

v3 and v4 compare a question with one vector per article, and one vector blurs the details of a long article. Here every
passage is also cut into parts of about 60 words, and its place in the ranking is the place of its best part. Measured on
24 new questions about details (below, none is in the test set) and on the 78 development searches of retrieval_eval.py.
EVALUATION_PLAN.md section 9 says why this is not in the tool. Writes evaluation/results/development/parts_trial.csv.
"""
import argparse
import csv
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import llm  # noqa: E402
import retrieval  # noqa: E402
import run_eval  # noqa: E402

OUT = run_eval.RESULTS / "development" / "parts_trial.csv"
DETAILS = {
    "What happens if I give false information when registering?": "T1-A27",
    "What is the penalty for using a fake registration number on my invoices?": "T1-A27",
    "How long does it take to get a preliminary approval for a factory?": "T3-S31",
    "How long is an industrial licence valid?": "T3-S31",
    "Can my factory licence be renewed if the project is late?": "T3-S31",
    "Can I bring a lawyer if the ministry investigates my shop?": "T2-A23 T1-A19",
    "Does the ministry have to tell me before it investigates me?": "T2-A23 T1-A19",
    "Is what I say in an investigation kept secret?": "T2-A23",
    "Do I need a police good conduct certificate after breaking the rules?": "T2-A24",
    "How much is the financial guarantee for someone who broke the rules before?": "T2-A24",
    "Can a power of attorney be refused?": "T2-A24",
    "Do I have to say who really owns the company behind the registration?": "T1-A18bis",
    "What happens if I hide the real owner of the company?": "T1-A18bis",
    "What papers does a foreign company need to become a partner in a Bahraini company?": "T3-S15",
    "Do foreign investors need a security clearance?": "T3-S15",
    "How many days before closing my registration must the ministry warn me?": "T2-A19",
    "Can the ministry close my shop if I do not fix a violation?": "T2-A19 T1-A22 T1-A20",
    "Which web browser do I need to pay online?": "T3-S28 T3-S16",
    "What is the biggest file I can upload with my application?": "T3-S28 T3-S16",
    "Does a divorce show up in the commercial register?": "T1-A18",
    "If I go bankrupt, is that written in the commercial register?": "T1-A18",
    "I stopped my business for a while. When do I have to hand in my excuse?": "T2-A15",
    "Do I still pay the yearly renewal fee if my excuse for stopping is accepted?": "T2-A15",
    "Can the ministry investigate me because a neighbour complained?": "T2-A23 T1-A19",
}


def parts(text, words=60):
    """The text cut at sentence ends and list items, joined again up to the given length."""
    out, part = [], ""
    for piece in filter(None, re.split(r"(?<=[.;:”])\s+(?=[A-Z•])|\s+(?=(?:\d{1,2}|[a-f])\s?[).\-]\s+[A-Z])", text)):
        if part and len(f"{part} {piece}".split()) > words:
            out.append(part)
            part = piece
        else:
            part = f"{part} {piece}".strip()
    return out + [part]


def embed(texts, batch=40):
    stored, vectors = retrieval._vectors(), []
    for i in range(0, len(texts), batch):
        vectors += llm.embed(texts[i:i + batch], stored["model"], stored["dimensions"], max_retries=8)
        print(f"{min(i + batch, len(texts))} of {len(texts)} embedded", flush=True)
        time.sleep(25 if i + batch < len(texts) else 0)
    return vectors


def measure():
    searches = [(s, set(q["right_passages"])) for q in json.loads((ROOT / "evaluation" / "development_searches.json").read_text(encoding="utf-8"))["questions"]
                for s in q["searches"]]
    queries = [("details", q, set(right.split())) for q, right in DETAILS.items()] + [("searches", s, right) for s, right in searches]
    cut = [(p["id"], retrieval._as_document({**p, "text": t})) for p in retrieval.all_passages() for t in parts(p["text"])]
    dot = lambda a, b: sum(x * y for x, y in zip(a, b))
    part_vectors = embed([t for _, t in cut])
    query_vectors = embed([retrieval._as_query(q) for _, q, _ in queries])
    whole = {p["id"]: retrieval._vectors()["vectors"][retrieval._key(p)] for p in retrieval.all_passages()}
    rows = []
    for (kind, q, right), v in zip(queries, query_vectors):
        best = {}
        for (pid, _), w in zip(cut, part_vectors):
            best[pid] = max(best.get(pid, -1), dot(v, w))
        place = lambda score: min(sorted(score, key=score.get, reverse=True).index(r) + 1 for r in right)
        rows.append({"set": kind, "query": q, "right_passages": " ".join(sorted(right)),
                     "rank_whole_article": place({pid: dot(v, w) for pid, w in whole.items()}), "rank_best_part": place(best)})
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, rows[0])
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--embed", action="store_true", help="measure again (uses the API)")
    if ap.parse_args().embed:
        measure()
    rows = list(csv.DictReader(open(OUT, encoding="utf-8")))
    print("Right passage among the four that the tool reads:")
    for kind in ("details", "searches"):
        x = [r for r in rows if r["set"] == kind]
        print(f"  {kind:9} whole articles {sum(int(r['rank_whole_article']) <= 4 for r in x)} of {len(x)}, best part {sum(int(r['rank_best_part']) <= 4 for r in x)} of {len(x)}")


if __name__ == "__main__":
    main()
