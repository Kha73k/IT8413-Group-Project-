"""Does the submitted code still give the recorded results? Runs every function call of the recorded answers again and compares.

    python evaluation/replay_calls.py               data functions, calculations and word search (v1, v2), no API calls
    python evaluation/replay_calls.py --meaning     also the search by meaning (v3, v4), one small embedding request per search

The wording of an answer differs from run to run, but what the functions return must not. A search is compared by the ids of
its passages, in order, because the results files leave out the publishers' text. Ends with an error if anything differs.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "evaluation"))
import run_eval  # noqa: E402
import tools  # noqa: E402


def comparable(name, result):
    """A search by its passage ids, anything else as the model saw it."""
    return [p["id"] for p in result.get("passages", [])] if name == "search_documents" else json.loads(json.dumps(result))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--meaning", action="store_true", help="also repeat the searches by meaning (uses the API)")
    args = ap.parse_args()
    different = 0
    for path in sorted(p for label in ("final", "second_run") for p in (run_eval.RESULTS / label).glob("v*.jsonl")):
        same = skipped = total = 0
        for record in run_eval.read_results(path).values():
            for call in record["tool_calls"]:
                if call["name"] == "search_documents" and record["settings"].get("ranking") == "embeddings" and not args.meaning:
                    skipped += 1
                    continue
                total += 1
                now = comparable(call["name"], tools.call(call["name"], call["args"], record["settings"]))
                if now == comparable(call["name"], call["result"]):
                    same += 1
                else:
                    print(f"  differs: {record['question_id']} {call['name']} {call['args']}")
        different += total - same
        print(f"{path.parent.name}/{path.stem}: {same} of {total} calls give the recorded result" + (f", {skipped} searches by meaning not repeated" if skipped else ""))
    sys.exit(1 if different else 0)


if __name__ == "__main__":
    main()
